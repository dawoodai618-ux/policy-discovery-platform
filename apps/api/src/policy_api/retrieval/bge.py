"""Local cross-encoder rerank — ADR-014's residency arm, promoted to default by ADR-059.

ADR-013 stage 3 wants a genuine cross-encoder: bi-encoder retrieval scores a query and a passage
independently, so it cannot see their interaction, and precision@k is what a grounding-gated
product actually spends. The hosted candidates (Cohere Rerank 3.5, Voyage rerank-2.5) and the
self-hosted BGE arm were always meant to be decided by bake-off (ADR-014); with hosted inference
unfunded, the residency arm becomes the default and the hosted arms stay selectable.

Reranking locally also removes the last component that would have shipped query text and passage
text to a third party on the *search* path, which is why Chain E's egress column empties out under
ADR-059 rather than merely shrinking.

Runs on ONNX through ``fastembed`` — the same optional dependency the M4 live embedder already
uses (ADR-054), so a bare CI installs nothing and falls back to the deterministic
``LexicalOverlapReranker``. Import of this module never requires fastembed.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.interfaces import VectorHit

# Base-size BGE reranker: the quality/footprint point that fits alongside the NLI judge and
# Postgres on a 12 GB CPU-only host (ADR-059).
DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-base"


class BgeReranker:
    """Local ONNX cross-encoder implementing the ADR-013 stage-3 ``Reranker`` interface."""

    name = "bge-reranker"

    def __init__(self, model_id: str = DEFAULT_RERANK_MODEL) -> None:
        try:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
        except ImportError as exc:  # pragma: no cover - exercised by the optional-dep skip
            raise ImportError(
                "BgeReranker needs the local-models extra: `uv sync --extra local-models`"
            ) from exc
        self._encoder = TextCrossEncoder(model_name=model_id)
        self.version = model_id

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[VectorHit]:
        if not candidates:
            return []
        documents = [text for _pid, text in candidates]
        scores = list(self._encoder.rerank(query, documents))
        hits: list[VectorHit] = [
            (pid, float(score)) for (pid, _text), score in zip(candidates, scores, strict=True)
        ]
        # Descending by score; passage id breaks ties so the order is total and reproducible —
        # a reranker feeding an eval gate must not permute under equal scores.
        hits.sort(key=lambda hit: (-hit[1], hit[0]))
        return hits


def try_default_reranker() -> BgeReranker | None:
    """Return a :class:`BgeReranker` if the extra is installed and weights load, else ``None``."""
    try:
        return BgeReranker()
    except Exception:  # noqa: BLE001 - missing extra, no weights cached, or offline
        return None


__all__ = ["DEFAULT_RERANK_MODEL", "BgeReranker", "try_default_reranker"]
