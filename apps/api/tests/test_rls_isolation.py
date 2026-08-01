"""G1 — cross-tenant isolation suite (seed) — ADR-020.

Runs against a real Postgres (RLS is a database feature, not a Python one), so it is
skip-guarded like the M1 pgvector tests: set ``DATABASE_URL`` (or put it in a repo-root
``.env``) and it executes live; otherwise it skips cleanly and the deterministic G2 suite
still covers the app-layer predicate.

The two independent enforcement layers are asserted separately:

* the **app predicate** (``WHERE tenant_scope = ANY(...)``) — the mandatory filter; and
* the **RLS backstop** — a *bare* ``SELECT`` with the app predicate deliberately removed,
  which must *still* return nothing foreign because Postgres RLS (installed FORCE, so the
  single connecting role is subject to it) refuses the rows.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from policy_api.access.db import TenantAwarePostgres
from policy_api.access.entitlements import AI_PLAN, BASELINE_PLAN, EntitlementsService
from policy_api.access.identity import Identity
from policy_schema.models import SHARED, Anchor, Document, Passage

pytestmark = pytest.mark.g1  # cross-tenant isolation gate (ADR-020/031)

TENANT_A = "tenant-a"
TENANT_B = "tenant-b"


def _database_url() -> str:
    from policy_api.slice.config import get_settings

    # Always a str (Settings.database_url has a local-docker default); the fixture below
    # skips cleanly when nothing is actually listening, so a bare CI never hangs.
    return get_settings().database_url


def _identity(tenant: str) -> Identity:
    return Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))


def _doc(doc_id: str, scope: str) -> Document:
    return Document(
        id=doc_id, work_id=f"w-{doc_id}", title="t", source_url="http://x", tenant_scope=scope
    )


def _passage(pid: str, scope: str) -> Passage:
    return Passage(
        id=pid,
        manifestation_id="m",
        parse_version=1,
        kind="paragraph",
        text="body",
        anchor=Anchor("m", 1, 1, 0, 4, "s"),
        tenant_scope=scope,
    )


@pytest.fixture()
def seeded() -> Iterator[tuple[TenantAwarePostgres, EntitlementsService, str]]:
    dsn = _database_url()
    try:
        store = TenantAwarePostgres(dsn)
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Postgres not available at {dsn!r}: {exc}")

    # Clean, deterministic start: drop and reinstall the access schema (it is isolated from
    # the M1 slice's public tables, so this touches nothing else).
    with store._conn.transaction():  # noqa: SLF001 - test hygiene, not public API
        store._conn.execute("DROP SCHEMA IF EXISTS access CASCADE")
    store.ensure_schema()

    svc = EntitlementsService(
        plans={TENANT_A: AI_PLAN, TENANT_B: AI_PLAN}, default_plan=BASELINE_PLAN
    )
    run = uuid.uuid4().hex[:8]  # unique ids so parallel/re-runs never collide

    ent_a = svc.resolve(_identity(TENANT_A))
    ent_b = svc.resolve(_identity(TENANT_B))
    # Seed under each tenant's own RLS session — writes are WITH CHECK'd, exactly as real
    # ingestion would run. Shared rows are insertable under any session.
    with store.session(ent_a) as s:
        s.insert_document(_doc(f"{run}-doc-shared", SHARED))
        s.insert_document(_doc(f"{run}-doc-a", TENANT_A))
        s.insert_passage(_passage(f"{run}-p-shared", SHARED))
        s.insert_passage(_passage(f"{run}-p-a", TENANT_A))
    with store.session(ent_b) as s:
        s.insert_document(_doc(f"{run}-doc-b", TENANT_B))
        s.insert_passage(_passage(f"{run}-p-b", TENANT_B))

    try:
        yield store, svc, run
    finally:
        store.close()


def test_session_tenant_is_set_server_side(
    seeded: tuple[TenantAwarePostgres, EntitlementsService, str],
) -> None:
    store, svc, _ = seeded
    with store.session(svc.resolve(_identity(TENANT_A))) as s:
        # Postgres itself reports the tenant — proof the context is server-set, not a
        # client claim (ADR-020 done-criterion 3).
        assert s.current_tenant() == TENANT_A


def test_app_predicate_isolates_tenant_a(
    seeded: tuple[TenantAwarePostgres, EntitlementsService, str],
) -> None:
    store, svc, run = seeded
    with store.session(svc.resolve(_identity(TENANT_A))) as s:
        ids = set(s.passage_ids(apply_app_predicate=True))
    assert f"{run}-p-shared" in ids
    assert f"{run}-p-a" in ids
    assert f"{run}-p-b" not in ids  # tenant B never visible


def test_rls_backstop_holds_with_app_predicate_removed(
    seeded: tuple[TenantAwarePostgres, EntitlementsService, str],
) -> None:
    store, svc, run = seeded
    # The whole point: remove the app WHERE clause; RLS alone must keep tenant B out.
    with store.session(svc.resolve(_identity(TENANT_A))) as s:
        ids = set(s.passage_ids(apply_app_predicate=False))
    assert f"{run}-p-b" not in ids
    assert f"{run}-p-shared" in ids
    assert f"{run}-p-a" in ids


def test_tenant_b_sees_only_its_own_and_shared(
    seeded: tuple[TenantAwarePostgres, EntitlementsService, str],
) -> None:
    store, svc, run = seeded
    with store.session(svc.resolve(_identity(TENANT_B))) as s:
        passages = set(s.passage_ids(apply_app_predicate=False))
        docs = set(s.document_ids())
    assert f"{run}-p-b" in passages
    assert f"{run}-p-shared" in passages
    assert f"{run}-p-a" not in passages  # tenant A never visible to B
    assert f"{run}-doc-a" not in docs
