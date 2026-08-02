"""M8 metering: idempotency + attribution-correctness (ADR-023/038).

Attribution correctness is an entitlement-correctness property, so the attribution cases
carry the ``g2`` marker — a mis-metering bug in the revenue path is the same class of
failure the G2 gate exists to catch (billing the wrong tenant for shared-corpus AI).
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import (
    AI_PLAN,
    BASELINE_PLAN,
    Entitlement,
    EntitlementsService,
)
from policy_api.access.identity import Identity
from policy_api.saas.metering import (
    OP_AI_ANSWER,
    RecordingSink,
    UsageEvent,
    UsageMeter,
)
from policy_schema.models import SHARED

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"


def _entitlement(tenant: str) -> Entitlement:
    svc = EntitlementsService(plans={tenant: AI_PLAN}, default_plan=BASELINE_PLAN)
    identity = Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))
    return svc.resolve(identity)


# --- idempotency ----------------------------------------------------------------------


def test_duplicate_idempotency_key_billed_once() -> None:
    meter = UsageMeter()
    event = UsageEvent(
        idempotency_key="req-1", billing_tenant_id=TENANT_A, operation=OP_AI_ANSWER, quantity=1
    )
    assert meter.record(event) is True
    # A retry of the same request arrives with the same key — must not double-bill.
    assert meter.record(event) is False
    assert len(meter) == 1
    assert meter.usage_by_tenant() == {TENANT_A: 1}


def test_sink_receives_only_accepted_events() -> None:
    sink = RecordingSink()
    meter = UsageMeter(sink=sink)
    e1 = UsageEvent(
        idempotency_key="a", billing_tenant_id=TENANT_A, operation=OP_AI_ANSWER, quantity=1
    )
    meter.record(e1)
    meter.record(e1)  # duplicate — the at-least-once managed sink must not see it again
    assert len(sink.emitted) == 1


# --- attribution correctness (ADR-038) ------------------------------------------------


@pytest.mark.g2
def test_shared_corpus_ai_bills_acting_tenant_not_scope() -> None:
    """Tenant B asks an AI question over the shared corpus: bill B, never ``shared``."""
    ent_b = _entitlement(TENANT_B)
    event = UsageEvent.for_operation(
        ent_b,
        idempotency_key="ans-1",
        operation=OP_AI_ANSWER,
        tenant_scope_accessed=SHARED,  # what content was read
    )
    assert event.billing_tenant_id == TENANT_B
    assert event.tenant_scope_accessed == SHARED  # audit only
    meter = UsageMeter()
    meter.record(event)
    # The spend is attributed to the acting tenant, and nothing lands on the sentinel scope.
    assert meter.usage_by_tenant() == {TENANT_B: 1}
    assert SHARED not in meter.usage_by_tenant()


@pytest.mark.g2
def test_two_tenants_over_shared_corpus_are_not_conflated() -> None:
    meter = UsageMeter()
    for tenant, key in ((TENANT_A, "a1"), (TENANT_A, "a2"), (TENANT_B, "b1")):
        meter.record(
            UsageEvent.for_operation(
                _entitlement(tenant),
                idempotency_key=key,
                operation=OP_AI_ANSWER,
                tenant_scope_accessed=SHARED,
            )
        )
    assert meter.usage_by_tenant() == {TENANT_A: 2, TENANT_B: 1}
    assert len(meter.events_for(TENANT_B)) == 1
