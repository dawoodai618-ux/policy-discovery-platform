"""Bag-of-words embedder — a deterministic, *semantically meaningful* local default (ADR-055).

Analogous to the ingest pipeline's ``DeterministicEmbedder`` but not blind: texts that share
tokens land near each other in cosine space, so the vector arm is a real retrieval signal in CI
(a query and the passage that answers it overlap) rather than noise. This is what lets recall be
a meaningful number without a hosted model. The hosted (Voyage-class) and self-hosted (BGE-M3)
embedders are the ADR-014 bake-off field and swap in behind the same ``EmbeddingModel``
interface; the ADR-052 ``BgeEmbedding`` remains the live-test embedder.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from policy_api.retrieval.lexical import _tokenize


class BagOfWordsEmbedder:
    """Hashing bag-of-words vectors over a fixed number of buckets; stable across processes."""

    name = "bag-of-words"
    version = "1"
    dim = 128

    def _bucket(self, token: str) -> int:
        return int.from_bytes(hashlib.md5(token.encode()).digest()[:4], "big") % self.dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _tokenize(text):
            vec[self._bucket(token)] += 1.0
        return vec

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


__all__ = ["BagOfWordsEmbedder"]
