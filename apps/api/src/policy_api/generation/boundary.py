"""The generation boundary: an authoritative source-of-record rights re-check (ADR-039).

ADR-012 denormalises the controlling rights fields onto every Passage so retrieval can filter
without a join, accepting *bounded staleness*. ADR-022 caches entitlement decisions. Together they
leave the highest-consequence transition — a **revocation** (a licence lapsing, or
``may_generate_ai_derivative`` flipping to false) — with a stale window. Serving a search result you
should not have listed is bad; **generating an AI derivative you no longer have the right to
generate** is the failure that ends a licensing relationship, so the authoritative check belongs
exactly here, at the lowest-volume, highest-consequence point: immediately before retrieved context
enters a prompt.

The re-check is a small indexed lookup on the SoR for the *distinct manifestations* in the closure
(a handful per answer, not thousands of candidates per query). Passages whose current rights no
longer permit the path are dropped; if that empties the evidence set the system abstains via the
existing ADR-015 path. Derived stores stay the fast filter; the SoR remains the authority.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from policy_schema.models import Passage

from policy_api.access.entitlements import (
    ControlFields,
    Entitlement,
    EntitlementsService,
    PredicateProfile,
)


@runtime_checkable
class RightsSource(Protocol):
    """The authoritative current rights for a manifestation (Postgres SoR in production).

    Returns ``None`` when the manifestation is unknown or withdrawn — treated as revoked, so the
    boundary **fails closed** rather than trusting a possibly-stale denormalised copy.
    """

    def current_fields(self, manifestation_id: str) -> ControlFields | None: ...


class DictRightsSource:
    """In-memory SoR for CI: manifestation_id -> current ControlFields. Postgres is the seam."""

    def __init__(self, fields_by_manifestation: Mapping[str, ControlFields]) -> None:
        self._fields = dict(fields_by_manifestation)

    def current_fields(self, manifestation_id: str) -> ControlFields | None:
        return self._fields.get(manifestation_id)

    def revoke(self, manifestation_id: str) -> None:
        """Simulate a rights revocation — the manifestation is now unknown to the authority."""
        self._fields.pop(manifestation_id, None)

    def set_fields(self, manifestation_id: str, fields: ControlFields) -> None:
        self._fields[manifestation_id] = fields


@dataclass(frozen=True, slots=True)
class BoundaryResult:
    """Outcome of the SoR re-check: what survived, what was dropped, and whether to abstain."""

    surviving: list[Passage]
    dropped_ids: list[str]

    @property
    def abstained(self) -> bool:
        """True when the re-check emptied the evidence set — the caller abstains (ADR-039)."""
        return not self.surviving


def sor_recheck(
    closure: Sequence[Passage], sor: RightsSource, profile: PredicateProfile
) -> BoundaryResult:
    """Re-check each closure passage against the SoR's *current* rights; drop what no longer fits.

    A distinct manifestation is looked up once and its verdict applied to all its passages, so the
    cost is one indexed lookup per source document, not per passage.
    """
    verdict: dict[str, bool] = {}
    surviving: list[Passage] = []
    dropped: list[str] = []
    for passage in closure:
        mid = passage.manifestation_id
        if mid not in verdict:
            current = sor.current_fields(mid)
            verdict[mid] = current is not None and profile.permits(current)
        if verdict[mid]:
            surviving.append(passage)
        else:
            dropped.append(passage.id)
    return BoundaryResult(surviving=surviving, dropped_ids=dropped)


def revalidate_entitlement(
    entitlement: Entitlement, service: EntitlementsService, *, now: float | None = None
) -> Entitlement:
    """ADR-039(c): re-resolve entitlements for work that outlives the request token.

    An async job or an open SSE stream is bounded by neither ADR-022's request token nor its TTL, so
    before each new retrieval it re-resolves from the single authority. A job whose entitlement was
    revoked mid-flight gets the *new* (narrower) profiles and fails closed on the next hop.
    """
    service.invalidate(entitlement.identity.user_id, entitlement.identity.tenant_id)
    return service.resolve(entitlement.identity, now=now)


__all__ = [
    "BoundaryResult",
    "DictRightsSource",
    "RightsSource",
    "revalidate_entitlement",
    "sor_recheck",
]
