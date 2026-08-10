"""HTTP routes — the wire the M5/M7/M8 logic was always meant to be reached over.

Nothing here decides anything. Each route resolves the entitlement (once, in ``deps``), checks the
quota, calls the existing serving core, meters the result, and marks it under Article 50. Every
correctness property it appears to have is inherited rather than implemented:

* isolation comes from the mandatory predicates inside ``retrieve`` and the RLS backstop (ADR-020);
* "no unverified claim is rendered" comes from ``answer_query``/``stream_query`` never returning
  one (ADR-004/047), so there is no un-verified value in scope for a route to leak;
* rights revocation comes from the ADR-039 re-check inside the shared serve core, which is why the
  streaming route gets it for free.

The one thing the transport *does* own is order: quota is checked **before** the expensive path
(fail-closed), and metering happens **after** a successful serve, attributed to the acting tenant.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status
from fastapi.responses import StreamingResponse
from policy_schema.models import Answer, Claim, Passage

from policy_api.access.entitlements import ControlFields, Entitlement
from policy_api.generation.pipeline import answer_query, stream_query
from policy_api.generation.stream import (
    AbstentionEvent,
    CompleteEvent,
    SourceSetEvent,
    VerifiedClaimEvent,
)
from policy_api.http.context import AppContext
from policy_api.http.deps import ContextDep, EntitlementDep, require_feature
from policy_api.http.schemas import (
    AnswerOut,
    AskRequest,
    CitedDatumOut,
    ClaimOut,
    HealthOut,
    PassageOut,
    SearchRequest,
    SearchResultOut,
)
from policy_api.retrieval.pipeline import retrieve
from policy_api.saas.disclosure import interaction_disclosure, mark_answer
from policy_api.saas.metering import OP_AI_ANSWER, UsageEvent

router = APIRouter()

AI_METER = "ai_calls_per_day"


def _claim_out(claim: Claim) -> ClaimOut:
    return ClaimOut(
        text=claim.text,
        citation_anchor_ids=list(claim.citation_anchor_ids),
        confidence=claim.confidence,
        data=[
            CitedDatumOut(
                value=str(datum.value),
                unit=datum.unit,
                period=datum.period,
                basis=datum.basis,
                anchor_id=datum.anchor_id,
            )
            for datum in claim.data
        ],
    )


def _passage_out(passage: Passage) -> PassageOut:
    return PassageOut(
        id=passage.id,
        anchor_id=passage.anchor.anchor_id,
        text=passage.text,
        kind=passage.kind,
        parse_version=passage.parse_version,
        manifestation_id=passage.manifestation_id,
    )


def _answer_out(
    answer: Answer,
    *,
    context: AppContext,
    cache_hit: bool = False,
    dropped: tuple[str, ...] = (),
) -> AnswerOut:
    """Shape a verified answer for the wire, marked under Article 50 — abstentions included."""
    disclosed = mark_answer(answer, model_version=context.arms.generator.version)
    return AnswerOut(
        abstained=answer.abstained,
        reason=answer.reason,
        claims=[_claim_out(c) for c in answer.claims],
        ai_disclosure=disclosed.disclosure.notice,
        model_stamp=context.arms.stamp,
        cache_hit=cache_hit,
        rights_dropped_anchor_ids=list(dropped),
    )


def _enforce_quota(context: AppContext, entitlement: Entitlement) -> None:
    """Fail closed before the expensive path runs (ADR-023 margin + ADR-026 abuse control)."""
    decision = context.quota.check(entitlement.billing_tenant_id, AI_METER)
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"quota exhausted for {decision.meter}",
        )


def _meter(
    context: AppContext,
    entitlement: Entitlement,
    *,
    cache_hit: bool,
    idempotency_key: str | None,
) -> None:
    """Attribute usage to the acting tenant, never to a document's scope (ADR-038).

    The de-duplication key comes from the caller's ``Idempotency-Key`` header. M8 made metering
    idempotent so a retried request cannot double-bill; that guarantee only reaches the wire if the
    *caller* can name the retry. Minting a fresh key here would satisfy the meter's signature while
    silently discarding the property it exists to provide — a client retrying after a timeout would
    be billed twice. Absent the header we fall back to a fresh key, which is the honest reading: a
    request that does not identify itself as a retry is a new request.
    """
    context.meter.record(
        UsageEvent.for_operation(
            entitlement,
            idempotency_key=idempotency_key or uuid.uuid4().hex,
            operation=OP_AI_ANSWER,
            model=context.arms.generator.version,
            cache_hit=cache_hit,
        )
    )


@router.get("/healthz", response_model=HealthOut)
def healthz(context: ContextDep) -> HealthOut:
    return HealthOut(status="ok", ai_tier=context.arms.tier, model_stamp=context.arms.stamp)


@router.get("/v1/disclosure")
def disclosure() -> dict[str, str]:
    """Article 50: users are told, up front, that they are interacting with an AI system."""
    return {"notice": interaction_disclosure()}


@router.post("/v1/search", response_model=SearchResultOut)
def search(
    body: SearchRequest,
    context: ContextDep,
    entitlement: EntitlementDep,
) -> SearchResultOut:
    """Filtered hybrid retrieval under the caller's `search` profile (ADR-013/050)."""
    result = retrieve(
        body.query,
        embedder=context.embedder,
        vectors=context.vectors,
        lexical=context.lexical,
        metadata=context.metadata,
        profile=entitlement.profile("search"),
        control_fields_by_id=context.control_fields_by_id,
        reranker=context.arms.reranker,
        top_k=body.top_k,
    )
    return SearchResultOut(
        passages=[_passage_out(p) for p in result.children], total=len(result.children)
    )


