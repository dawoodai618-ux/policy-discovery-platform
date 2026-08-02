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
# (passage_id, lexical_score) tuples returned by a LexicalStore search — same shape as a
# VectorHit, because RRF fuses on *rank*, not on the (incomparable) score scales (ADR-013).
LexicalHit = tuple[str, float]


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
class FilteredVectorStore(Protocol):
    """A VectorStore whose ANN search carries the ADR-012 mandatory predicate (ADR-050).

    Identical to :class:`VectorStore` except ``search`` accepts ``allowed_passage_ids`` — the
    permitted set the caller's ``PredicateProfile`` resolved — so the store filters *before*
    top-k (index selection), never after (post-filter). The in-process default is
    ``policy_api.retrieval.memory.InMemoryVectorStore``; the pgvector iterative-scan store is the
    production impl. Filtered recall under this predicate is a measured gate (ADR-050).
    """

    def upsert(self, items: Sequence[VectorItem]) -> None: ...

    def search(
        self, vector: Sequence[float], k: int, allowed_passage_ids: frozenset[str] | None = None
    ) -> list[VectorHit]: ...


@runtime_checkable
class LexicalStore(Protocol):
    """BM25/keyword index over passage text (ADR-013 lexical arm).

    Its ``search`` carries the ADR-012 mandatory predicates as ``allowed_passage_ids`` — the
    set the caller's :class:`PredicateProfile` already permits — so the store filters *before*
    it returns candidates and forbidden content never reaches fusion. The in-process default
    lives in ``policy_api.retrieval.lexical``; Postgres FTS / ParadeDB → OpenSearch is the
    engine seam.
    """

    def index(self, items: Sequence[tuple[str, str]]) -> None: ...

    def search(
        self, query: str, k: int, allowed_passage_ids: frozenset[str] | None = None
    ) -> list[LexicalHit]: ...


@runtime_checkable
class Reranker(Protocol):
    """Cross-encoder that re-scores fused candidates for precision@k (ADR-013 stage 3).

    Pluggable and per-path (on for AI answers, skippable for facet browse) and version-stamped
    so a bake-off winner is a blue/green swap (ADR-014/019). Default is a hosted cross-encoder
    (Cohere Rerank 3.5 / Voyage rerank-2.5) with BGE-reranker as the residency arm; the CI
    default is deterministic (``policy_api.retrieval.rerank``).
    """

    name: str
    version: str

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[VectorHit]: ...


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


@runtime_checkable
class EntailmentJudge(Protocol):
    """L2 faithfulness judge: is a claim *entailed by* the passages it cites (ADR-015/043)?

    Returns a score in ``[0, 1]``. The L2 layer owns the threshold and the ADR-043 borderline
    band, so the judge only scores — it never decides. Version-stamped because a judge swap is a
    grounding change and must clear the eval gate. Default tier is Haiku (``claude-haiku-4-5``),
    with borderline claims escalated to an Opus adjudicator (ADR-043); the CI default is the
    deterministic lexical judge in ``policy_api.generation.verify``.
    """

    name: str
    version: str

    def entails(self, claim_text: str, passages: Sequence[str]) -> float: ...
