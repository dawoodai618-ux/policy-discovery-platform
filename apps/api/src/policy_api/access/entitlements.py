"""The Entitlements service — the single authority that computes access (ADR-022).

``(identity × plan) ∩ rights`` is resolved in exactly one place, here, and nowhere else.
The output is consumed *verbatim* by retrieval, the DB session context, billing, and the
UI (ADR-012/020/038). No caller re-derives it, so no caller can diverge.

The intersection splits cleanly:

* the *(identity × plan)* half is resolved once per request into a set of **per-path
  predicate profiles** (``search`` / ``read`` / ``ai_generate`` / ``extract``), plus
  feature grants and quotas — this is what :meth:`EntitlementsService.resolve` returns;
* the *∩ rights* half is applied wherever a passage is touched, by asking the relevant
  profile ``permits(control_fields)`` — the control fields being the ADR-012 values
  denormalised onto every Passage/vector/lexical row.

Attribution keys on ``billing_tenant_id`` — the *acting* tenant — which is distinct from a
document's ``tenant_scope`` and is never used as an isolation key (ADR-038).
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from policy_schema.models import (
    SHARED,
    Passage,
    TenantScope,
    Visibility,
    visibility_rank,
)

from policy_api.access.identity import Identity
from policy_api.access.plans import (
    FEATURE_AI_ANSWERS,
    FEATURE_EXTRACT,
    Feature,
    Plan,
)

# The four access paths (ADR-038). The calling path names its profile; the profile — not
# the caller — decides the predicate values.
Path = Literal["search", "read", "ai_generate", "extract"]
PATHS: tuple[Path, ...] = ("search", "read", "ai_generate", "extract")


@dataclass(frozen=True, slots=True)
class ControlFields:
    """The access-controlling fields of a single retrievable unit.

    The first three are the ADR-012 triple denormalised onto every Passage/vector/lexical
    row (so a store can filter without a join). ``redistribution_allowed`` is *not* a
    per-passage retrieval predicate — it is a Document-level fact consulted only by the
    ``extract`` profile at the extraction boundary (ADR-038/046); it is included here so a
    profile stays a pure function of the fields it is handed.
    """

    tenant_scope: TenantScope = SHARED
    visibility: Visibility = "full_text"
    may_generate_ai_derivative: bool = True
    redistribution_allowed: bool = False

    @classmethod
    def of(cls, passage: Passage, *, redistribution_allowed: bool = False) -> ControlFields:
        """Lift a Passage's denormalised fields into ControlFields for a permit check."""
        return cls(
            tenant_scope=passage.tenant_scope,
            visibility=passage.visibility,
            may_generate_ai_derivative=passage.may_generate_ai_derivative,
            redistribution_allowed=redistribution_allowed,
        )


@dataclass(frozen=True, slots=True)
class PredicateProfile:
    """The predicate one path applies, already specialised to an (identity × plan).

    ``permits`` is the whole isolation-and-rights decision for a single unit: it is what
    retrieval filters with, what the DB session enforces alongside, and what the G1/G2
    gates assert on. A profile the plan does not grant is ``available = False`` and permits
    nothing.
    """

    path: Path
    allowed_tenant_scopes: frozenset[TenantScope]
    granted_visibility: Visibility  # the ceiling the *plan* pays for
    required_visibility: Visibility  # the floor this *path* demands
    require_ai_derivative: bool = False
    require_redistribution: bool = False
    available: bool = True

    def permits(self, cf: ControlFields) -> bool:
        """Does this path, for this identity×plan, allow touching a unit with these fields?"""
        if not self.available:
            return False
        if cf.tenant_scope not in self.allowed_tenant_scopes:
            return False
        # A unit is accessible only at the lesser of what the document exposes and what the
        # plan pays for; that effective tier must still meet the path's demand.
        effective = min(visibility_rank(cf.visibility), visibility_rank(self.granted_visibility))
        if effective < visibility_rank(self.required_visibility):
            return False
        if self.require_ai_derivative and not cf.may_generate_ai_derivative:
            return False
        if self.require_redistribution and not cf.redistribution_allowed:
            return False
        return True

    def filter(self, passages: Iterable[Passage]) -> list[Passage]:
        """Return only the passages this profile permits — the mandatory-predicate filter."""
        return [p for p in passages if self.permits(ControlFields.of(p))]


