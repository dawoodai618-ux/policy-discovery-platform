"""The L1+L2/L3 grounding gate — no unverified claim ever ships (ADR-015/043/046)."""

from __future__ import annotations

import pytest
from policy_api.generation.testing import ConstantJudge
from policy_api.generation.verify import (
    BORDERLINE_BAND,
    L2_THRESHOLD,
    LexicalEntailmentJudge,
    l1_valid,
    l3_reconcile,
    verify,
    verify_claim,
)
from policy_schema.models import CitedDatum, Claim

pytestmark = pytest.mark.g3  # generation eval gate (ADR-019/031)

_DEFICIT = "The fiscal deficit rose to 5.2 percent of GDP in 2023."
_CLOSURE = {"a1": _DEFICIT, "a2": "Government revenue from taxation fell sharply."}
_ALLOWED = ["a1", "a2"]


def _prose(text: str, anchors: list[str]) -> Claim:
    return Claim(text=text, citation_anchor_ids=anchors)


def test_l1_rejects_uncited_and_out_of_closure() -> None:
    assert not l1_valid(_prose("x", []), _ALLOWED)  # no citation
    assert not l1_valid(_prose("x", ["a1", "ghost"]), _ALLOWED)  # one anchor outside closure
    assert l1_valid(_prose("x", ["a1"]), _ALLOWED)


def test_l2_keeps_entailed_prose_and_abstains_on_unsupported() -> None:
    # A claim that quotes its source passes L2; a claim about absent content fails it.
    supported = _prose(_DEFICIT, ["a1"])
    invented = _prose("The unemployment rate reached eleven percent in Sindh province.", ["a1"])

    answer, verdicts = verify(
        [supported, invented],
        closure_text_by_anchor=_CLOSURE,
        allowed_anchor_ids=_ALLOWED,
        judge=LexicalEntailmentJudge(),
    )
    kept = {c.text for c in answer.claims}
    assert supported.text in kept
    assert invented.text not in kept
    # Surfaced confidence is the gate's own signal, not a retrieval score (ADR-047).
    supported_verdict = next(v for v in verdicts if v.claim.text == supported.text)
    assert supported_verdict.passed and supported_verdict.claim.confidence == pytest.approx(1.0)


def test_l2_borderline_band_escalates_to_opus_adjudicator() -> None:
    # A judge scoring exactly at the threshold is borderline; the escalation judge decides.
    claim = _prose(_DEFICIT, ["a1"])
    at_threshold = ConstantJudge(L2_THRESHOLD)
    opus_rejects = ConstantJudge(L2_THRESHOLD - BORDERLINE_BAND - 0.2, name="opus")

    verdict = verify_claim(
        claim,
        closure_text_by_anchor=_CLOSURE,
        allowed_anchor_ids=_ALLOWED,
        judge=at_threshold,
        escalation_judge=opus_rejects,
    )
    assert verdict.escalated and not verdict.passed


def test_l3_reconciles_exact_and_rejects_near_miss_wrong_unit_wrong_period() -> None:
    good = CitedDatum(value="5.2", anchor_id="a1", unit="percent", period="2023")
    assert l3_reconcile(good, _DEFICIT)

    assert not l3_reconcile(CitedDatum(value="5.3", anchor_id="a1"), _DEFICIT)  # digit off
    assert not l3_reconcile(  # value present but a different basis than the source states
        CitedDatum(value="5.2", anchor_id="a1", unit="percent of revenue"), _DEFICIT
    )
    assert not l3_reconcile(  # value present but the source names a different year
        CitedDatum(value="5.2", anchor_id="a1", period="2024"), _DEFICIT
    )


def test_numeric_claim_takes_the_l3_route_not_l2() -> None:
    # A numeric claim is verified by L1+L3; a fabricated number fails L3 and is dropped.
    good = Claim(
        text="deficit", citation_anchor_ids=["a1"], data=(CitedDatum("5.2", "a1", "percent"),)
    )
    bad = Claim(text="deficit", citation_anchor_ids=["a1"], data=(CitedDatum("9.9", "a1"),))

    answer, verdicts = verify(
        [good, bad], closure_text_by_anchor=_CLOSURE, allowed_anchor_ids=_ALLOWED
    )
    assert [c.data for c in answer.claims] == [good.data]  # only the reconciled datum survives
    good_verdict = next(v for v in verdicts if v.claim.data == good.data)
    assert good_verdict.l3 is True and good_verdict.l2_score is None
