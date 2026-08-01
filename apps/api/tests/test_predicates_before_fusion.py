"""Predicates apply BEFORE fusion — content the user can't see is never ranked (ADR-013/050).

This is ADR-050's strengthening of ADR-013 from an assertion into a tested property. A passage
private to another tenant is indexed in *both* arms and lexically matches the query — yet it must
never appear in a hit list, the fused list, the reranked set, the closure, or a citation. The
load-bearing assertion (mirroring M2's RLS-with-app-predicate-removed) is that the store *would*
return it with the predicate lifted: the filter is what excludes it, not a low rank.
"""

from __future__ import annotations

from policy_api.retrieval.pipeline import permitted_ids, retrieve
from policy_api.retrieval.rerank import LexicalOverlapReranker
from policy_api.retrieval.testing import Corpus, build_corpus, entitlement_for, make_passage

# A paragraph private to a *different* tenant, that lexically matches "fiscal deficit".
FORBIDDEN = "evil"
QUERY = "fiscal deficit figure"


def _corpus_with_foreign_passage() -> Corpus:
    foreign = make_passage(
        FORBIDDEN,
        "The fiscal deficit secret figure was withheld from the public.",
        kind="paragraph",
        parent_id="s1",
        char_start=500,
        tenant_scope="tenant-OTHER",
    )
    return build_corpus(extra=[foreign])


def test_foreign_passage_is_indexed_and_would_match_without_the_predicate() -> None:
    corpus = _corpus_with_foreign_passage()
    qv = corpus.embedder.embed_query(QUERY)
    # Predicate lifted (allowed=None): both arms happily return the foreign passage.
    vec_ids = {pid for pid, _ in corpus.vectors.search(qv, 10, None)}
    lex_ids = {pid for pid, _ in corpus.lexical.search(QUERY, 10, None)}
    assert FORBIDDEN in vec_ids
    assert FORBIDDEN in lex_ids


def test_predicate_excludes_foreign_passage_from_both_arms() -> None:
    corpus = _corpus_with_foreign_passage()
    ent = entitlement_for(tenant_id="tenant-a")
    allowed = permitted_ids(ent.profile("ai_generate"), corpus.control_fields_by_id)
    assert FORBIDDEN not in allowed

    qv = corpus.embedder.embed_query(QUERY)
    vec_ids = {pid for pid, _ in corpus.vectors.search(qv, 10, allowed)}
    lex_ids = {pid for pid, _ in corpus.lexical.search(QUERY, 10, allowed)}
    assert FORBIDDEN not in vec_ids
    assert FORBIDDEN not in lex_ids


def test_foreign_passage_never_reaches_closure_or_citation() -> None:
    corpus = _corpus_with_foreign_passage()
    ent = entitlement_for(tenant_id="tenant-a")
    ctx = retrieve(
        QUERY,
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        profile=ent.profile("ai_generate"),
        control_fields_by_id=corpus.control_fields_by_id,
        reranker=LexicalOverlapReranker(),
        top_k=5,
    )
    closure_ids = {p.id for p in ctx.closure}
    assert FORBIDDEN not in closure_ids
    # No citable anchor derives from the foreign passage.
    assert all(not a.startswith("man-test:v1:p1:500") for a in ctx.allowed_anchor_ids)
