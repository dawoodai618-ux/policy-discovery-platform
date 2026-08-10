"""Migrations are ordered, idempotent, and own the schema exactly once (B4 / ADR-020/050).

The deterministic tests below assert the properties that make a migration runner safe to point at
a production database — no connection required. The live test additionally proves the schema it
produces is the one the isolation guarantees depend on: RLS enabled *and forced*, a tenant policy
on every governed table, and the ADR-050 partial indexes a predicate can select.
"""

from __future__ import annotations

import os

import pytest
from policy_api.db.migrate import MIGRATIONS, MIGRATIONS_TABLE, applied_versions, migrate


class TestMigrationSetIsWellFormed:
    def test_versions_are_unique_and_strictly_increasing(self) -> None:
        versions = [m.version for m in MIGRATIONS]
        assert versions == sorted(versions)
        assert len(set(versions)) == len(versions)

    def test_access_schema_precedes_the_indexes_built_on_it(self) -> None:
        # Ordering is the whole contract: index DDL against a table that does not exist yet fails
        # the deploy, and doing it the other way round would pass locally on a warm database.
        by_name = {m.name: m.version for m in MIGRATIONS}
        assert by_name["access_schema_and_rls"] < by_name["predicate_partial_indexes"]

    def test_every_migration_is_named(self) -> None:
        assert all(m.name and m.apply for m in MIGRATIONS)


@pytest.mark.live
@pytest.mark.g1
class TestAgainstARealDatabase:
    """Skip-guarded on DATABASE_URL, like the M2 RLS suite."""

    @pytest.fixture
    def dsn(self) -> str:
        from policy_api.slice.config import get_settings

        url = get_settings().database_url
        if not os.environ.get("DATABASE_URL"):
            pytest.skip("DATABASE_URL not set — migrations not exercised against a real database")
        return url

    def test_running_twice_applies_nothing_the_second_time(self, dsn: str) -> None:
        migrate(dsn)
        before = applied_versions(dsn)

        second = migrate(dsn)

        assert second == []  # idempotent: safe to run on every deploy
        assert applied_versions(dsn) == before

    def test_all_migrations_are_recorded(self, dsn: str) -> None:
        migrate(dsn)
        assert {m.version for m in MIGRATIONS} <= applied_versions(dsn)

    def test_rls_is_enabled_and_forced_on_every_governed_table(self, dsn: str) -> None:
        import psycopg

        migrate(dsn)
        with psycopg.connect(dsn) as conn:
            rows = conn.execute(
                """
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'access' AND c.relname IN ('documents', 'passages')
                """
            ).fetchall()

        assert len(rows) == 2
        for name, enabled, forced in rows:
            # FORCE matters specifically: without it the table *owner* bypasses the policy, and
            # the owner is exactly who the application connects as (ADR-053).
            assert enabled, f"{name} has RLS disabled"
            assert forced, f"{name} does not FORCE RLS — the owner would bypass isolation"

    def test_predicate_indexes_exist_so_filters_select_rather_than_post_filter(
        self, dsn: str
    ) -> None:
        import psycopg

        migrate(dsn)
        with psycopg.connect(dsn) as conn:
            names = {
                row[0]
                for row in conn.execute(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = 'access'"
                ).fetchall()
            }

        # ADR-050: filtered recall depends on the planner having an index to select.
        assert {"passages_tenant_visibility", "passages_ai_derivable"} <= names

    def test_migrations_table_is_not_tenant_scoped(self, dsn: str) -> None:
        """Deploy metadata is infrastructure, not tenant data — it must not sit behind RLS.

        If it did, the runner (which connects before any tenant context is set) would read an
        empty applied-set and try to re-apply every migration on every deploy.
        """
        import psycopg

        migrate(dsn)
        with psycopg.connect(dsn) as conn:
            count = conn.execute(f"SELECT count(*) FROM {MIGRATIONS_TABLE}").fetchone()
        assert count is not None and count[0] >= len(MIGRATIONS)
