"""Four-stage retrieval pipeline (ADR-013/035): hybrid → RRF → rerank → parent expansion."""

from __future__ import annotations

from policy_api.retrieval.pipeline import ranked_anchor_ids, retrieve
from policy_api.retrieval.rerank import IdentityReranker, LexicalOverlapReranker
from policy_api.retrieval.testing import Corpus, entitlement_for


def test_topical_query_retrieves_the_right_child_first(corpus: Corpus) -> None:
    ent = entitlement_for()
    ctx = retrieve(
        "fiscal deficit percent of GDP",
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        profile=ent.profile("ai_generate"),
        control_fields_by_id=corpus.control_fields_by_id,
        reranker=LexicalOverlapReranker(),
        top_k=2,
    )
    assert ranked_anchor_ids(ctx)[0].startswith("man-test")
    assert ctx.children[0].id == "s1c1"


def test_closure_includes_parent_and_siblings(corpus: Corpus) -> None:
    # ADR-035: generation runs on the closure — the selected child, its parent, and every
    # descendant of that parent — so L1 can validate the finest anchor in the supplied context.
    ent = entitlement_for()
    ctx = retrieve(
        "fiscal deficit",
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        profile=ent.profile("ai_generate"),
        control_fields_by_id=corpus.control_fields_by_id,
        reranker=LexicalOverlapReranker(),
        top_k=1,
    )
    closure_ids = {p.id for p in ctx.closure}
    assert {"s1c1", "s1", "s1c2"} <= closure_ids  # child + parent + sibling
    # The unrelated section 2 must NOT be pulled in by a section-1 hit.
    assert "s2" not in closure_ids


def test_rerank_is_per_path_identity_keeps_fusion_order(corpus: Corpus) -> None:
    # 'rerank off' (facet browse / latency path) must be a real pass-through of fusion order.
    ent = entitlement_for()
    common = dict(
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        profile=ent.profile("search"),
        control_fields_by_id=corpus.control_fields_by_id,
        top_k=4,
    )
    off = retrieve("solar generation", reranker=None, **common)  # type: ignore[arg-type]
    identity = retrieve("solar generation", reranker=IdentityReranker(), **common)  # type: ignore[arg-type]
    assert [c.id for c in off.children] == [c.id for c in identity.children]


def test_context_text_only_labels_citable_paragraphs(corpus: Corpus) -> None:
    ent = entitlement_for()
    ctx = retrieve(
        "solar generation capacity",
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        profile=ent.profile("ai_generate"),
        control_fields_by_id=corpus.control_fields_by_id,
        reranker=LexicalOverlapReranker(),
        top_k=1,
    )
    # Every anchor id rendered into the context must resolve to a real closure anchor (ADR-035).
    for line in ctx.context_text.splitlines():
        if line.startswith("["):
            anchor_id = line[1 : line.index("]")]
            assert anchor_id in ctx.allowed_anchor_ids
