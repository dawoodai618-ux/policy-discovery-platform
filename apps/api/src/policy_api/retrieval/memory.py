"""In-memory Metadata + Vector stores — deterministic local defaults for CI (ADR-055).

These implement the ``policy_schema`` ``MetadataStore`` / ``VectorStore`` Protocols with plain
dicts, so the four-stage pipeline and the filtered-recall slice run in CI with no database. The
real system-of-record is Postgres + pgvector (``policy_api.retrieval.pgvector`` for the
iterative-scan path); these mirror its observable behaviour at trivial scale.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.interfaces import VectorHit, VectorItem
from policy_schema.models import Passage


class InMemoryMetadataStore:
    """Passages by id, plus a parent→children index for ADR-035 parent expansion."""

    def __init__(self) -> None:
        self._by_id: dict[str, Passage] = {}
        self._children: dict[str, list[str]] = {}

    def save_passages(self, passages: Sequence[Passage]) -> None:
        for p in passages:
            self._by_id[p.id] = p
            if p.parent_id is not None:
                self._children.setdefault(p.parent_id, [])
                if p.id not in self._children[p.parent_id]:
                    self._children[p.parent_id].append(p.id)

    def get_passage(self, passage_id: str) -> Passage | None:
        return self._by_id.get(passage_id)

    def get_children(self, parent_id: str) -> list[Passage]:
        ids = self._children.get(parent_id, [])
        kids = [self._by_id[i] for i in ids if i in self._by_id]
        return sorted(kids, key=lambda p: p.anchor.char_start)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


class InMemoryVectorStore:
    """Brute-force cosine ANN with an optional predicate filter applied *before* top-k.

    ``allowed_passage_ids`` is the ADR-012 mandatory-predicate set. Applying it before the
    top-k sort is the in-process analogue of ADR-050's index selection: the store never ranks,
    then discards — it ranks only over the permitted set, so filtered recall cannot silently
    degrade the way a post-filter over a fixed candidate pool does.
    """

    def __init__(self) -> None:
        self._vectors: dict[str, list[float]] = {}

    def upsert(self, items: Sequence[VectorItem]) -> None:
        for passage_id, vector, _meta in items:
            self._vectors[passage_id] = list(vector)

    def search(
        self,
        vector: Sequence[float],
        k: int,
        allowed_passage_ids: frozenset[str] | None = None,
    ) -> list[VectorHit]:
        scored: list[VectorHit] = []
        for passage_id, stored in self._vectors.items():
            if allowed_passage_ids is not None and passage_id not in allowed_passage_ids:
                continue
            scored.append((passage_id, _cosine(vector, stored)))
        scored.sort(key=lambda h: (-h[1], h[0]))
        return scored[:k]


__all__ = ["InMemoryMetadataStore", "InMemoryVectorStore"]
