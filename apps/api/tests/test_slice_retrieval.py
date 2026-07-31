"""Retrieval + citation-resolution over the REAL stack (Postgres+pgvector, local BGE).

Skips cleanly when Postgres isn't up. Asserts the two things the slice must prove on the
retrieval half: the relevant chunk comes back, and every anchor in the closure resolves to a
real stored passage (the precondition for a verifiable citation).
"""

from __future__ import annotations

from policy_api.slice.embedding import BgeEmbedding
from policy_api.slice.retrieve import retrieve
from policy_api.slice.stores import PostgresStore


def test_retrieval_returns_the_relevant_chunk(
    ingested: PostgresStore, embedder: BgeEmbedding
) -> None:
    context = retrieve(
        "What emissions reduction target is recommended?", ingested, ingested, embedder, k=3
    )
    assert context.children
    assert "45" in context.children[0].text  # the emissions-target page ranks first


def test_closure_anchors_all_resolve_to_stored_passages(
    ingested: PostgresStore, embedder: BgeEmbedding
) -> None:
    context = retrieve("renewable electricity supply target", ingested, ingested, embedder, k=2)
    assert context.allowed_anchor_ids
    closure_ids = {p.anchor.anchor_id for p in context.closure}
    assert set(context.allowed_anchor_ids) <= closure_ids
    for passage in context.closure:
        stored = ingested.get_passage(passage.id)
        assert stored is not None
        assert stored.anchor.anchor_id == passage.anchor.anchor_id
