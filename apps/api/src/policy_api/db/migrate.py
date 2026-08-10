"""Ordered, idempotent schema migrations — how a database gets from empty to servable.

Through M8 the DDL lived inside two ``ensure_schema()`` methods that each caller had to remember
to invoke. That is fine for a test fixture and unusable for a deployment: there is no record of
what has been applied, no defined order between the access tables and the vector tables, and no
place to put a change that must run exactly once.

This runner adds the missing piece and deliberately does **not** re-copy the DDL. Each step either
delegates to the module that owns its tables or carries SQL for something no module owns. Copying
the ``CREATE TABLE`` statements here would create two sources of truth for one schema, and they
would drift the first time a column was added in one place — the failure mode is a production
table that silently differs from the one every test runs against.

Applied versions are recorded in ``access.schema_migrations``, so ``migrate()`` is safe to run on
every deploy and on a database that is already current.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from policy_api.access.db import SCHEMA, TenantAwarePostgres

MIGRATIONS_TABLE = f"{SCHEMA}.schema_migrations"

# The BGE-small dimension the local embedder produces (ADR-014 residency arm, default under
# ADR-059). A change here is an index rebuild and a re-embed, so it is a blue/green cutover
# (ADR-011), never an in-place migration.
VECTOR_DIM = 384

# ADR-050: predicates must *select an index* rather than post-filter, or filtered recall collapses
# at low selectivity. These partial indexes give the planner a direct path for the two predicate
# shapes every profile is built from, which is what keeps recall@k stable under the harsh ~1%
# tenant-private case rather than degrading into a scan-and-discard.
_PREDICATE_INDEXES = f"""
CREATE INDEX IF NOT EXISTS passages_tenant_visibility
    ON {SCHEMA}.passages (tenant_scope, visibility);

CREATE INDEX IF NOT EXISTS passages_shared_full_text
    ON {SCHEMA}.passages (id)
    WHERE tenant_scope = 'shared' AND visibility = 'full_text';

CREATE INDEX IF NOT EXISTS passages_ai_derivable
    ON {SCHEMA}.passages (tenant_scope, id)
    WHERE may_generate_ai_derivative;

CREATE INDEX IF NOT EXISTS passages_manifestation
    ON {SCHEMA}.passages (manifestation_id, parse_version);

CREATE INDEX IF NOT EXISTS documents_tenant_scope
    ON {SCHEMA}.documents (tenant_scope);
"""


@dataclass(frozen=True, slots=True)
class Migration:
    """One ordered step. ``apply`` receives an open connection and must be idempotent."""

    version: int
    name: str
    apply: Callable[[Any, str], None]


def _sql_step(sql: str) -> Callable[[Any, str], None]:
    def run(conn: Any, _dsn: str) -> None:
        conn.execute(sql)

    return run


def _access_schema(_conn: Any, dsn: str) -> None:
    """Access tables + RLS policies + the non-privileged RLS role (ADR-020/053)."""
    store = TenantAwarePostgres(dsn)
    try:
        store.ensure_schema()
    finally:
        store.close()


def _vector_schema(_conn: Any, dsn: str) -> None:
    """pgvector extension, vector table and HNSW indexes (ADR-008/037/050)."""
    from policy_api.retrieval.pgvector import PgVectorFilteredStore

    store = PgVectorFilteredStore(dsn, VECTOR_DIM)
    try:
        store.ensure_schema()
    finally:
        store.close()


MIGRATIONS: Sequence[Migration] = (
    Migration(1, "access_schema_and_rls", _access_schema),
    Migration(2, "vector_store_and_hnsw", _vector_schema),
    Migration(3, "predicate_partial_indexes", _sql_step(_PREDICATE_INDEXES)),
)


def _ensure_migrations_table(conn: Any) -> None:
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {MIGRATIONS_TABLE} (
            version     INT PRIMARY KEY,
            name        TEXT NOT NULL,
            applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def applied_versions(dsn: str) -> set[int]:
    """Versions already recorded as applied on this database."""
    import psycopg

    with psycopg.connect(dsn) as conn:
        _ensure_migrations_table(conn)
        rows = conn.execute(f"SELECT version FROM {MIGRATIONS_TABLE}").fetchall()
        conn.commit()
    return {int(row[0]) for row in rows}


def migrate(dsn: str, *, target: int | None = None) -> list[Migration]:
    """Apply every pending migration in order. Returns the ones applied by this call."""
    import psycopg

    done = applied_versions(dsn)
    pending = [m for m in MIGRATIONS if m.version not in done]
    if target is not None:
        pending = [m for m in pending if m.version <= target]

    applied: list[Migration] = []
    for migration in pending:
        with psycopg.connect(dsn) as conn:
            migration.apply(conn, dsn)
            conn.execute(
                f"INSERT INTO {MIGRATIONS_TABLE} (version, name) VALUES (%s, %s) "
                "ON CONFLICT (version) DO NOTHING",
                (migration.version, migration.name),
            )
            conn.commit()
        applied.append(migration)
    return applied


def main() -> int:
    """``policy-migrate`` — bring the database named by ``DATABASE_URL`` up to date."""
    from policy_api.slice.config import get_settings

    dsn = get_settings().database_url
    applied = migrate(dsn)
    if not applied:
        print("database already up to date")
    for migration in applied:
        print(f"applied {migration.version:03d} {migration.name}")
    return 0


__all__ = ["MIGRATIONS", "MIGRATIONS_TABLE", "Migration", "applied_versions", "main", "migrate"]
