"""Version-stamped component interfaces (ADR-011/019).

Every expensive/pluggable component sits behind one of these Protocols so the concrete
choice (which embedding model, which vector store, which LLM) never leaks into callers
and can be swapped via blue/green cutover. Each carries ``name``/``version`` so stored
artifacts and generated outputs are stamped with the exact producer.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from policy_schema.models import Claim, Passage

# (passage_id, vector, metadata) tuples handed to a VectorStore upsert.
VectorItem = tuple[str, list[float], dict[str, object]]
# (passage_id, similarity_score) tuples returned by a VectorStore search.
VectorHit = tuple[str, float]


@runtime_checkable
class EmbeddingModel(Protocol):
    """Turns text into vectors; stamps every vector with its identity (ADR-011)."""

    name: str
    version: str
    dim: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


@runtime_checkable
class VectorStore(Protocol):
    """Approximate-nearest-neighbour store over passage embeddings (ADR-008)."""

    def upsert(self, items: Sequence[VectorItem]) -> None: ...

    def search(self, vector: Sequence[float], k: int) -> list[VectorHit]: ...


@runtime_checkable
class MetadataStore(Protocol):
    """System-of-record for the canonical model and anchors (ADR-006/007)."""

    def save_passages(self, passages: Sequence[Passage]) -> None: ...

    def get_passage(self, passage_id: str) -> Passage | None: ...

    def get_children(self, parent_id: str) -> list[Passage]: ...


@runtime_checkable
class Generator(Protocol):
    """Grounded generator: structured claims bound to anchors (ADR-015)."""

    name: str
    version: str

    def generate(
        self, query: str, context: str, allowed_anchor_ids: Sequence[str]
    ) -> list[Claim]: ...
