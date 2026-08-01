"""Tier-1 retrieval metrics (ADR-019): nDCG@k, MRR, recall@k over graded judgements.

Pure functions over a ranked list of **anchor ids** and a ``{anchor_id: grade}`` map.
Grades are the ADR-040 scale — ``0`` not relevant · ``1`` marginal · ``2`` relevant ·
``3`` directly answers. "Relevant" for the binary metrics (MRR, recall) defaults to
``grade >= 2``; nDCG uses the full graded gain, which is exactly why the ADR-013
cross-encoder's *relevant vs. actually-answers* distinction is visible to the metric.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

RELEVANT_GRADE = 2  # grade >= this counts as "relevant" for MRR / recall


def _dcg(gains: Sequence[float]) -> float:
    return sum(gain / math.log2(i + 2) for i, gain in enumerate(gains))


def ndcg_at_k(ranked: Sequence[str], grades: Mapping[str, int], k: int) -> float:
    """Normalised discounted cumulative gain over the top ``k`` (graded gain ``2^g - 1``)."""
    gains = [float(2 ** grades.get(anchor_id, 0) - 1) for anchor_id in ranked[:k]]
    ideal = sorted((2**g - 1 for g in grades.values()), reverse=True)[:k]
    idcg = _dcg([float(g) for g in ideal])
    return _dcg(gains) / idcg if idcg > 0 else 0.0


def mrr(
    ranked: Sequence[str], grades: Mapping[str, int], relevant_grade: int = RELEVANT_GRADE
) -> float:
    """Reciprocal rank of the first relevant anchor; ``0.0`` if none is retrieved."""
    for i, anchor_id in enumerate(ranked):
        if grades.get(anchor_id, 0) >= relevant_grade:
            return 1.0 / (i + 1)
    return 0.0


def recall_at_k(
    ranked: Sequence[str],
    grades: Mapping[str, int],
    k: int,
    relevant_grade: int = RELEVANT_GRADE,
) -> float:
    """Fraction of all relevant anchors that appear in the top ``k``."""
    relevant = {a for a, g in grades.items() if g >= relevant_grade}
    if not relevant:
        return 0.0
    hits = sum(1 for anchor_id in ranked[:k] if anchor_id in relevant)
    return hits / len(relevant)


__all__ = ["RELEVANT_GRADE", "mrr", "ndcg_at_k", "recall_at_k"]
