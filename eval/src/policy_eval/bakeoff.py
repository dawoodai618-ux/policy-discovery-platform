"""Embedding + reranker bake-off — ADR-014/019 made mechanical.

Model choice is "a criterion, not a vendor bet": the embedding and reranker winners are decided
by the ADR-019 eval on a labelled policy query set, not asserted, and every choice sits behind a
version-stamped interface so the pick is a blue/green swap. This harness runs each candidate
config's retrieval run through the Tier-1 runner and applies the ADR-031 ``eval_gate`` — a
candidate ships only if it beats the incumbent baseline. **Contextual augmentation (ADR-051)
enters here as one more candidate arm**, read out like any other rather than taken on its
published number.

The harness is real and runs today on synthetic labels; the *decision* it produces is only as
good as its judgements, so the binding wave-1 bake-off waits on the domain panel's 50 labelled
queries (open #10 / ADR-055).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from policy_eval.gate import GateResult, eval_gate
from policy_eval.tier1 import Judgement, RetrievalRun, run_tier1

Metric = str  # one of Tier1Report.as_metrics(): "ndcg" | "mrr" | "recall"


@dataclass(frozen=True, slots=True)
class Candidate:
    """One bake-off arm — a named retrieval config and the run it produced (ADR-019)."""

    name: str
    run: RetrievalRun


@dataclass(frozen=True, slots=True)
class CandidateOutcome:
    name: str
    metric_value: float
    gate: GateResult

    @property
    def beats_baseline(self) -> bool:
        return self.gate.status == "pass"


@dataclass(frozen=True, slots=True)
class BakeoffResult:
    metric: Metric
    k: int
    baseline_value: float
    outcomes: tuple[CandidateOutcome, ...]
    winner: str | None

    def outcome(self, name: str) -> CandidateOutcome:
        for o in self.outcomes:
            if o.name == name:
                return o
        raise KeyError(name)


def run_bakeoff(
    judgements: Sequence[Judgement],
    candidates: Sequence[Candidate],
    baseline: RetrievalRun,
    *,
    metric: Metric = "ndcg",
    k: int = 10,
    min_delta: float = 0.0,
) -> BakeoffResult:
    """Score every candidate against ``baseline`` on ``metric``; the best that beats it wins."""
    baseline_value = run_tier1(judgements, baseline, k=k).as_metrics()[metric]

    outcomes: list[CandidateOutcome] = []
    for cand in candidates:
        value = run_tier1(judgements, cand.run, k=k).as_metrics()[metric]
        gate = eval_gate(f"bakeoff:{cand.name}", value, baseline_value, min_delta=min_delta)
        outcomes.append(CandidateOutcome(name=cand.name, metric_value=value, gate=gate))

    winners = [o for o in outcomes if o.beats_baseline]
    winner = max(winners, key=lambda o: o.metric_value).name if winners else None
    return BakeoffResult(
        metric=metric,
        k=k,
        baseline_value=baseline_value,
        outcomes=tuple(outcomes),
        winner=winner,
    )


__all__ = [
    "BakeoffResult",
    "Candidate",
    "CandidateOutcome",
    "Metric",
    "run_bakeoff",
]
