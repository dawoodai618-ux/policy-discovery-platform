"""Tier-1 runner smoke test — the harness runs its golden-file mechanism (M3 done-criterion).

Marked ``g3``: this is the retrieval half of the eval gate. It runs on the placeholder
goldens (real labels arrive with the M5 panel) and asserts the mechanism, not a quality bar.
"""

from __future__ import annotations

import pytest
from policy_eval.goldens import load_tier1_judgements
from policy_eval.tier1 import Judgement, run_tier1

pytestmark = pytest.mark.g3


def test_perfect_run_scores_one() -> None:
    judgements = [
        Judgement("q1", "anc-a", 1, 3),
        Judgement("q1", "anc-b", 1, 2),
        Judgement("q1", "anc-c", 1, 0),
    ]
    run = {"q1": ["anc-a", "anc-b", "anc-c"]}
    report = run_tier1(judgements, run, k=10)
    assert report.n_queries == 1
    assert report.ndcg == 1.0
    assert report.mrr == 1.0
    assert report.recall == 1.0


def test_missing_query_scores_zero() -> None:
    judgements = [Judgement("q1", "anc-a", 1, 3)]
    report = run_tier1(judgements, run={}, k=10)
    assert report.ndcg == 0.0 and report.recall == 0.0 and report.mrr == 0.0


def test_runs_on_the_shipped_golden_set() -> None:
    """The runner works on whatever ground truth is currently shipped.

    Counts are derived from the loaded set rather than hardcoded: the golden set is expected to be
    replaced (ADR-060 swapped the placeholder for converted QASPER labels, and a policy-domain
    slice is still to come). A test that pins the size fails on every legitimate corpus change,
    which trains people to edit the assertion instead of reading it.
    """
    judgements = load_tier1_judgements()
    assert judgements, "the shipped golden set should not be empty"

    # A retriever that returns exactly the graded anchors, best-first per query.
    run: dict[str, list[str]] = {}
    for j in sorted(judgements, key=lambda j: -j.grade):
        run.setdefault(j.query_id, []).append(j.anchor_id)

    report = run_tier1(judgements, run, k=10)

    assert report.n_queries == len({j.query_id for j in judgements})
    for value in report.as_metrics().values():
        assert 0.0 <= value <= 1.0
    # A perfect run over the graded anchors is the upper bound the real retriever is scored against.
    assert report.ndcg > 0.0
