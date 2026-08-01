"""Embed the augmented text and persist vectors as durable artifacts (ADR-011/037/051).

The **augmented** text (ADR-051) is what is embedded and lexically indexed — not the citable
original — and every produced vector is written as a :class:`PersistedVector` keyed
``(passage_id, embedding_model, model_version, dim, index_version)``. Persisting the vectors
makes an index rebuild (DR, a pgvector→Qdrant migration, a blue/green cutover) a **bulk load**
rather than a re-inference pass (ADR-037).

``DeterministicEmbedder`` is the local default for CI; a real hosted/self-hosted embedder is a
version-stamped swap behind ``EmbeddingModel`` (exercised in the skip-guarded live test).
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Sequence

from policy_schema.interfaces import EmbeddingModel
from policy_schema.models import PersistedVector

from policy_ingest.augment import AugmentedChunk


class DeterministicEmbedder:
    """A hash-seeded local embedder (no provider) — stable vectors for CI (ADR-054)."""

    name = "deterministic-hash"
    version = "1"

    def __init__(self, dim: int = 32) -> None:
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        out: list[float] = []
        counter = 0
        while len(out) < self.dim:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            for i in range(0, len(digest), 4):
                if len(out) >= self.dim:
                    break
                (word,) = struct.unpack(">I", digest[i : i + 4])
                out.append((word / 0xFFFFFFFF) * 2.0 - 1.0)
            counter += 1
        return out

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def embed_and_persist(
    augmented: Sequence[AugmentedChunk],
    embedder: EmbeddingModel,
    *,
    index_version: int = 1,
) -> list[PersistedVector]:
    """Embed augmented text (ADR-051) and return durable vector artifacts (ADR-037)."""
    vectors = embedder.embed([a.augmented_text for a in augmented])
    return [
        PersistedVector(
            passage_id=chunk.passage_id,
            embedding_model=embedder.name,
            model_version=embedder.version,
            dim=embedder.dim,
            index_version=index_version,
            vector=tuple(vector),
        )
        for chunk, vector in zip(augmented, vectors, strict=True)
    ]
