"""In-memory store for the live demo — same contract as the Postgres store, no database.

Implements ``policy_schema.MetadataStore`` + ``policy_schema.VectorStore`` (plus the two
provenance helpers the slice pipeline calls: ``ensure_schema`` / ``save_document``), so the
real ingest → retrieve → closure → generate → verify pipeline runs against it unchanged.
Cosine similarity is computed in NumPy. This is the ADR-007/011 "indexes are droppable and
rebuildable" property in miniature — swap this for pgvector and nothing else changes.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from policy_schema.interfaces import VectorHit, VectorItem
from policy_schema.models import Passage


class InMemoryStore:
    """A dependency-free stand-in for ``policy_api.slice.stores.PostgresStore``."""

    def __init__(self) -> None:
        self._passages: dict[str, Passage] = {}
        self._children: dict[str, list[str]] = {}
        self._vectors: dict[str, np.ndarray] = {}
        self._documents: dict[str, tuple[str, str]] = {}

    # --- provenance helpers (beyond the protocol, mirrors PostgresStore) ---

    def ensure_schema(self) -> None:  # no schema to create in memory
        return None

    def save_document(self, doc_id: str, title: str, source_url: str) -> None:
        self._documents[doc_id] = (title, source_url)

    # --- MetadataStore ---

    def save_passages(self, passages: Sequence[Passage]) -> None:
        for p in passages:
            self._passages[p.id] = p
            if p.parent_id is not None:
                self._children.setdefault(p.parent_id, []).append(p.id)

    def get_passage(self, passage_id: str) -> Passage | None:
        return self._passages.get(passage_id)

    def get_children(self, parent_id: str) -> list[Passage]:
        ids = self._children.get(parent_id, [])
        kids = [self._passages[i] for i in ids if i in self._passages]
        return sorted(kids, key=lambda p: p.anchor.char_start)

    # --- VectorStore ---

    def upsert(self, items: Sequence[VectorItem]) -> None:
        for passage_id, vector, _meta in items:
            self._vectors[passage_id] = np.asarray(vector, dtype=np.float32)

    def search(self, vector: Sequence[float], k: int) -> list[VectorHit]:
        if not self._vectors:
            return []
        q = np.asarray(vector, dtype=np.float32)
        q_norm = float(np.linalg.norm(q)) or 1.0
        scored: list[VectorHit] = []
        for pid, vec in self._vectors.items():
            denom = (float(np.linalg.norm(vec)) or 1.0) * q_norm
            scored.append((pid, float(np.dot(q, vec) / denom)))
        scored.sort(key=lambda t: t[1], reverse=True)
        return scored[:k]
