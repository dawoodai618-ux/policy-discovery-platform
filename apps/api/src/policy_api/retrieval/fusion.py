"""Reciprocal Rank Fusion — the ADR-013 stage-2 combiner.

RRF fuses candidate lists on **rank, not score**, which is the whole point: BM25 scores are
unbounded while cosine sits in [-1, 1], so any score-space blend lets one arm dominate and
needs per-corpus tuning. RRF needs essentially none — the right property for a heterogeneous,
multi-source grey-literature corpus (ADR-013).

``score(d) = Σ_arm 1 / (k + rank_arm(d))`` over the arms that ranked ``d`` (rank is 0-based
here, so the top item contributes ``1/(k+1)``). ``k ≈ 60`` is the standard, tuning-free default.
"""

from __future__ import annotations

from collections.abc import Sequence

RRF_K = 60  # ADR-013 default; fusion is deliberately near-tuning-free


def rrf_fuse(rankings: Sequence[Sequence[str]], *, k: int = RRF_K) -> list[tuple[str, float]]:
    """Fuse ranked id lists into one list, highest RRF score first.

    Each element of ``rankings`` is one arm's ranked passage ids (best first). Ties break by
    first appearance across the arms, so the fusion is deterministic.
    """
    scores: dict[str, float] = {}
    order: dict[str, int] = {}
    seen = 0
    for arm in rankings:
        for rank, passage_id in enumerate(arm):
            scores[passage_id] = scores.get(passage_id, 0.0) + 1.0 / (k + rank + 1)
            if passage_id not in order:
                order[passage_id] = seen
                seen += 1
    return sorted(scores.items(), key=lambda kv: (-kv[1], order[kv[0]]))


__all__ = ["RRF_K", "rrf_fuse"]
