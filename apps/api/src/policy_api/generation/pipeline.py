"""The grounded single-doc AI serving path, wired end to end (M7 / B3).

    route (ADR-016) -> retrieve four-stage closure (ADR-013/035) -> SoR rights re-check at the
    boundary (ADR-039) -> profile-keyed cache lookup (ADR-048) -> grounded generation (ADR-015)
    -> per-claim L1 + L2/L3 gate with regenerate-once-or-abstain (ADR-015/043/046) -> cache store

This supersedes the M1 ``slice.answer_query`` for the AI path: it runs on the M5 retrieval package
and the M7 grounding gate, re-checks rights against the authoritative store immediately before
context enters the prompt, and consumes the entitlement profile verbatim as cache-key material.
Verification confidence — not any retrieval or rerank score — is what reaches the claim (ADR-047).
"""

from __future__ import annotations

from collections.abc import Mapping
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
from policy_schema.models import Answer, Passage

from policy_api.access.entitlements import ControlFields, Entitlement
from policy_api.generation.boundary import RightsSource, sor_recheck
from policy_api.generation.cache import AnswerCache, answer_cache_key
from policy_api.generation.routing import RoutingDecision, classify
from policy_api.generation.verify import ClaimVerdict, verify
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


def _closure_text_by_anchor(closure: list[Passage]) -> dict[str, str]:
    return {p.anchor.anchor_id: p.text for p in closure}


def _render_context(closure: list[Passage]) -> str:
    lines = [f"[{p.anchor.anchor_id}] {p.text}" for p in closure if p.kind == "paragraph"]
    return "\n\n".join(lines)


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
    closure = context.closure
    sor_dropped: tuple[str, ...] = ()
    if sor is not None:
        boundary = sor_recheck(closure, sor, profile)
        sor_dropped = tuple(boundary.dropped_ids)
        closure = boundary.surviving

    def _abstain(reason_context: SuppliedContext) -> AiAnswer:
        if tracer is not None:
            tracer.record_generation(generator.name, generator.version)
            tracer.record_abstain()
        return AiAnswer(
            answer=Answer.abstain(),
            context=reason_context,
            route=route,
            sor_dropped_ids=sor_dropped,
        )

    if not closure:
        return _abstain(context)

    allowed_anchor_ids = sorted({p.anchor.anchor_id for p in closure})
    context_text = _render_context(closure)
    closure_text = _closure_text_by_anchor(closure)
    manifestation_ids = {p.manifestation_id for p in closure}

    # ADR-048: the resolved profile is cache-key material; look up before spending on generation.
    cache_key: str | None = None
    if cache is not None:
        cache_key = answer_cache_key(
            query=query,
            billing_tenant_id=entitlement.billing_tenant_id,
            profile=profile,
            index_version=index_version,
            parse_version=parse_version,
            generation_model_version=generator.version,
        )
        hit = cache.get(cache_key)
        if hit is not None:
            return AiAnswer(
                answer=hit,
                context=context,
                route=route,
                cache_hit=True,
                sor_dropped_ids=sor_dropped,
            )

    answer = Answer.abstain()
    verdicts: list[ClaimVerdict] = []
    for _ in range(_MAX_ATTEMPTS):
        claims = generator.generate(query, context_text, allowed_anchor_ids)
        answer, verdicts = verify(
            claims,
            closure_text_by_anchor=closure_text,
            allowed_anchor_ids=allowed_anchor_ids,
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

    if cache is not None and cache_key is not None:
        cache.put(cache_key, answer, manifestation_ids=manifestation_ids)

    return AiAnswer(
        answer=answer,
        context=context,
        route=route,
        sor_dropped_ids=sor_dropped,
        verdicts=tuple(verdicts),
    )


__all__ = ["AiAnswer", "answer_query"]
