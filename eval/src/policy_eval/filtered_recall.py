"""Filtered recall@k — the ADR-050 Tier-1 slice that measures a previously-assumed property.

ADR-013 asserted "predicates apply before fusion — we never rank content the user cannot see";
ADR-050 turns that assertion into a **measured** number, because a vector index that filters a
fixed candidate set *after* the graph traversal returns a small, biased fraction of the intended
top-k, and recall degrades **silently** — no error, no alert. Selective predicates are the normal
case here (a tenant entitled to a slice of a large shared corpus; ``ai_generate`` narrowing to
``may_generate_ai_derivative = true``), so recall is measured **per predicate profile at realistic
selectivity, including a deliberately harsh ~1–2% case**.

A run here is already the *filtered* output of ``policy_api.retrieval`` under one profile; the
judgements are the ADR-040 anchor-only labels. The slice reads out recall per profile and flags
whether it holds above a floor — the gate the G3 Tier-1 check consumes (ADR-031).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from policy_eval.tier1 import Judgement, RetrievalRun, Tier1Report, run_tier1

# A profile with selectivity at or below this admits so little of the corpus that filtered ANN
# recall is most likely to collapse; ADR-050 mandates the slice carry such a case.
HARSH_SELECTIVITY = 0.02


@dataclass(frozen=True, slots=True)
class ProfileRecall:
    """Recall (and full Tier-1 metrics) for one predicate profile at its selectivity."""

    profile: str
    selectivity: float  # fraction of the corpus the profile's predicate admits
    report: Tier1Report

    @property
    def is_harsh(self) -> bool:
        return self.selectivity <= HARSH_SELECTIVITY


@dataclass(frozen=True, slots=True)
class FilteredRecallReport:
    """Per-profile filtered recall — the ADR-050 slice result the G3 gate reads."""

    k: int
    per_profile: tuple[ProfileRecall, ...]

    def recall(self, profile: str) -> float:
        for pr in self.per_profile:
            if pr.profile == profile:
                return pr.report.recall
        raise KeyError(profile)

    def min_recall(self) -> float:
        return min((pr.report.recall for pr in self.per_profile), default=0.0)

    def holds_at_or_above(self, floor: float) -> bool:
        """True iff *every* profile's recall@k clears the floor — the gate condition."""
        return all(pr.report.recall >= floor for pr in self.per_profile)

    def harsh_cases(self) -> tuple[ProfileRecall, ...]:
        return tuple(pr for pr in self.per_profile if pr.is_harsh)


def measure_filtered_recall(
    judgements: Sequence[Judgement],
    runs_by_profile: Mapping[str, RetrievalRun],
    selectivity_by_profile: Mapping[str, float],
    *,
    k: int = 10,
) -> FilteredRecallReport:
    """Score each profile's filtered run against the judgements; carry its selectivity (ADR-050)."""
    per_profile: list[ProfileRecall] = []
    for profile, run in runs_by_profile.items():
        report = run_tier1(judgements, run, k=k)
        per_profile.append(
            ProfileRecall(
                profile=profile,
                selectivity=selectivity_by_profile.get(profile, 1.0),
                report=report,
            )
        )
    per_profile.sort(key=lambda pr: pr.selectivity)
    return FilteredRecallReport(k=k, per_profile=tuple(per_profile))


__all__ = [
    "HARSH_SELECTIVITY",
    "FilteredRecallReport",
    "ProfileRecall",
    "measure_filtered_recall",
]
