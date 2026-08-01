"""Filtered-recall harness math (ADR-050) — the per-profile slice read-out and its gate."""

from __future__ import annotations

import pytest
from policy_eval.filtered_recall import HARSH_SELECTIVITY, measure_filtered_recall
from policy_eval.tier1 import Judgement

_JUDGEMENTS = [
    Judgement("q1", "a1", parse_version=1, grade=3),
    Judgement("q2", "a2", parse_version=1, grade=3),
]


def test_measures_recall_per_profile_and_carries_selectivity() -> None:
    runs = {
        "search": {"q1": ["a1"], "q2": ["a2"]},  # both found
        "ai_generate": {"q1": ["a1"], "q2": ["z"]},  # one missed under a tighter predicate
    }
    selectivity = {"search": 0.9, "ai_generate": 0.01}
    report = measure_filtered_recall(_JUDGEMENTS, runs, selectivity, k=10)

    assert report.recall("search") == 1.0
    assert report.recall("ai_generate") == 0.5
    assert report.min_recall() == 0.5
    # Ordered by ascending selectivity, so the harsh case comes first.
    assert report.per_profile[0].profile == "ai_generate"


def test_harsh_case_flagged_and_gate_reads_the_floor() -> None:
    runs = {"tight": {"q1": ["a1"], "q2": ["a2"]}}
    report = measure_filtered_recall(_JUDGEMENTS, runs, {"tight": HARSH_SELECTIVITY}, k=10)
    assert report.harsh_cases()[0].profile == "tight"
    # Recall holds at 1.0 even at harsh selectivity — the ADR-050 structural claim.
    assert report.holds_at_or_above(1.0)


def test_gate_fails_when_a_profile_drops_below_floor() -> None:
    runs = {"leaky": {"q1": ["a1"], "q2": ["nope"]}}
    report = measure_filtered_recall(_JUDGEMENTS, runs, {"leaky": 0.02}, k=10)
    assert not report.holds_at_or_above(0.9)
    assert report.recall("leaky") == pytest.approx(0.5)
