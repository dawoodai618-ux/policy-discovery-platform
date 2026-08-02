"""Query-complexity routing (ADR-016): single-pass for MVP, agentic reserved for synthesis.

Research is consistent that agentic RAG trades latency and tokens for faithfulness on hard
questions and *loses* on easy ones. MVP is single-document grounded AI (ADR-005), where single-pass
is the right tool, so the MVP router is effectively "single-doc scope -> single-pass". The agentic
path (decomposition, multi-hop, retrieval grading, self-correcting re-query) is post-MVP (B5) and
gated on internal single-doc quality bars — both paths pass the same L1+L2/L3 gate.

The classifier is a cheap rule set here; a learned classifier is a later refinement. It records
*why* a query looks complex (for the trace and future calibration) without acting on it yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Route = Literal["single_pass", "agentic"]

# Surface markers of a multi-part / comparative / synthesis question. Detected but not yet acted
# on: at MVP every route resolves to single_pass; these feed the trace and the B5 promotion signal.
_COMPARATIVE_MARKERS: tuple[str, ...] = (
    " compare ",
    " versus ",
    " vs ",
    " difference between ",
    " across ",
    " both ",
    " and how ",
)


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    """The chosen route plus the complexity signal that informed it (ADR-016)."""

    route: Route
    looks_multipart: bool
    reason: str


def classify(query: str) -> RoutingDecision:
    """Classify a query and pick the cheapest pattern that answers it (MVP: always single-pass)."""
    padded = f" {query.strip().lower()} "
    looks_multipart = any(marker in padded for marker in _COMPARATIVE_MARKERS)
    # MVP boundary (ADR-005/016): the agentic path is not built yet, so even a multi-part query is
    # served single-pass over the single document in scope. The signal is recorded, not routed on.
    reason = (
        "multi-part markers present; served single-pass at MVP (agentic is B5)"
        if looks_multipart
        else "single-fact / single-doc scope"
    )
    return RoutingDecision(route="single_pass", looks_multipart=looks_multipart, reason=reason)


__all__ = ["Route", "RoutingDecision", "classify"]
