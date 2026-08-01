"""Tier-1 metric unit tests — known inputs with hand-checkable outputs."""

from __future__ import annotations

import math

from policy_eval.metrics import mrr, ndcg_at_k, recall_at_k

# a=directly-answers(3), b=relevant(2), c=marginal(1), d=not-relevant(0)
GRADES = {"a": 3, "b": 2, "c": 1, "d": 0}


def test_ndcg_perfect_ranking_is_one() -> None:
    ranked = ["a", "b", "c", "d"]  # already ideal by grade
    assert ndcg_at_k(ranked, GRADES, k=4) == 1.0


def test_ndcg_penalises_a_bad_ranking() -> None:
    good = ndcg_at_k(["a", "b", "c", "d"], GRADES, k=4)
    bad = ndcg_at_k(["d", "c", "b", "a"], GRADES, k=4)
    assert 0.0 < bad < good == 1.0


def test_ndcg_empty_run_is_zero() -> None:
    assert ndcg_at_k([], GRADES, k=4) == 0.0


def test_mrr_is_reciprocal_of_first_relevant_rank() -> None:
    # first grade>=2 is "b" at position 2 (1-indexed) -> 1/2
    assert mrr(["c", "b", "a"], GRADES) == 0.5


def test_mrr_zero_when_no_relevant_retrieved() -> None:
    assert mrr(["c", "d"], GRADES) == 0.0


def test_recall_at_k_counts_relevant_in_top_k() -> None:
    # relevant set = {a, b}; top-2 contains only "a" -> recall 0.5
    assert recall_at_k(["a", "c", "b"], GRADES, k=2) == 0.5
    assert math.isclose(recall_at_k(["a", "c", "b"], GRADES, k=3), 1.0)
