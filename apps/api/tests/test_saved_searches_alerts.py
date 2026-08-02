"""M8 saved searches + alerts (F7), gated by the entitlement search profile (ADR-038)."""

from __future__ import annotations

from policy_api.access.entitlements import AI_PLAN, BASELINE_PLAN, EntitlementsService
from policy_api.access.identity import Identity
from policy_api.saas.alerts import AlertEngine, RecordingAlertSink, SavedSearch
from policy_schema.models import SHARED, Document

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"


def _entitlement(tenant: str):  # type: ignore[no-untyped-def]
    svc = EntitlementsService(plans={tenant: AI_PLAN}, default_plan=BASELINE_PLAN)
    return svc.resolve(
        Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))
    )


def _doc(doc_id: str, title: str, *, tenant_scope: str = SHARED) -> Document:
    return Document(
        id=doc_id,
        work_id=f"w-{doc_id}",
        title=title,
        source_url="https://example/x",
        tenant_scope=tenant_scope,
    )


def test_alert_fires_when_new_document_matches() -> None:
    sink = RecordingAlertSink()
    engine = AlertEngine(sink=sink)
    engine.save_search(
        SavedSearch(
            search_id="s1", tenant_id=TENANT_A, query_terms=frozenset({"fiscal", "deficit"})
        )
    )
    new = [
        _doc("d1", "Pakistan Fiscal Deficit Outlook 2024"),
        _doc("d2", "Education Access Report"),
    ]
    fired = engine.evaluate_new_documents(new, entitlement=_entitlement(TENANT_A))
    assert len(fired) == 1
    assert fired[0].kind == "saved_search"
    assert fired[0].subject_ids == ("d1",)


def test_no_alert_when_nothing_matches() -> None:
    engine = AlertEngine()
    engine.save_search(
        SavedSearch(search_id="s1", tenant_id=TENANT_A, query_terms=frozenset({"climate"}))
    )
    fired = engine.evaluate_new_documents(
        [_doc("d1", "Trade Policy Brief")], entitlement=_entitlement(TENANT_A)
    )
    assert fired == []


def test_saved_search_never_alerts_on_unentitled_document() -> None:
    """A saved search cannot surface a foreign tenant's private doc (F6/ADR-038)."""
    engine = AlertEngine()
    engine.save_search(
        SavedSearch(search_id="s1", tenant_id=TENANT_A, query_terms=frozenset({"budget"}))
    )
    # A private document owned by tenant B, matching the terms, must never fire for A.
    foreign = _doc("d-b", "Confidential Budget Memo", tenant_scope=TENANT_B)
    fired = engine.evaluate_new_documents([foreign], entitlement=_entitlement(TENANT_A))
    assert fired == []


def test_search_owned_by_other_tenant_is_not_evaluated() -> None:
    engine = AlertEngine()
    engine.save_search(
        SavedSearch(search_id="s-b", tenant_id=TENANT_B, query_terms=frozenset({"trade"}))
    )
    fired = engine.evaluate_new_documents(
        [_doc("d1", "Trade Policy Brief")], entitlement=_entitlement(TENANT_A)
    )
    assert fired == []  # A's evaluation never runs B's searches
