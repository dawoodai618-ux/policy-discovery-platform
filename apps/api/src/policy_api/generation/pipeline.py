"""The grounded single-doc AI serving path, wired end to end (M7 / B3).

    route (ADR-016) -> retrieve four-stage closure (ADR-013/035) -> SoR rights re-check at the
    boundary (ADR-039) -> profile-keyed cache lookup (ADR-048) -> grounded generation (ADR-015)
    -> per-claim L1 + L2/L3 gate with regenerate-once-or-abstain (ADR-015/043/046) -> cache store

This supersedes the M1 ``slice.answer_query`` for the AI path: it runs on the M5 retrieval package
and the M7 grounding gate, re-checks rights against the authoritative store immediately before
context enters the prompt, and consumes the entitlement profile verbatim as cache-key material.
Verification confidence — not any retrieval or rerank score — is what reaches the claim (ADR-047).

**One serve core, two transports.** :func:`_prepare` runs everything up to and including the
closure and the profile-keyed cache lookup — route, retrieve, tracer, the ADR-039 SoR re-check, and
the ADR-048 cache key. Both the batch transport (:func:`answer_query`) and the streaming transport
(:func:`stream_query`, ADR-047) wrap it, so a rights revocation reaches a *streamed* answer exactly
as it reaches a batch one, and neither transport can drift from the other's isolation/cache
guarantees. The SSE/FastAPI wire is still the seam; :func:`stream_query` is what it wraps.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from policy_schema.interfaces import (
    EmbeddingModel,
    EntailmentJudge,
    FilteredVectorStore,
    Generator,
    LexicalStore,
    MetadataStore,
    Reranker,
)
from policy_schema.models import Answer, Claim, Passage

from policy_api.access.entitlements import ControlFields, Entitlement, PredicateProfile
from policy_api.generation.boundary import RightsSource, sor_recheck
from policy_api.generation.cache import AnswerCache, answer_cache_key
from policy_api.generation.routing import RoutingDecision, classify
from policy_api.generation.stream import (
    AbstentionEvent,
    CompleteEvent,
    Event,
    SourceSetEvent,
    VerifiedClaimEvent,
)
from policy_api.generation.verify import (
    ClaimVerdict,
    LexicalEntailmentJudge,
    verify,
    verify_claim,
)
from policy_api.observability.trace import Tracer
from policy_api.retrieval.pipeline import SuppliedContext, retrieve

# ADR-015: on a failed grounding gate, regenerate once, then abstain.
_MAX_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class AiAnswer:
    """The full result of one AI request — the verified Answer plus how it was reached."""

    answer: Answer
    context: SuppliedContext
    route: RoutingDecision
    cache_hit: bool = False
    sor_dropped_ids: tuple[str, ...] = ()
    verdicts: tuple[ClaimVerdict, ...] = ()


@dataclass(frozen=True, slots=True)
class _Prepared:
    """Everything the serve core resolves before generation — shared by both transports."""

    route: RoutingDecision
    profile: PredicateProfile
    context: SuppliedContext
    closure: list[Passage]
    sor_dropped: tuple[str, ...]
    allowed_anchor_ids: list[str]
    context_text: str
    closure_text: dict[str, str]
    manifestation_ids: set[str]
    cache_key: str | None
    cache_hit: Answer | None


def _closure_text_by_anchor(closure: list[Passage]) -> dict[str, str]:
    return {p.anchor.anchor_id: p.text for p in closure}


def _render_context(closure: list[Passage]) -> str:
    lines = [f"[{p.anchor.anchor_id}] {p.text}" for p in closure if p.kind == "paragraph"]
    return "\n\n".join(lines)


def _prepare(
    query: str,
    *,
    entitlement: Entitlement,
    embedder: EmbeddingModel,
    vectors: FilteredVectorStore,
    lexical: LexicalStore,
    metadata: MetadataStore,
    control_fields_by_id: Mapping[str, ControlFields],
    generator: Generator,
    reranker: Reranker | None,
    sor: RightsSource | None,
    cache: AnswerCache | None,
    tracer: Tracer | None,
    index_version: int,
    parse_version: int,
    top_k: int,
) -> _Prepared:
    """Route → retrieve → trace → SoR re-check → cache lookup — the transport-independent core."""
    route = classify(query)
    profile = entitlement.profile("ai_generate")

    context = retrieve(
        query,
        embedder=embedder,
        vectors=vectors,
        lexical=lexical,
        metadata=metadata,
        profile=profile,
        control_fields_by_id=control_fields_by_id,
        reranker=reranker,
        top_k=top_k,
    )
    if tracer is not None:
        tracer.record_query(query)
        tracer.record_retrieval(context.allowed_anchor_ids)
        tracer.record_rerank(sorted({c.anchor.anchor_id for c in context.children}))

    # ADR-039: re-validate the closure against the authoritative store *before* it enters a prompt.
    # This is on the shared core, so batch and streaming both drop a revoked passage identically.
    closure = context.closure
    sor_dropped: tuple[str, ...] = ()
    if sor is not None:
        boundary = sor_recheck(closure, sor, profile)
        sor_dropped = tuple(boundary.dropped_ids)
        closure = boundary.surviving

    allowed_anchor_ids = sorted({p.anchor.anchor_id for p in closure})

    # ADR-048: the resolved profile is cache-key material; look up before spending on generation.
    cache_key: str | None = None
    cache_hit: Answer | None = None
    if cache is not None and closure:
        cache_key = answer_cache_key(
            query=query,
            billing_tenant_id=entitlement.billing_tenant_id,
            profile=profile,
            index_version=index_version,
            parse_version=parse_version,
            generation_model_version=generator.version,
        )
        cache_hit = cache.get(cache_key)

    return _Prepared(
        route=route,
        profile=profile,
        context=context,
        closure=closure,
        sor_dropped=sor_dropped,
        allowed_anchor_ids=allowed_anchor_ids,
        context_text=_render_context(closure),
        closure_text=_closure_text_by_anchor(closure),
        manifestation_ids={p.manifestation_id for p in closure},
        cache_key=cache_key,
        cache_hit=cache_hit,
    )


def answer_query(
    query: str,
    *,
    entitlement: Entitlement,
    embedder: EmbeddingModel,
    vectors: FilteredVectorStore,
    lexical: LexicalStore,
    metadata: MetadataStore,
    control_fields_by_id: Mapping[str, ControlFields],
    generator: Generator,
    reranker: Reranker | None = None,
    judge: EntailmentJudge | None = None,
    escalation_judge: EntailmentJudge | None = None,
    sor: RightsSource | None = None,
    cache: AnswerCache | None = None,
    tracer: Tracer | None = None,
    index_version: int = 1,
    parse_version: int = 1,
    top_k: int = 5,
) -> AiAnswer:
    """Serve one grounded, cited, verified answer (or an honest abstention) under the full gate."""
    prep = _prepare(
        query,
        entitlement=entitlement,
        embedder=embedder,
        vectors=vectors,
        lexical=lexical,
        metadata=metadata,
        control_fields_by_id=control_fields_by_id,
        generator=generator,
        reranker=reranker,
        sor=sor,
        cache=cache,
        tracer=tracer,
        index_version=index_version,
        parse_version=parse_version,
        top_k=top_k,
    )

    if not prep.closure:
        if tracer is not None:
            tracer.record_generation(generator.name, generator.version)
            tracer.record_abstain()
        return AiAnswer(
            answer=Answer.abstain(),
            context=prep.context,
            route=prep.route,
            sor_dropped_ids=prep.sor_dropped,
        )

    if prep.cache_hit is not None:
        return AiAnswer(
            answer=prep.cache_hit,
            context=prep.context,
            route=prep.route,
            cache_hit=True,
            sor_dropped_ids=prep.sor_dropped,
        )

    answer = Answer.abstain()
    verdicts: list[ClaimVerdict] = []
    for _ in range(_MAX_ATTEMPTS):
        claims = generator.generate(query, prep.context_text, prep.allowed_anchor_ids)
        answer, verdicts = verify(
            claims,
            closure_text_by_anchor=prep.closure_text,
            allowed_anchor_ids=prep.allowed_anchor_ids,
            judge=judge,
            escalation_judge=escalation_judge,
        )
        if tracer is not None:
            for verdict in verdicts:
                tracer.record_claim(
                    verdict.claim.text, verdict.claim.citation_anchor_ids, verdict.l1
                )
        if not answer.abstained:
            break

    if tracer is not None:
        tracer.record_generation(generator.name, generator.version)
        if answer.abstained:
            tracer.record_abstain()

    if cache is not None and prep.cache_key is not None:
        cache.put(prep.cache_key, answer, manifestation_ids=prep.manifestation_ids)

    return AiAnswer(
        answer=answer,
        context=prep.context,
        route=prep.route,
        sor_dropped_ids=prep.sor_dropped,
        verdicts=tuple(verdicts),
    )


def stream_query(
    query: str,
    *,
    entitlement: Entitlement,
    embedder: EmbeddingModel,
    vectors: FilteredVectorStore,
    lexical: LexicalStore,
    metadata: MetadataStore,
    control_fields_by_id: Mapping[str, ControlFields],
    generator: Generator,
    reranker: Reranker | None = None,
    judge: EntailmentJudge | None = None,
    escalation_judge: EntailmentJudge | None = None,
    sor: RightsSource | None = None,
    cache: AnswerCache | None = None,
    tracer: Tracer | None = None,
    index_version: int = 1,
    parse_version: int = 1,
    top_k: int = 5,
) -> Iterator[Event]:
    """Stream one answer claim-by-claim *after* verification (ADR-047), on the shared serve core.

    Sources first (the post-SoR closure — a revoked passage is never disclosed), then each verified
    claim, then a terminal event. Runs the identical route → retrieve → SoR re-check → cache core as
    :func:`answer_query`, so revocation and the profile-keyed cache apply on the streamed path too —
    the guarantee the batch path already had and the streamed path previously lacked.
    """
    resolved_judge = judge or LexicalEntailmentJudge()
    prep = _prepare(
        query,
        entitlement=entitlement,
        embedder=embedder,
        vectors=vectors,
        lexical=lexical,
        metadata=metadata,
        control_fields_by_id=control_fields_by_id,
        generator=generator,
        reranker=reranker,
        sor=sor,
        cache=cache,
        tracer=tracer,
        index_version=index_version,
        parse_version=parse_version,
        top_k=top_k,
    )

    # Sources disclosed first — the survivors of the SoR re-check, never a revoked anchor.
    yield SourceSetEvent(anchor_ids=tuple(prep.allowed_anchor_ids))

    if not prep.closure:
        if tracer is not None:
            tracer.record_generation(generator.name, generator.version)
            tracer.record_abstain()
        yield AbstentionEvent()
        yield CompleteEvent()
        return

    if prep.cache_hit is not None:
        # A cached answer's claims already passed the gate — re-emit them, never re-verify.
        for claim in prep.cache_hit.claims:
            yield VerifiedClaimEvent(claim=claim)
        if not prep.cache_hit.claims:  # a cached abstention is still a rendered state
            yield AbstentionEvent()
        yield CompleteEvent()
        return

    # Generate, verify the whole attempt, then emit — so a regenerate-once (ADR-015) never
    # retracts a claim already shown. Emission begins only for the attempt we commit to.
    kept: list[Claim] = []
    for _ in range(_MAX_ATTEMPTS):
        claims = generator.generate(query, prep.context_text, prep.allowed_anchor_ids)
        verdicts = [
            verify_claim(
                claim,
                closure_text_by_anchor=prep.closure_text,
                allowed_anchor_ids=prep.allowed_anchor_ids,
                judge=resolved_judge,
                escalation_judge=escalation_judge,
            )
            for claim in claims
        ]
        if tracer is not None:
            for verdict in verdicts:
                tracer.record_claim(
                    verdict.claim.text, verdict.claim.citation_anchor_ids, verdict.l1
                )
        kept = [v.claim for v in verdicts if v.passed]
        if kept:
            break

    for claim in kept:
        yield VerifiedClaimEvent(claim=claim)

    answer = Answer.abstain() if not kept else Answer(abstained=False, claims=kept, reason=None)
    if tracer is not None:
        tracer.record_generation(generator.name, generator.version)
        if answer.abstained:
            tracer.record_abstain()
    if cache is not None and prep.cache_key is not None:
        cache.put(prep.cache_key, answer, manifestation_ids=prep.manifestation_ids)

    if not kept:
        yield AbstentionEvent()
    yield CompleteEvent()


__all__ = ["AiAnswer", "answer_query", "stream_query"]
