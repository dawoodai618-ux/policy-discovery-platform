"""Retrieval + the supplied-context closure (ADR-013 thin cut, ADR-035).

M1 retrieval is vector-only top-k over child (paragraph) chunks: the ADR-013 BM25 arm,
RRF fusion and cross-encoder rerank are pass-through this milestone (M5). What is real and
load-bearing is the ADR-035 closure — the exact set of anchors the generator is allowed to
cite, so L1 can be deterministic and absolute.
"""

from __future__ import annotations

from dataclasses import dataclass

from policy_schema.interfaces import EmbeddingModel, MetadataStore, VectorStore
from policy_schema.models import Passage


@dataclass(frozen=True, slots=True)
class SuppliedContext:
    """The ADR-035 closure handed to generation + verification."""

    children: list[Passage]
    closure: list[Passage]
    allowed_anchor_ids: list[str]
    context_text: str

    @property
    def is_empty(self) -> bool:
        return not self.closure


def _closure_passages(children: list[Passage], store: MetadataStore) -> list[Passage]:
    """children + parents + every descendant of those parents (ADR-035)."""
    by_id: dict[str, Passage] = {c.id: c for c in children}
    for child in children:
        if child.parent_id is None:
            continue
        parent = store.get_passage(child.parent_id)
        if parent is None:
            continue
        by_id.setdefault(parent.id, parent)
        for descendant in store.get_children(parent.id):
            by_id.setdefault(descendant.id, descendant)
    return list(by_id.values())


def _render_context(closure: list[Passage]) -> str:
    """Label each citable (paragraph) passage with its anchor id for the generator."""
    lines: list[str] = []
    for p in closure:
        if p.kind != "paragraph":
            continue
        lines.append(f"[{p.anchor.anchor_id}] {p.text}")
    return "\n\n".join(lines)


def retrieve(
    query: str,
    store: MetadataStore,
    vectors: VectorStore,
    embedder: EmbeddingModel,
    k: int = 5,
) -> SuppliedContext:
    query_vec = embedder.embed_query(query)
    hits = vectors.search(query_vec, k)
    children: list[Passage] = []
    for passage_id, _score in hits:
        passage = store.get_passage(passage_id)
        if passage is not None:
            children.append(passage)

    closure = _closure_passages(children, store)
    allowed = sorted({p.anchor.anchor_id for p in closure})
    return SuppliedContext(
        children=children,
        closure=closure,
        allowed_anchor_ids=allowed,
        context_text=_render_context(closure),
    )
