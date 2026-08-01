"""Tier-2 generation eval runner (ADR-019/040/047).

A ``GoldenAnswer`` carries the anchors a correct answer must rest on and whether the query
is a deliberate no-answer case — again **anchors, never text** (ADR-040). A generation
*run* is a ``{query_id: Answer}`` map (the ADR-015 verified result). The runner scores:

* **citation validity** — every anchor an emitted claim cites is one the golden accepts;
* **abstention correctness** — the answer abstained iff the golden says it should;
* **faithfulness** — each claim is supported by its cited passages, delegated to a
  :class:`Judge`. The scaffold ships a deterministic :class:`AnchorOverlapJudge`; the real
  NLI/LLM judge (calibrated against the human-audited subset) lands with M7's L2.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from policy_schema.models import Answer, Claim

GenerationRun = Mapping[str, Answer]  # query_id -> the verified Answer


@dataclass(frozen=True, slots=True)
class GoldenAnswer:
    """A Tier-2 ground-truth: acceptable citation anchors + abstention expectation."""

    query_id: str
    expected_anchor_ids: frozenset[str]
    should_abstain: bool


@runtime_checkable
class Judge(Protocol):
    """Faithfulness judge: is ``claim`` supported by the passages it cites (ADR-015 L2)?"""

    def is_faithful(self, claim: Claim, golden: GoldenAnswer) -> bool: ...


class AnchorOverlapJudge:
    """Deterministic scaffold judge: a claim is faithful iff it cites >=1 golden anchor.

    This is a placeholder that lets the harness run end-to-end in CI with no model call;
    it is **not** entailment. M7 replaces it with the ADR-015 L2 judge.
    """

    def is_faithful(self, claim: Claim, golden: GoldenAnswer) -> bool:
        return any(a in golden.expected_anchor_ids for a in claim.citation_anchor_ids)


@dataclass(frozen=True, slots=True)
class Tier2Report:
    """Mean generation-quality metrics across the golden queries."""

    citation_validity: float
    abstention_correctness: float
    faithfulness: float
    n_queries: int

    def as_metrics(self) -> dict[str, float]:
        return {
            "citation_validity": self.citation_validity,
            "abstention_correctness": self.abstention_correctness,
            "faithfulness": self.faithfulness,
        }


def _citation_validity(answer: Answer, golden: GoldenAnswer) -> float:
    if answer.abstained or not answer.claims:
        # An abstention makes no citation claims; it is scored by abstention-correctness.
        return 1.0
    valid = sum(
        1
        for claim in answer.claims
        if claim.citation_anchor_ids
        and all(a in golden.expected_anchor_ids for a in claim.citation_anchor_ids)
    )
    return valid / len(answer.claims)


def _faithfulness(answer: Answer, golden: GoldenAnswer, judge: Judge) -> float:
    if answer.abstained or not answer.claims:
        return 1.0
    faithful = sum(1 for claim in answer.claims if judge.is_faithful(claim, golden))
    return faithful / len(answer.claims)


def run_tier2(
    goldens: Sequence[GoldenAnswer],
    run: GenerationRun,
    *,
    judge: Judge | None = None,
) -> Tier2Report:
    """Score a generation run against golden answers; mean over golden queries."""
    if not goldens:
        return Tier2Report(
            citation_validity=0.0, abstention_correctness=0.0, faithfulness=0.0, n_queries=0
        )
    judge = judge or AnchorOverlapJudge()

    validities: list[float] = []
    abstentions: list[float] = []
    faithfulnesses: list[float] = []
    for golden in goldens:
        answer = run.get(golden.query_id, Answer.abstain())
        validities.append(_citation_validity(answer, golden))
        abstentions.append(1.0 if answer.abstained == golden.should_abstain else 0.0)
        faithfulnesses.append(_faithfulness(answer, golden, judge))

    n = len(goldens)
    return Tier2Report(
        citation_validity=sum(validities) / n,
        abstention_correctness=sum(abstentions) / n,
        faithfulness=sum(faithfulnesses) / n,
        n_queries=n,
    )


__all__ = [
    "AnchorOverlapJudge",
    "GenerationRun",
    "GoldenAnswer",
    "Judge",
    "Tier2Report",
    "run_tier2",
]
