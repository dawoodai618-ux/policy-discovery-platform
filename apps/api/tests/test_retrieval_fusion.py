"""RRF fusion unit tests (ADR-013)."""

from __future__ import annotations

from policy_api.retrieval.fusion import RRF_K, rrf_fuse


def test_rrf_rewards_agreement_across_arms() -> None:
    # "b" is rank-2 in both arms; "a" and "x" each top exactly one. Agreement should lift "b"
    # above either single-arm leader once k dampens the rank-1 advantage... but with k=60 the
    # rank-1 items still win; the point is that "b" outranks items that appear in only one arm
    # at a worse rank.
    vector = ["a", "b", "c"]
    lexical = ["x", "b", "y"]
    fused = dict(rrf_fuse([vector, lexical]))
    assert fused["b"] > fused["c"]
    assert fused["b"] > fused["y"]
    # "b" appears twice, so it must beat "a" which appears once at the same best rank.
    assert fused["b"] > fused["a"]


def test_rrf_is_rank_based_not_score_based() -> None:
    # Scores are never passed in — only rank order — so an unbounded BM25 scale cannot dominate.
    order = [pid for pid, _ in rrf_fuse([["a", "b"], ["b", "a"]])]
    # Symmetric input → both share the same fused score; deterministic tie-break by first-seen.
    assert set(order) == {"a", "b"}
    assert order[0] == "a"  # "a" seen first (vector arm rank-1)


def test_rrf_score_formula() -> None:
    (top,) = rrf_fuse([["only"]])
    assert top == ("only", 1.0 / (RRF_K + 1))


def test_rrf_empty() -> None:
    assert rrf_fuse([[], []]) == []
