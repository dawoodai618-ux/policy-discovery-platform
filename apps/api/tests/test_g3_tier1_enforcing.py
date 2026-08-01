"""G3 Tier-1 becomes enforcing at M5: a retrieval change that regresses recall BLOCKS (ADR-031).

M3 stood the gate harness up; M5 binds it to the *real* retrieval pipeline. The mechanism is
enforcing here — a candidate that does not beat the baseline raises ``GateBlocked`` with no
override. What is deferred (per ADR-055) is the *baseline itself*: these judgements are a small
synthetic stand-in, and the binding wave-1 baseline arrives with the domain panel's 50 labelled
queries (open #10). The gate wiring does not change when they land — only the numbers do.
"""

from __future__ import annotations

import pytest
from policy_api.retrieval.pipeline import ranked_anchor_ids, retrieve
from policy_api.retrieval.rerank import LexicalOverlapReranker
from policy_api.retrieval.testing import Corpus, entitlement_for
from policy_eval.gate import GateBlocked, enforce, eval_gate
from policy_eval.tier1 import Judgement, run_tier1

_QUERIES = {"q1": "fiscal deficit percent of GDP", "q2": "solar generation capacity"}


def _anchor(corpus: Corpus, passage_id: str) -> str:
    passage = corpus.metadata.get_passage(passage_id)
    assert passage is not None
    return passage.anchor.anchor_id


def _judgements(corpus: Corpus) -> list[Judgement]:
    # Synthetic Tier-1 labels (ADR-040 anchor-only); real wave-1 labels deferred (ADR-055).
    return [
        Judgement("q1", _anchor(corpus, "s1c1"), parse_version=1, grade=3),
        Judgement("q2", _anchor(corpus, "s2c1"), parse_version=1, grade=3),
    ]


def _run_for(corpus: Corpus, reranker: object) -> dict[str, list[str]]:
    ent = entitlement_for()
    run: dict[str, list[str]] = {}
    for qid, text in _QUERIES.items():
        ctx = retrieve(
            text,
            embedder=corpus.embedder,
            vectors=corpus.vectors,
            lexical=corpus.lexical,
            metadata=corpus.metadata,
            profile=ent.profile("ai_generate"),
            control_fields_by_id=corpus.control_fields_by_id,
            reranker=reranker,  # type: ignore[arg-type]
            top_k=3,
        )
        run[qid] = ranked_anchor_ids(ctx)
    return run


def test_the_full_pipeline_meets_the_synthetic_baseline(corpus: Corpus) -> None:
    report = run_tier1(_judgements(corpus), _run_for(corpus, LexicalOverlapReranker()), k=3)
    # The right child leads each query, so nDCG/recall are perfect on this synthetic slice.
    assert report.ndcg == pytest.approx(1.0)
    assert report.recall == pytest.approx(1.0)


def test_a_regressing_candidate_blocks_with_no_override(corpus: Corpus) -> None:
    judgements = _judgements(corpus)
    baseline = run_tier1(judgements, _run_for(corpus, LexicalOverlapReranker()), k=3)

    # A broken candidate that never surfaces the relevant anchor — a bad embedding/reranker/
    # prompt/model change. Its nDCG is 0 and it must not ship.
    broken_run = {
        "q1": [_anchor(corpus, "s1c2")],  # wrong (sibling) passage
        "q2": [_anchor(corpus, "s2c2")],
    }
    candidate = run_tier1(judgements, broken_run, k=3)
    assert candidate.ndcg < baseline.ndcg

    gate = eval_gate("g3-tier1", candidate.ndcg, baseline.ndcg)
    assert gate.blocks
    with pytest.raises(GateBlocked):
        enforce([gate])
