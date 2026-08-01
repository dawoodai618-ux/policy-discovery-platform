"""Filtered recall@k under each predicate profile, incl. a harsh ~1–2% case (ADR-050 slice).

Drives the *real* four-stage pipeline: for each predicate profile, run retrieval, form the
Tier-1 run from the reranked anchors, and score recall against anchor-only judgements. The
ADR-050 claim is that structural index selection keeps filtered recall high even when the
predicate admits ~1–2% of the corpus — the exact condition a paying external tenant, entitled
to a slice of a large shared corpus, lives in every day.
"""

from __future__ import annotations

from policy_api.retrieval.pipeline import permitted_ids, ranked_anchor_ids, retrieve
from policy_api.retrieval.rerank import LexicalOverlapReranker
from policy_api.retrieval.testing import Corpus, entitlement_for, index_corpus, make_passage
from policy_eval.filtered_recall import measure_filtered_recall
from policy_eval.tier1 import Judgement, RetrievalRun

QUERY_ID = "q-deficit"
QUERY = "fiscal deficit percent of GDP"


def _harsh_corpus() -> Corpus:
    """One answer passage that is AI-derivable, buried in 99 non-derivable filler passages.

    So the ``ai_generate`` profile (requires ``may_generate_ai_derivative``) admits ~1% of the
    corpus, while ``search`` admits all of it — the two ends of the selectivity range ADR-050
    demands be measured.
    """
    parent = make_passage(
        "sec", "Macroeconomic indicators", kind="section", parent_id=None, char_start=0
    )
    answer = make_passage(
        "answer",
        "The fiscal deficit rose to 5.2 percent of GDP in 2023.",
        kind="paragraph",
        parent_id="sec",
        char_start=40,
        may_ai=True,
    )
    fillers = [
        make_passage(
            f"f{i}",
            f"Appendix filler note number {i} about unrelated administrative scheduling.",
            kind="paragraph",
            parent_id="sec",
            char_start=200 + i,
            may_ai=False,  # excluded by the ai_generate predicate
        )
        for i in range(99)
    ]
    return index_corpus([parent, answer, *fillers])


def test_filtered_recall_holds_at_harsh_selectivity() -> None:
    corpus = _harsh_corpus()
    children = corpus.children()
    control_fields_by_id = corpus.control_fields_by_id

    ent = entitlement_for()
    answer_anchor = next(p for p in corpus.passages if p.id == "answer").anchor.anchor_id
    judgements = [Judgement(QUERY_ID, answer_anchor, parse_version=1, grade=3)]

    runs_by_profile: dict[str, RetrievalRun] = {}
    selectivity_by_profile: dict[str, float] = {}
    for path in ("search", "ai_generate"):
        profile = ent.profile(path)
        ctx = retrieve(
            QUERY,
            embedder=corpus.embedder,
            vectors=corpus.vectors,
            lexical=corpus.lexical,
            metadata=corpus.metadata,
            profile=profile,
            control_fields_by_id=control_fields_by_id,
            reranker=LexicalOverlapReranker(),
            n_candidates=50,
            top_k=10,
        )
        runs_by_profile[path] = {QUERY_ID: ranked_anchor_ids(ctx)}
        allowed = permitted_ids(profile, control_fields_by_id)
        selectivity_by_profile[path] = len(allowed) / len(children)

    report = measure_filtered_recall(judgements, runs_by_profile, selectivity_by_profile, k=10)

    # The ai_generate profile is the harsh one (~1% selectivity) and must be flagged as such.
    harsh = report.harsh_cases()
    assert [h.profile for h in harsh] == ["ai_generate"]
    assert selectivity_by_profile["ai_generate"] <= 0.02

    # Recall holds under BOTH profiles — the structural point of ADR-050.
    assert report.recall("ai_generate") == 1.0
    assert report.recall("search") == 1.0
    assert report.holds_at_or_above(1.0)
