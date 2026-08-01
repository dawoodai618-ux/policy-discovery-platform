"""HITL review queue (ADR-009/041): ambiguous dedup clusters and failed-all-tiers parses.

A wrong auto-merge destroys provenance and a bad parse produces wrong citations, so both are
routed to a human rather than silently entering the corpus. This is the local in-memory
default; a real deployment backs it with a durable queue + an admin surface (ADR-025).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ReviewReason = Literal["ambiguous_dedup", "parse_failed_all_tiers"]


@dataclass(frozen=True, slots=True)
class ReviewItem:
    reason: ReviewReason
    ref: str
    detail: str = ""


@dataclass
class ReviewQueue:
    items: list[ReviewItem] = field(default_factory=list)

    def add(self, reason: ReviewReason, ref: str, detail: str = "") -> None:
        self.items.append(ReviewItem(reason=reason, ref=ref, detail=detail))

    def __len__(self) -> int:
        return len(self.items)
