"""G1 — tenant-private upload GA isolation (F8, ADR-020/012).

Two layers, mirroring the M2 G1 suite but over *uploaded* content:

* the **app predicate** (``PredicateProfile.filter``) — always runs, deterministic;
* the **RLS backstop** over the private partition — skip-guarded on ``DATABASE_URL`` like
  the M2 RLS suite, asserting a bare SELECT with the app predicate removed still returns
  nothing foreign.

Plus the admission contract: an upload is feature-gated and can never enter shared scope.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from policy_api.access.db import TenantAwarePostgres
from policy_api.access.entitlements import BASELINE_PLAN, EntitlementsService
from policy_api.access.identity import Identity
from policy_api.access.plans import (
    FEATURE_AI_ANSWERS,
    FEATURE_PRIVATE_UPLOAD,
    Plan,
)
from policy_api.saas.uploads import (
    UploadNotPermittedError,
    UploadRequest,
    accept_upload,
)
from policy_schema.models import SHARED

pytestmark = pytest.mark.g1  # cross-tenant isolation gate (ADR-020/031)

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"

UPLOAD_PLAN = Plan(
    plan_id="upload",
    max_visibility="full_text",
    features=frozenset({FEATURE_AI_ANSWERS, FEATURE_PRIVATE_UPLOAD}),
)


def _service() -> EntitlementsService:
    return EntitlementsService(
        plans={TENANT_A: UPLOAD_PLAN, TENANT_B: UPLOAD_PLAN}, default_plan=BASELINE_PLAN
    )


def _entitlement(tenant: str, *, plan: Plan = UPLOAD_PLAN) -> "object":  # noqa: UP037
    svc = EntitlementsService(plans={tenant: plan}, default_plan=BASELINE_PLAN)
    return svc.resolve(
        Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))
    )


# --- admission contract ---------------------------------------------------------------


def test_upload_requires_feature() -> None:
    ent = _entitlement(TENANT_A, plan=BASELINE_PLAN)  # no private_upload feature
    with pytest.raises(UploadNotPermittedError):
        accept_upload(UploadRequest("d1", "My Notes", ["secret body"]), entitlement=ent)  # type: ignore[arg-type]


def test_upload_is_tagged_into_uploader_scope_never_shared() -> None:
    ent = _entitlement(TENANT_A)
    result = accept_upload(
        UploadRequest("d1", "My Private Report", ["para one", "para two"]),
        entitlement=ent,  # type: ignore[arg-type]
    )
    assert result.document.tenant_scope == TENANT_A
    assert result.document.tenant_scope != SHARED
    assert result.document.channel == "tenant_private"
    # Controlling field denormalised onto every passage (ADR-012).
    assert all(p.tenant_scope == TENANT_A for p in result.passages)


# --- app-predicate isolation (deterministic) ------------------------------------------


def test_foreign_tenant_cannot_see_uploaded_passages() -> None:
    """Tenant B's search profile filters out every passage of A's private upload."""
    ent_a = _service().resolve(
        Identity(user_id="u@a", tenant_id=TENANT_A, roles=frozenset({"researcher"}))
    )
    ent_b = _service().resolve(
        Identity(user_id="u@b", tenant_id=TENANT_B, roles=frozenset({"researcher"}))
    )
    upload = accept_upload(UploadRequest("d1", "A Private", ["x", "y", "z"]), entitlement=ent_a)

    visible_to_b = ent_b.profile("search").filter(upload.passages)
    assert visible_to_b == []  # none of A's private upload is visible to B
    visible_to_a = ent_a.profile("search").filter(upload.passages)
    assert len(visible_to_a) == 3  # the owner sees all of it


# --- RLS backstop over uploads (skip-guarded live) ------------------------------------


def _database_url() -> str:
    from policy_api.slice.config import get_settings

    return get_settings().database_url


@pytest.fixture()
def seeded_upload() -> Iterator[tuple[TenantAwarePostgres, EntitlementsService, str]]:
    dsn = _database_url()
    try:
        store = TenantAwarePostgres(dsn)
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Postgres not available at {dsn!r}: {exc}")

    with store._conn.transaction():  # noqa: SLF001
        store._conn.execute("DROP SCHEMA IF EXISTS access CASCADE")
    store.ensure_schema()

    svc = _service()
    run = uuid.uuid4().hex[:8]
    ent_a = svc.resolve(
        Identity(user_id="u@a", tenant_id=TENANT_A, roles=frozenset({"researcher"}))
    )
    upload = accept_upload(
        UploadRequest(f"{run}-upl", "A Private Upload", ["confidential para"]), entitlement=ent_a
    )
    with store.session(ent_a) as s:
        s.insert_document(upload.document)
        for p in upload.passages:
            s.insert_passage(p)
    try:
        yield store, svc, run
    finally:
        store.close()


def test_rls_backstop_hides_upload_from_other_tenant(
    seeded_upload: tuple[TenantAwarePostgres, EntitlementsService, str],
) -> None:
    store, svc, run = seeded_upload
    ent_b = svc.resolve(
        Identity(user_id="u@b", tenant_id=TENANT_B, roles=frozenset({"researcher"}))
    )
    # App predicate removed: RLS alone must keep A's uploaded passage out of B's session.
    with store.session(ent_b) as s:
        ids = set(s.passage_ids(apply_app_predicate=False))
        docs = set(s.document_ids())
    assert f"{run}-upl-p0" not in ids
    assert f"{run}-upl" not in docs
