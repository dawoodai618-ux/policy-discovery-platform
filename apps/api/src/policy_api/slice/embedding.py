"""Local BGE embedding — ADR-014's self-hosted residency arm (ADR-052).

Real model, no API key, behind the ADR-011 version-stamped ``EmbeddingModel`` interface,
so swapping to hosted Voyage later is a blue/green config change, not a rewrite. BGE uses
an asymmetric query/passage convention; ``fastembed`` exposes both.
"""

from __future__ import annotations

from collections.abc import Sequence

_DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
_DEFAULT_DIM = 384


class BgeEmbedding:
    """fastembed BGE-small (ONNX, CPU). Implements ``policy_schema.EmbeddingModel``."""

    def __init__(self, model_name: str = _DEFAULT_MODEL, dim: int = _DEFAULT_DIM) -> None:
        from fastembed import TextEmbedding

        self.name = model_name
        self.version = "fastembed"
        self.dim = dim
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed passages (documents)."""
        return [[float(x) for x in vec] for vec in self._model.embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        """Embed a query with BGE's search-side instruction."""
        vec = next(iter(self._model.query_embed(text)))
        return [float(x) for x in vec]
