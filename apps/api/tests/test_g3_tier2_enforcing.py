"""G3 Tier-2 becomes enforcing at M7: a generation change that regresses BLOCKS (ADR-031/047).

M3 stood the Tier-2 harness up as a scaffold; M7 binds it to the *real* serving pipeline. The
mechanism is enforcing here: a candidate that does not beat the baseline raises ``GateBlocked`` with
no override. What is deferred (per ADR-055/057) is the *baseline itself*: these goldens are a small
synthetic stand-in, and the binding wave-2 baseline (150 queries + 60 golden answers, ~15 no-answer)
arrives with the domain panel (open #10). The gate wiring does not change when they land — only the
numbers do.
"""

from __future__ import annotations

import pytest
from policy_api.generation.pipeline import answer_query
from policy_api.generation.testing import EchoFirstPassageGenerator, FabricatingGenerator
from policy_api.retrieval.testing import Corpus, entitlement_for
from policy_eval.gate import GateBlocked, enforce, eval_gate
from policy_eval.tier2 import GenerationRun, GoldenAnswer, run_tier2
from policy_schema.models import Answer

pytestmark = pytest.mark.g3

_QUERIES = {"q1": "fiscal deficit percent of GDP", "q2": "solar generation capacity"}


def _anchor(corpus: Corpus, passage_id: str) -> str:
    passage = corpus.metadata.get_passage(passage_id)
    assert passage is not None
    return passage.anchor.anchor_id


def _goldens(corpus: Corpus) -> list[GoldenAnswer]:
    # Synthetic Tier-2 labels (ADR-040 anchor-only); real wave-2 goldens deferred (ADR-057).
    return [
        GoldenAnswer("q1", frozenset({_anchor(corpus, "s1c1")}), should_abstain=False),
        GoldenAnswer("q2", frozenset({_anchor(corpus, "s2c1")}), should_abstain=False),
    ]


def _run(corpus: Corpus, generator: object) -> GenerationRun:
    ent = entitlement_for()
    run: dict[str, Answer] = {}
    for qid, text in _QUERIES.items():
        result = answer_query(
            text,
            entitlement=ent,
            embedder=corpus.embedder,
            vectors=corpus.vectors,
            lexical=corpus.lexical,
            metadata=corpus.metadata,
            control_fields_by_id=corpus.control_fields_by_id,
            generator=generator,  # type: ignore[arg-type]
            top_k=3,
        )
        run[qid] = result.answer
    return run


def test_the_full_pipeline_meets_the_synthetic_baseline(corpus: Corpus) -> None:
    report = run_tier2(_goldens(corpus), _run(corpus, EchoFirstPassageGenerator()))
    # Each answerable query returns a cited, verified answer, so every Tier-2 metric is perfect.
    assert report.citation_validity == pytest.approx(1.0)
    assert report.abstention_correctness == pytest.approx(1.0)
    assert report.faithfulness == pytest.approx(1.0)


def test_a_regressing_generation_blocks_with_no_override(corpus: Corpus) -> None:
    goldens = _goldens(corpus)
    baseline = run_tier2(goldens, _run(corpus, EchoFirstPassageGenerator()))

    # A generator that fabricates citations: L1 rejects every claim, so the pipeline abstains on
    # queries that HAVE an answer — abstention-correctness collapses. Such a change must not ship.
    candidate = run_tier2(goldens, _run(corpus, FabricatingGenerator()))
    assert candidate.abstention_correctness < baseline.abstention_correctness

    gate = eval_gate("g3-tier2", candidate.abstention_correctness, baseline.abstention_correctness)
    assert gate.blocks
    with pytest.raises(GateBlocked):
        enforce([gate])