@router.get("/v1/passages/{passage_id}", response_model=PassageOut)
def get_passage(
    passage_id: str,
    context: ContextDep,
    entitlement: EntitlementDep,
) -> PassageOut:
    """Resolve one passage for the reader — the anchor→highlight target (ADR-025)."""
    passage = context.metadata.get_passage(passage_id)
    if passage is not None:
        # Prefer the authoritative control fields; fall back to the denormalised copy on the
        # passage itself, exactly as retrieval's closure re-check does, so the two enforcement
        # points can never disagree about the same passage.
        fields = context.control_fields_by_id.get(passage.id) or ControlFields.of(passage)
        permitted = entitlement.profile("read").permits(fields)
    else:
        permitted = False

    # A passage the caller may not read is reported as absent, never as forbidden: a 403 here
    # would confirm the row exists, and an existence oracle is itself a cross-tenant leak (G1).
    if passage is None or not permitted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="passage not found")
    return _passage_out(passage)


@router.post("/v1/ask", response_model=AnswerOut)
def ask(
    body: AskRequest,
    context: ContextDep,
    entitlement: EntitlementDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> AnswerOut:
    """One grounded, cited, verified answer — or an honest abstention (ADR-015/035/047)."""
    require_feature(entitlement, "ai_answers")
    _enforce_quota(context, entitlement)

    result = answer_query(
        body.query,
        entitlement=entitlement,
        embedder=context.embedder,
        vectors=context.vectors,
        lexical=context.lexical,
        metadata=context.metadata,
        control_fields_by_id=context.control_fields_by_id,
        generator=context.arms.generator,
        reranker=context.arms.reranker,
        judge=context.arms.judge,
        sor=context.sor,
        cache=context.cache,
        index_version=context.index_version,
        parse_version=context.parse_version,
        top_k=body.top_k,
    )
    _meter(context, entitlement, cache_hit=result.cache_hit, idempotency_key=idempotency_key)
    return _answer_out(
        result.answer,
        context=context,
        cache_hit=result.cache_hit,
        dropped=result.sor_dropped_ids,
    )


def _sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.post("/v1/ask/stream")
def ask_stream(
    body: AskRequest,
    context: ContextDep,
    entitlement: EntitlementDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> StreamingResponse:
    """Claim-by-claim SSE, each claim emitted only after it passes the gate (ADR-047).

    Ordering is the guarantee: the source set is disclosed first so the reader has real, checkable
    provenance immediately, then verified claims, then a terminal event. Nothing is ever shown and
    retracted, because ``stream_query`` only yields what has already passed.
    """
    require_feature(entitlement, "ai_answers")
    _enforce_quota(context, entitlement)

    def emit() -> Iterator[str]:
        yield _sse("disclosure", {"notice": interaction_disclosure()})
        for event in stream_query(
            body.query,
            entitlement=entitlement,
            embedder=context.embedder,
            vectors=context.vectors,
            lexical=context.lexical,
            metadata=context.metadata,
            control_fields_by_id=context.control_fields_by_id,
            generator=context.arms.generator,
            reranker=context.arms.reranker,
            judge=context.arms.judge,
            sor=context.sor,
            cache=context.cache,
            index_version=context.index_version,
            parse_version=context.parse_version,
            top_k=body.top_k,
        ):
            if isinstance(event, SourceSetEvent):
                yield _sse("sources", {"anchor_ids": list(event.anchor_ids)})
            elif isinstance(event, VerifiedClaimEvent):
                yield _sse("claim", _claim_out(event.claim).model_dump())
            elif isinstance(event, AbstentionEvent):
                yield _sse("abstention", {"reason": event.reason})
            elif isinstance(event, CompleteEvent):
                yield _sse("complete", {"model_stamp": context.arms.stamp})
        # Metered only after the stream completes: a client that disconnects mid-answer did
        # not receive one, and billing for it would be the same defect as double-billing.
        _meter(context, entitlement, cache_hit=False, idempotency_key=idempotency_key)

    return StreamingResponse(
        emit(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


__all__ = ["router"]
