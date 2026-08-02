"""Streaming after verification — sources first, verified-only, never retract (ADR-047)."""

from __future__ import annotations

from policy_api.generation.stream import (
    AbstentionEvent,
    CompleteEvent,
    SourceSetEvent,
    VerifiedClaimEvent,
    stream_answer,
)
from policy_schema.models import Claim

_DEFICIT = "The fiscal deficit rose to 5.2 percent of GDP in 2023."
_CLOSURE = {"a1": _DEFICIT, "a2": "Revenue fell sharply."}
_ALLOWED = ["a1", "a2"]


def test_sources_are_disclosed_before_any_claim() -> None:
    events = list(
        stream_answer(
            [Claim(text=_DEFICIT, citation_anchor_ids=["a1"])],
            source_anchor_ids=["a1", "a2"],
            closure_text_by_anchor=_CLOSURE,
            allowed_anchor_ids=_ALLOWED,
        )
    )
    assert isinstance(events[0], SourceSetEvent)
    assert events[0].anchor_ids == ("a1", "a2")
    first_claim = next(i for i, e in enumerate(events) if isinstance(e, VerifiedClaimEvent))
    assert first_claim > 0  # a source event precedes the first claim


def test_only_verified_claims_are_emitted_never_retracted() -> None:
    good = Claim(text=_DEFICIT, citation_anchor_ids=["a1"])  # quotes the source -> passes
    invented = Claim(
        text="Inflation hit thirty percent in coastal cities.", citation_anchor_ids=["a1"]
    )
    fabricated = Claim(text="x", citation_anchor_ids=["ghost"])  # out of closure -> L1 fails

    events = list(
        stream_answer(
            [good, invented, fabricated],
            source_anchor_ids=["a1"],
            closure_text_by_anchor=_CLOSURE,
            allowed_anchor_ids=_ALLOWED,
        )
    )
    emitted = [e.claim.text for e in events if isinstance(e, VerifiedClaimEvent)]
    assert emitted == [_DEFICIT]  # nothing unverified is ever rendered
    assert isinstance(events[-1], CompleteEvent)


def test_abstention_is_a_terminal_state_not_a_disappearance() -> None:
    fabricated = Claim(text="x", citation_anchor_ids=["ghost"])
    events = list(
        stream_answer(
            [fabricated],
            source_anchor_ids=["a1"],
            closure_text_by_anchor=_CLOSURE,
            allowed_anchor_ids=_ALLOWED,
        )
    )
    assert not any(isinstance(e, VerifiedClaimEvent) for e in events)
    assert any(isinstance(e, AbstentionEvent) for e in events)
    assert isinstance(events[-1], CompleteEvent)
