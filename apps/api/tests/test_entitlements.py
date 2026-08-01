"""G2 — entitlement-correctness suite (seed) — ADR-022/038.

These are deterministic and always run: they exercise the single authority that computes
``(identity × plan) ∩ rights`` and the per-path predicate profiles it emits. The headline
case ADR-038 names is here — the ``ai_generate`` path must refuse a passage that is
*readable* but carries ``may_generate_ai_derivative = false``.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import (
    AI_PLAN,
    BASELINE_PLAN,
    ControlFields,
    EntitlementsService,
)
from policy_api.access.identity import Identity
from policy_api.access.plans import Plan
from policy_schema.models import SHARED

pytestmark = pytest.mark.g2  # entitlement-correctness gate (ADR-022/031)

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"


def _identity(tenant: str = TENANT_A) -> Identity:
    return Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))


def _service(*, plan: Plan = AI_PLAN) -> EntitlementsService:
    return EntitlementsService(plans={TENANT_A: plan, TENANT_B: plan}, default_plan=BASELINE_PLAN)


# --- isolation: a foreign tenant's content is refused on every path -------------------


def test_foreign_tenant_refused_on_every_profile() -> None:
    ent = _service().resolve(_identity(TENANT_A))
    foreign = ControlFields(tenant_scope=TENANT_B, redistribution_allowed=True)
    for path in ("search", "read", "ai_generate", "extract"):
        assert ent.permits(path, foreign) is False


def test_own_and_shared_permitted_on_search() -> None:
    ent = _service().resolve(_identity(TENANT_A))
    assert ent.permits("search", ControlFields(tenant_scope=SHARED)) is True
    assert ent.permits("search", ControlFields(tenant_scope=TENANT_A)) is True


# --- the ADR-038 headline: readable but non-derivable ---------------------------------


def test_readable_but_non_derivable_reads_yes_ai_generate_no() -> None:
    ent = _service().resolve(_identity(TENANT_A))
    cf = ControlFields(
        tenant_scope=SHARED, visibility="full_text", may_generate_ai_derivative=False
    )
    assert ent.permits("read", cf) is True
    assert ent.permits("ai_generate", cf) is False


# --- visibility floors and plan ceilings ----------------------------------------------


def test_read_demands_full_text() -> None:
    ent = _service().resolve(_identity(TENANT_A))
    abstract = ControlFields(tenant_scope=SHARED, visibility="abstract_only")
    assert ent.permits("search", abstract) is True
    assert ent.permits("read", abstract) is False


def test_plan_visibility_ceiling_caps_read() -> None:
    # An abstract-only subscription cannot read a full-text document.
    metered = Plan(plan_id="abstract", max_visibility="abstract_only", features=frozenset())
    svc = EntitlementsService(plans={TENANT_A: metered}, default_plan=BASELINE_PLAN)
    ent = svc.resolve(_identity(TENANT_A))
    full = ControlFields(tenant_scope=SHARED, visibility="full_text")
    assert ent.permits("search", full) is True
    assert ent.permits("read", full) is False


# --- feature gating on the AI paths ---------------------------------------------------


def test_ai_paths_unavailable_without_feature() -> None:
    svc = EntitlementsService(plans={}, default_plan=BASELINE_PLAN)  # baseline: no AI feature
    ent = svc.resolve(_identity(TENANT_A))
    derivable = ControlFields(
        tenant_scope=SHARED, may_generate_ai_derivative=True, redistribution_allowed=True
    )
    assert ent.profile("ai_generate").available is False
    assert ent.permits("ai_generate", derivable) is False
    assert ent.permits("read", derivable) is True  # read is baseline, still works


def test_extract_requires_redistribution_and_feature() -> None:
    ent = _service(plan=AI_PLAN).resolve(_identity(TENANT_A))
    derivable_no_redist = ControlFields(
        tenant_scope=SHARED, may_generate_ai_derivative=True, redistribution_allowed=False
    )
    derivable_redist = ControlFields(
        tenant_scope=SHARED, may_generate_ai_derivative=True, redistribution_allowed=True
    )
    assert ent.permits("ai_generate", derivable_no_redist) is True
    assert ent.permits("extract", derivable_no_redist) is False  # redistribution withheld
    assert ent.permits("extract", derivable_redist) is True


# --- attribution keys on the acting tenant, not document scope (ADR-038) ---------------


def test_billing_tenant_is_acting_tenant_not_document_scope() -> None:
    ent = _service().resolve(_identity(TENANT_A))
    assert ent.billing_tenant_id == TENANT_A
    # A shared-corpus passage the acting tenant reads is still billed to the acting tenant.
    assert ent.permits("ai_generate", ControlFields(tenant_scope=SHARED)) is True


# --- caching + explicit invalidation --------------------------------------------------


def test_resolution_is_cached_and_invalidatable() -> None:
    svc = _service()
    first = svc.resolve(_identity(TENANT_A), now=1000.0)
    again = svc.resolve(_identity(TENANT_A), now=1001.0)
    assert again is first  # served from cache within TTL
    svc.invalidate(f"u@{TENANT_A}", TENANT_A)
    fresh = svc.resolve(_identity(TENANT_A), now=1002.0)
    assert fresh is not first


def test_expired_entitlement_is_reresolved() -> None:
    svc = _service()
    first = svc.resolve(_identity(TENANT_A), now=1000.0, ttl_seconds=300.0)
    assert first.is_expired(1000.0) is False
    assert first.is_expired(1300.0) is True
    later = svc.resolve(_identity(TENANT_A), now=1300.0, ttl_seconds=300.0)
    assert later is not first