@dataclass(frozen=True, slots=True)
class Entitlement:
    """The resolved access decision for one request — the request-token payload (ADR-022).

    Short-lived: it is stamped at ``issued_at`` and valid for ``ttl_seconds``. Retrieval,
    the DB session, and billing read it directly and never recompute the intersection.
    """

    identity: Identity
    billing_tenant_id: str  # the acting tenant (ADR-038), distinct from any tenant_scope
    plan_id: str
    profiles: Mapping[Path, PredicateProfile]
    features: frozenset[Feature]
    quotas: Mapping[str, int]
    issued_at: float
    ttl_seconds: float

    def profile(self, path: Path) -> PredicateProfile:
        return self.profiles[path]

    def permits(self, path: Path, cf: ControlFields) -> bool:
        return self.profiles[path].permits(cf)

    def is_expired(self, now: float | None = None) -> bool:
        return (now if now is not None else time.time()) >= self.issued_at + self.ttl_seconds


# Per-path intrinsic demands (ADR-038), independent of identity/plan. Plan/role decide only
# whether the path is *available*; these decide what a permitted unit must look like.
_REQUIRED_VISIBILITY: dict[Path, Visibility] = {
    "search": "metadata_only",
    "read": "full_text",
    "ai_generate": "full_text",
    "extract": "full_text",
}
_REQUIRES_AI_DERIVATIVE: frozenset[Path] = frozenset({"ai_generate", "extract"})
_REQUIRES_REDISTRIBUTION: frozenset[Path] = frozenset({"extract"})
# Feature gate per path; paths absent here are baseline (always available to any principal).
_FEATURE_FOR_PATH: dict[Path, Feature] = {
    "ai_generate": FEATURE_AI_ANSWERS,
    "extract": FEATURE_EXTRACT,
}

DEFAULT_TTL_SECONDS = 300.0  # a request token bounds a request, not a job (ADR-039)


class EntitlementsService:
    """Resolves ``(identity × plan) ∩ rights`` once, centrally (ADR-022).

    Decisions are cached and can be invalidated explicitly on a plan or rights change; the
    cache honours each entitlement's own expiry so a stale grant is never served past its
    TTL.
    """

    def __init__(self, plans: Mapping[str, Plan], default_plan: Plan) -> None:
        # tenant_id -> Plan; tenants without an explicit plan fall to ``default_plan``.
        self._plans = dict(plans)
        self._default_plan = default_plan
        self._cache: dict[tuple[str, str], Entitlement] = {}

    def plan_for(self, tenant_id: str) -> Plan:
        return self._plans.get(tenant_id, self._default_plan)

    def resolve(
        self,
        identity: Identity,
        *,
        now: float | None = None,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> Entitlement:
        clock = now if now is not None else time.time()
        cache_key = (identity.user_id, identity.tenant_id)
        cached = self._cache.get(cache_key)
        if cached is not None and not cached.is_expired(clock):
            return cached

        plan = self.plan_for(identity.tenant_id)
        allowed_scopes: frozenset[TenantScope] = frozenset({SHARED, identity.tenant_id})
        profiles: dict[Path, PredicateProfile] = {}
        for path in PATHS:
            feature = _FEATURE_FOR_PATH.get(path)
            available = feature is None or plan.grants(feature)
            profiles[path] = PredicateProfile(
                path=path,
                allowed_tenant_scopes=allowed_scopes,
                granted_visibility=plan.max_visibility,
                required_visibility=_REQUIRED_VISIBILITY[path],
                require_ai_derivative=path in _REQUIRES_AI_DERIVATIVE,
                require_redistribution=path in _REQUIRES_REDISTRIBUTION,
                available=available,
            )

        entitlement = Entitlement(
            identity=identity,
            billing_tenant_id=identity.tenant_id,
            plan_id=plan.plan_id,
            profiles=profiles,
            features=plan.features,
            quotas=dict(plan.quotas),
            issued_at=clock,
            ttl_seconds=ttl_seconds,
        )
        self._cache[cache_key] = entitlement
        return entitlement

    def invalidate(self, user_id: str, tenant_id: str) -> None:
        """Drop a cached decision — call on a plan or rights change (ADR-022)."""
        self._cache.pop((user_id, tenant_id), None)

    def invalidate_tenant(self, tenant_id: str) -> None:
        """Drop every cached decision for a tenant (e.g. a plan change hits all its users)."""
        for key in [k for k in self._cache if k[1] == tenant_id]:
            self._cache.pop(key, None)

    def invalidate_all(self) -> None:
        self._cache.clear()


# A conservative default plan: search + read baseline, no AI/extract features, full-text
# subscription. The AI/extract features and concrete quotas are plan-catalogue data (#7/#13).
BASELINE_PLAN = Plan(plan_id="baseline", max_visibility="full_text", features=frozenset())
AI_PLAN = Plan(
    plan_id="ai",
    max_visibility="full_text",
    features=frozenset({FEATURE_AI_ANSWERS, FEATURE_EXTRACT}),
)

__all__ = [
    "AI_PLAN",
    "BASELINE_PLAN",
    "ControlFields",
    "Entitlement",
    "EntitlementsService",
    "Path",
    "PATHS",
    "PredicateProfile",
]
