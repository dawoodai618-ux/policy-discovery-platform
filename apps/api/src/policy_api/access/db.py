"""Tenant-aware Postgres — the RLS database backstop to the app predicates (ADR-020).

This is the *second* independent enforcement layer. The app-layer mandatory predicates
(``PredicateProfile.permits`` / a ``WHERE tenant_scope = ANY(...)``) are the first; here
Postgres Row-Level Security refuses a foreign tenant's rows **even if the app layer forgets
its filter**. Both layers key off the same server-set session context, which is derived
from the authenticated entitlement and never from client input.

Three realisation choices make the backstop real on a managed, single-role Postgres (where
the connecting role owns the tables *and* is superuser-class, as on Supabase) — ADR-053:

* policies are installed **FORCE ROW LEVEL SECURITY** so the table *owner* is subject to
  them (owners bypass plain RLS);
* because a **superuser / BYPASSRLS** role bypasses RLS regardless of FORCE, every tenant
  session runs under a dedicated **non-privileged role** via ``SET LOCAL ROLE`` — that is
  what actually engages RLS on a superuser connection, and it resets at transaction end;
* the session GUCs are set with ``set_config(name, value, is_local => true)`` — the
  parameterisable form of ``SET LOCAL`` — so tenant ids are bound as parameters, never
  string-interpolated.

Tenant-private data is additionally *physically partitioned* per tenant in the full design
(ADR-020); at M2 that is shape-only — the pooled table + RLS proves the isolation property
the partition later makes structural.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from policy_schema.models import SHARED, Document, Passage

from policy_api.access.entitlements import Entitlement
from policy_api.access.token import ENTITLEMENTS_GUC, TENANT_GUC, session_context

# The RLS predicate, shared by USING (reads) and WITH CHECK (writes): a row is in scope iff
# it is shared corpus or belongs to the session's tenant. current_setting(..., true) returns
# NULL when unset, so an un-scoped session sees only shared rows (fail-safe).
_RLS_PREDICATE = (
    f"tenant_scope = '{SHARED}' OR tenant_scope = current_setting('{TENANT_GUC}', true)"
)

# The non-privileged role tenant sessions run under so RLS engages even on a superuser
# connection. NOLOGIN — it is only ever entered via SET LOCAL ROLE, never connected to.
RLS_ROLE = "policy_rls"

# The access foundation owns its own schema, so its canonical tables never collide with the
# transitional M1 slice's ``public`` tables on a shared database (the slice is replaced in
# M4). ``_TABLES`` are the RLS-governed relations.
SCHEMA = "access"
_DOCUMENTS = f"{SCHEMA}.documents"
_PASSAGES = f"{SCHEMA}.passages"
_TABLES = (_DOCUMENTS, _PASSAGES)


class TenantAwarePostgres:
    """Pooled multi-tenant store with RLS as the isolation backstop (ADR-020)."""

    def __init__(self, dsn: str) -> None:
        import psycopg

        # Not autocommit: SET LOCAL / set_config(is_local) only bind within a transaction.
        self._conn = psycopg.connect(dsn)
        # Set once ensure_schema() has provisioned the role; None means the connecting role
        # is assumed already non-superuser (RLS engages without SET ROLE).
        self._rls_role: str | None = None

    def close(self) -> None:
        self._conn.close()

    def ensure_schema(self) -> None:
        with self._conn.transaction():
            cur = self._conn.cursor()
            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_DOCUMENTS} (
                    id            TEXT PRIMARY KEY,
                    work_id       TEXT NOT NULL,
                    title         TEXT NOT NULL,
                    source_url    TEXT NOT NULL,
                    tenant_scope  TEXT NOT NULL,
                    license_id    TEXT NOT NULL,
                    visibility    TEXT NOT NULL,
                    may_generate_ai_derivative BOOLEAN NOT NULL,
                    redistribution_allowed     BOOLEAN NOT NULL
                )
                """
            )
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_PASSAGES} (
                    id               TEXT PRIMARY KEY,
                    manifestation_id TEXT NOT NULL,
                    parse_version    INT  NOT NULL,
                    kind             TEXT NOT NULL,
                    text             TEXT NOT NULL,
                    page             INT  NOT NULL,
                    char_start       INT  NOT NULL,
                    char_end         INT  NOT NULL,
                    section_path     TEXT NOT NULL,
                    parent_id        TEXT,
                    tenant_scope     TEXT NOT NULL,
                    visibility       TEXT NOT NULL,
                    may_generate_ai_derivative BOOLEAN NOT NULL
                )
                """
            )
            for table in _TABLES:
                cur.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
                # FORCE so the table-owning role is subject to RLS too (owners bypass plain
                # RLS); the SET ROLE in session() handles the superuser case (ADR-053).
                cur.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
                cur.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
                cur.execute(
                    f"CREATE POLICY tenant_isolation ON {table} "
                    f"USING ({_RLS_PREDICATE}) WITH CHECK ({_RLS_PREDICATE})"
                )
            self._provision_rls_role(cur)

    def _provision_rls_role(self, cur: object) -> None:
        """Create the non-privileged RLS role and grant it table DML (best effort).

        On a superuser connection this is what makes RLS actually engage (via SET LOCAL
        ROLE in ``session``). If the connecting role lacks CREATE ROLE we assume it is
        already non-superuser — RLS then engages without a role switch — and leave
        ``_rls_role`` unset.
        """
        # RLS_ROLE is a fixed constant, never user input, so inlining it is injection-safe
        # and avoids parameter binding inside a DO block (unsupported server-side).
        try:
            cur.execute(  # type: ignore[attr-defined]
                f"""
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{RLS_ROLE}') THEN
                        CREATE ROLE {RLS_ROLE} NOLOGIN;
                    END IF;
                END $$;
                """
            )
            cur.execute(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {RLS_ROLE}")  # type: ignore[attr-defined]
            for table in _TABLES:
                cur.execute(  # type: ignore[attr-defined]
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {RLS_ROLE}"
                )
            # The connecting role is often BYPASSRLS (so FORCE alone can't engage RLS) and
            # not a member of the new role — grant membership so it may SET ROLE into it.
            cur.execute(f"GRANT {RLS_ROLE} TO CURRENT_USER")  # type: ignore[attr-defined]
            self._rls_role = RLS_ROLE
        except Exception:  # pragma: no cover - depends on connection privileges
            self._rls_role = None

    @contextmanager
    def session(self, entitlement: Entitlement) -> Iterator[_TenantSession]:
        """Open a tenant-scoped transaction whose RLS context is set server-side.

        Every read and write inside the block is filtered by RLS to the entitlement's
        tenant (plus shared corpus). The context comes from the entitlement, so a caller
        cannot widen it.
        """
        ctx = session_context(entitlement)
        allowed = tuple(entitlement.profile("search").allowed_tenant_scopes)
        with self._conn.transaction():
            cur = self._conn.cursor()
            # Drop into the non-privileged role first so RLS engages on a superuser
            # connection; LOCAL scopes it to this transaction (ADR-053).
            if self._rls_role is not None:
                cur.execute(f"SET LOCAL ROLE {self._rls_role}")
            for name in (TENANT_GUC, ENTITLEMENTS_GUC):
                cur.execute("SELECT set_config(%s, %s, true)", (name, ctx[name]))
            yield _TenantSession(cur, tenant_id=entitlement.identity.tenant_id, allowed=allowed)


class _TenantSession:
    """Handle to an open RLS-scoped transaction (returned by ``TenantAwarePostgres.session``)."""

    def __init__(self, cur: object, *, tenant_id: str, allowed: Sequence[str]) -> None:
        self._cur = cur
        self.tenant_id = tenant_id
        self._allowed = list(allowed)

    def current_tenant(self) -> str | None:
        """The tenant Postgres itself sees for this session — server-set, provably ours."""
        row = self._cur.execute(f"SELECT current_setting('{TENANT_GUC}', true)").fetchone()  # type: ignore[attr-defined]
        return None if row is None else row[0]

    def insert_document(self, doc: Document) -> None:
        r = doc.rights
        self._cur.execute(  # type: ignore[attr-defined]
            f"""
            INSERT INTO {_DOCUMENTS} (id, work_id, title, source_url, tenant_scope,
                                      license_id, visibility, may_generate_ai_derivative,
                                      redistribution_allowed)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                doc.id,
                doc.work_id,
                doc.title,
                doc.source_url,
                r.tenant_scope,
                r.license_id,
                r.visibility,
                r.may_generate_ai_derivative,
                r.redistribution_allowed,
            ),
        )

    def insert_passage(self, p: Passage) -> None:
        self._cur.execute(  # type: ignore[attr-defined]
            f"""
            INSERT INTO {_PASSAGES} (id, manifestation_id, parse_version, kind, text, page,
                                     char_start, char_end, section_path, parent_id,
                                     tenant_scope, visibility, may_generate_ai_derivative)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                p.id,
                p.manifestation_id,
                p.parse_version,
                p.kind,
                p.text,
                p.anchor.page,
                p.anchor.char_start,
                p.anchor.char_end,
                p.anchor.section_path,
                p.parent_id,
                p.tenant_scope,
                p.visibility,
                p.may_generate_ai_derivative,
            ),
        )

    def passage_ids(self, *, apply_app_predicate: bool = True) -> list[str]:
        """IDs of passages this session can read.

        With ``apply_app_predicate`` (the normal path) the mandatory tenant predicate is in
        the SQL. With it removed — a bare ``SELECT`` — any isolation that still holds is RLS
        alone: this is exactly the G1 backstop assertion.
        """
        if apply_app_predicate:
            rows = self._cur.execute(  # type: ignore[attr-defined]
                f"SELECT id FROM {_PASSAGES} WHERE tenant_scope = ANY(%s) ORDER BY id",
                (self._allowed,),
            ).fetchall()
        else:
            rows = self._cur.execute(  # type: ignore[attr-defined]
                f"SELECT id FROM {_PASSAGES} ORDER BY id"
            ).fetchall()
        return [r[0] for r in rows]

    def document_ids(self) -> list[str]:
        rows = self._cur.execute(  # type: ignore[attr-defined]
            f"SELECT id FROM {_DOCUMENTS} ORDER BY id"
        ).fetchall()
        return [r[0] for r in rows]
