"""Tier-2 runner smoke test — citation validity, abstention correctness, faithfulness.

Marked ``g3``: the generation half of the eval gate, on the placeholder goldens.
"""

from __future__ import annotations

import pytest
from policy_eval.goldens import load_tier2_goldens
from policy_eval.tier2 import GoldenAnswer, run_tier2
from policy_schema.models import Answer, Claim

pytestmark = pytest.mark.g3


def _answer(*anchor_lists: list[str]) -> Answer:
    return Answer(
        abstained=False,
        claims=[Claim(text="c", citation_anchor_ids=list(a)) for a in anchor_lists],
    )


def test_all_correct_scores_one() -> None:
    goldens = [
        GoldenAnswer("q1", frozenset({"anc-a", "anc-b"}), should_abstain=False),
        GoldenAnswer("q-none", frozenset(), should_abstain=True),
    ]
    run = {"q1": _answer(["anc-a"], ["anc-b"]), "q-none": Answer.abstain()}
    report = run_tier2(goldens, run)
    assert report.citation_validity == 1.0
    assert report.abstention_correctness == 1.0
    assert report.faithfulness == 1.0


def test_answering_a_no_answer_query_hurts_abstention_score() -> None:
    goldens = [GoldenAnswer("q-none", frozenset(), should_abstain=True)]
    # The system fabricated an answer where it should have abstained.
    run = {"q-none": _answer(["anc-x"])}
    report = run_tier2(goldens, run)
    assert report.abstention_correctness == 0.0


def test_citation_outside_golden_lowers_validity() -> None:
    goldens = [GoldenAnswer("q1", frozenset({"anc-a"}), should_abstain=False)]
    run = {"q1": _answer(["anc-a"], ["anc-off-corpus"])}
    report = run_tier2(goldens, run)
    assert report.citation_validity == 0.5


def test_runs_on_placeholder_goldens() -> None:
    goldens = load_tier2_goldens()
    assert any(g.should_abstain for g in goldens), "expect a deliberate no-answer case"
    # A run that satisfies every golden (answers the answerable, abstains on the rest).
    run: dict[str, Answer] = {}
    for g in goldens:
        run[g.query_id] = (
            Answer.abstain() if g.should_abstain else _answer(sorted(g.expected_anchor_ids))
        )
    report = run_tier2(goldens, run)
    assert report.n_queries == len(goldens)
    assert report.abstention_correctness == 1.0
    assert report.citation_validity == 1.0
