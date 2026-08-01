"""Gate: near-duplicates cluster into one Work; ambiguous pairs route to review (ADR-009)."""

from __future__ import annotations

from policy_ingest.dedup import cluster_works, minhash, shingles, signature_jaccard

_BASE = (
    "The national fiscal deficit rose to 5.2 percent of GDP in 2023, driven by higher "
    "debt servicing costs and a shortfall in tax revenue relative to the annual budget target."
)
# Same report re-published by an aggregator: light edits, same substance.
_NEAR = (
    "The national fiscal deficit rose to 5.2 percent of GDP in 2023, driven by higher debt "
    "servicing costs and a shortfall in tax revenue against the annual budget target overall."
)
_OTHER = (
    "Renewable electricity generation capacity expanded by twelve percent last year as solar "
    "and wind installations outpaced new fossil-fuel plants across the region's power grid."
)


def test_minhash_estimates_are_high_for_near_duplicates() -> None:
    sim = signature_jaccard(minhash(shingles(_BASE)), minhash(shingles(_NEAR)))
    assert sim > 0.6
    far = signature_jaccard(minhash(shingles(_BASE)), minhash(shingles(_OTHER)))
    assert far < 0.2


def test_near_duplicates_cluster_into_one_work() -> None:
    result = cluster_works(
        [("doc-a", _BASE), ("doc-b", _NEAR), ("doc-c", _OTHER)],
        merge_threshold=0.6,
    )
    # doc-a and doc-b land in the same Work; doc-c is its own.
    members = {frozenset(v) for v in result.works.values()}
    assert frozenset({"doc-a", "doc-b"}) in members
    assert frozenset({"doc-c"}) in members
    assert len(result.works) == 2


def test_ambiguous_pair_routes_to_review_not_merge() -> None:
    # With a high merge bar and a low review floor, a genuine near-duplicate pair is
    # ambiguous rather than auto-merged — it must be a human decision, not a silent one.
    result = cluster_works(
        [("doc-a", _BASE), ("doc-b", _NEAR)],
        merge_threshold=0.98,
        review_low=0.4,
    )
    assert result.review == [("doc-a", "doc-b")]
    # Not merged: two separate Works survive.
    assert len(result.works) == 2
