"""Cross-encoder rerank — ADR-013 stage 3, the precision@k a grounding-gated product needs.

The real default is a hosted cross-encoder (Cohere Rerank 3.5 / Voyage rerank-2.5) with
BGE-reranker as the residency arm; both are version-stamped ``Reranker`` swaps decided by the
ADR-014/019 bake-off. The CI defaults here are deterministic:

* :class:`IdentityReranker` — a true pass-through, for the facet-browse path where reranking is
  skipped for latency (ADR-013 "per-path"), and as the honest M1-equivalent baseline.
* :class:`LexicalOverlapReranker` — scores a candidate by query/term overlap. It is not a real
  cross-encoder, but it *reorders*, so the pipeline's stage-3 wiring and the "rerank changes the
  order" property are exercised without a provider call.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.interfaces import VectorHit

from policy_api.retrieval.lexical import _tokenize


class IdentityReranker:
    """Keeps fusion order; the per-path 'rerank off' choice made concrete (ADR-013)."""

    name = "identity-rerank"
    version = "1"

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[VectorHit]:
        n = len(candidates)
        return [(pid, float(n - i)) for i, (pid, _text) in enumerate(candidates)]


class LexicalOverlapReranker:
    """Deterministic stand-in cross-encoder: score = |query terms ∩ candidate terms| (ADR-054)."""

    name = "lexical-overlap-rerank"
    version = "1"

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[VectorHit]:
        query_terms = set(_tokenize(query))
        scored: list[VectorHit] = []
        for i, (pid, text) in enumerate(candidates):
            overlap = len(query_terms & set(_tokenize(text)))
            # Blend in a tiny position prior so ties fall back to fusion order, deterministically.
            scored.append((pid, overlap - i * 1e-6))
        scored.sort(key=lambda h: (-h[1], h[0]))
        return scored


__all__ = ["IdentityReranker", "LexicalOverlapReranker"]
