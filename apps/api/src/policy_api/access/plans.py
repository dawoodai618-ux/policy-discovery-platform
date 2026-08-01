"""Subscription plans — the plan/quota *machinery*, prices unset (ADR-023, #7/#13).

A ``Plan`` is the second input to the ``(identity × plan) ∩ rights`` intersection. It
grants *features* (capabilities the UI/API gate on), *quotas* (budgets the meter and
gateway enforce), and a *maximum visibility* the subscription pays for — a metadata-only
plan cannot read full text even of a document whose own visibility is ``full_text``.

Prices are deliberately absent: the intersection machinery is price-agnostic (the price
sheet is blocked on the user), so plans here carry structure only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from policy_schema.models import Visibility

# Feature-grant slugs the UI and API authorise against (ADR-022 output #2).
Feature = str
FEATURE_AI_ANSWERS: Feature = "ai_answers"
FEATURE_EXTRACT: Feature = "extract"
FEATURE_PRIVATE_UPLOAD: Feature = "private_upload"


@dataclass(frozen=True, slots=True)
class Plan:
    """A subscription tier: what it unlocks and how much of it (ADR-022/023)."""

    plan_id: str
    # Highest visibility tier the subscription pays for; intersected with each Document's
    # own visibility. metadata_only < abstract_only < full_text (schema.visibility_rank).
    max_visibility: Visibility = "full_text"
    features: frozenset[Feature] = field(default_factory=frozenset)
    # Named budgets (seats, ai_calls_per_day, tokens_per_day, ...). Values are structural;
    # concrete numbers are a price-sheet concern (#7/#13). Absent = unmetered here.
    quotas: dict[str, int] = field(default_factory=dict)

    def grants(self, feature: Feature) -> bool:
        return feature in self.features
