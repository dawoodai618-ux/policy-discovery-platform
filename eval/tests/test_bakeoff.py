"""Bake-off harness (ADR-014/019): candidates are chosen by eval, not asserted."""

from __future__ import annotations

from policy_eval.bakeoff import Candidate, run_bakeoff
from policy_eval.tier1 import Judgement

# Two queries; the relevant anchor per query is graded 3 (directly answers).
_JUDGEMENTS = [
    Judgement("q1", "a1", parse_version=1, grade=3),
    Judgement("q2", "a2", parse_version=1, grade=3),
]
# Incumbent baseline ranks the relevant anchor second on both queries.
_BASELINE = {"q1": ["x", "a1"], "q2": ["y", "a2"]}


def test_bakeoff_picks_the_candidate_that_beats_baseline() -> None:
    candidates = [
        # "contextual" arm (ADR-051) puts the answer first — a real improvement.
        Candidate("contextual", {"q1": ["a1", "x"], "q2": ["a2", "y"]}),
        # "regression" arm loses the answer entirely.
        Candidate("regression", {"q1": ["x"], "q2": ["y"]}),
    ]
    result = run_bakeoff(_JUDGEMENTS, candidates, _BASELINE, metric="ndcg")

    assert result.winner == "contextual"
    assert result.outcome("contextual").beats_baseline
    assert not result.outcome("regression").beats_baseline
    # The regression arm's gate BLOCKS — a non-beating candidate never ships (ADR-031).
    assert result.outcome("regression").gate.blocks


def test_bakeoff_declares_no_winner_when_nothing_beats_baseline() -> None:
    candidates = [Candidate("no-change", dict(_BASELINE))]
    result = run_bakeoff(_JUDGEMENTS, candidates, _BASELINE, metric="ndcg", min_delta=0.01)
    assert result.winner is None
    assert result.outcome("no-change").gate.blocks


def test_bakeoff_honours_the_chosen_metric() -> None:
    # A candidate can win on recall but not nDCG; the harness reads out whichever is asked.
    candidates = [Candidate("c", {"q1": ["a1", "x"], "q2": ["a2", "y"]})]
    on_recall = run_bakeoff(_JUDGEMENTS, candidates, _BASELINE, metric="recall")
    assert on_recall.baseline_value == 1.0  # baseline already recalls both within k
