"""Claim-by-claim streaming *after* verification — never render an unverified claim (ADR-047).

Token-by-token streaming necessarily paints unverified text on screen; buffering the whole answer
misses the latency target. The resolution is to stream at the granularity the whole architecture
already reasons in — the **claim bound to an anchor** — so the gate and the transport agree instead
of compete:

* **Sources first (honest progressive disclosure).** The resolved retrieval set — anchors,
  provenance, rights — is emitted as soon as retrieval completes. Real, checkable information, not a
  spinner, and independently useful; this is what fills ``time-to-first-source < 1s``.
* **Verified-only rendering.** A claim is emitted **only after it passes** L1 → L2/L3. A claim is
  never shown and then retracted; an abstaining answer emits an abstention *state*, not a
  disappearance.
* **Pipelined verification.** Each completed claim is verified while the next is generated. The
  overlap is real async orchestration against a live model (the seam); the *ordering guarantee* —
  sources before any claim, and no unverified claim ever — is what this module makes structural and
  what the tests assert.

The SSE/FastAPI transport that serialises these events over the wire is the boundary seam (as the
Next.js server was in M6); this is the event source it wraps.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from policy_schema.interfaces import EntailmentJudge
from policy_schema.models import Claim

from policy_api.generation.verify import verify_claim

_ABSTENTION_REASON = "insufficient evidence in the available sources"


@dataclass(frozen=True, slots=True)
class SourceSetEvent:
    """First event, always: the resolved retrieval set for provenance/rights display (ADR-047)."""

    anchor_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VerifiedClaimEvent:
    """A claim that has *passed* the gate — carries gate-derived confidence, never a rank score."""

    claim: Claim


@dataclass(frozen=True, slots=True)
class AbstentionEvent:
    """The abstention state, rendered — emitted when no claim survived verification."""

    reason: str = _ABSTENTION_REASON


@dataclass(frozen=True, slots=True)
class CompleteEvent:
    """Terminal event: the stream is finished."""


Event = SourceSetEvent | VerifiedClaimEvent | AbstentionEvent | CompleteEvent


def stream_answer(
    claims: Sequence[Claim],
    *,
    source_anchor_ids: Sequence[str],
    closure_text_by_anchor: Mapping[str, str],
    allowed_anchor_ids: Sequence[str],
    judge: EntailmentJudge | None = None,
    escalation_judge: EntailmentJudge | None = None,
) -> Iterator[Event]:
    """Yield sources first, then each verified claim, then a terminal event (ADR-047).

    Nothing unverified is ever yielded, and a claim is never yielded then withdrawn — the abstention
    is a distinct terminal *state*, not a retraction.
    """
    from policy_api.generation.verify import LexicalEntailmentJudge

    judge = judge or LexicalEntailmentJudge()
    yield SourceSetEvent(anchor_ids=tuple(source_anchor_ids))

    emitted = 0
    for claim in claims:
        verdict = verify_claim(
            claim,
            closure_text_by_anchor=closure_text_by_anchor,
            allowed_anchor_ids=allowed_anchor_ids,
            judge=judge,
            escalation_judge=escalation_judge,
        )
        if verdict.passed:
            yield VerifiedClaimEvent(claim=verdict.claim)
            emitted += 1

    if emitted == 0:
        yield AbstentionEvent()
    yield CompleteEvent()


__all__ = [
    "AbstentionEvent",
    "CompleteEvent",
    "Event",
    "SourceSetEvent",
    "VerifiedClaimEvent",
    "stream_answer",
]
