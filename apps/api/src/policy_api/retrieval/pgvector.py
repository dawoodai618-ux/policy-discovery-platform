"""Postgres + pgvector filtered vector store with ADR-050 iterative scans + index selection.

ADR-050 corrects an over-stated premise: filtering a vector index is **not** free. pgvector's
HNSW filter applies against the candidate set the graph traversal returns, so under a selective
predicate the engine returns ``ef_search`` candidates and *then* filters, leaving a small, biased
fraction of the intended top-k — recall degrades **silently**. Two mechanisms fix it, and both
live here:

* **(b) Iterative index scans (pgvector ≥ 0.8).** ``hnsw.iterative_scan`` keeps pulling from the
  graph until ``k`` *permitted* rows are found (bounded by ``max_scan_tuples``), rather than
  filtering one fixed batch. Set per session as a requirement, because it is not the default.
* **(c) Control fields as index selection, not post-filtering.** The denormalised ADR-012 control
  fields are columns here, and a **partial HNSW index** keyed on the common ``(tenant_scope,
  visibility, may_generate_ai_derivative)`` selection lets a selective predicate pick an index
  built over just those rows — the structural approach ADR-020 already applies to private data,
  extended to the shared corpus.

This is the production vector arm; the in-memory store is the CI default. Exercised in a
skip-guarded live test (``@pytest.mark.live``), exactly like the M1 pgvector and M2 RLS suites.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.models import Visibility, visibility_rank

# ADR-050(b): keep scanning the graph until k permitted rows are found. "relaxed_order" trades a
# small ordering approximation for far better filtered recall; the cap bounds worst-case latency.
ITERATIVE_SCAN_MODE = "relaxed_order"
DEFAULT_MAX_SCAN_TUPLES = 20000


def _vec_literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


class PgVectorFilteredStore:
    """A pgvector store that filters by *index selection* and scans iteratively (ADR-050)."""

    def __init__(self, dsn: str, dim: int) -> None:
        import psycopg

        self._dim = dim
        self._conn = psycopg.connect(dsn, autocommit=True)

    def close(self) -> None:
        self._conn.close()

    def ensure_schema(self) -> None:
        self._conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS retrieval_vectors (
                passage_id                 TEXT PRIMARY KEY,
                tenant_scope               TEXT NOT NULL,
                visibility                 TEXT NOT NULL,
                may_generate_ai_derivative BOOLEAN NOT NULL,
                vector                     vector({self._dim}) NOT NULL
            )
            """
        )
        # ADR-050(c): a partial HNSW index over the AI-derivable, full-text, shared slice — the
        # exact low-selectivity population the ai_generate profile narrows to. A selective
        # predicate matching this WHERE lets the planner scan an index built over only those rows
        # rather than post-filtering the full graph.
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS retrieval_vectors_ai_hnsw
            ON retrieval_vectors USING hnsw (vector vector_cosine_ops)
            WHERE may_generate_ai_derivative AND visibility = 'full_text'
            """
        )
        # The general index for the unfiltered / search path.
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS retrieval_vectors_hnsw
            ON retrieval_vectors USING hnsw (vector vector_cosine_ops)
            """
        )

    def upsert(
        self,
        items: Sequence[tuple[str, str, str, bool, Sequence[float]]],
    ) -> None:
        """Insert ``(passage_id, tenant_scope, visibility, may_ai, vector)`` rows."""
        with self._conn.cursor() as cur:
            for passage_id, tenant_scope, visibility, may_ai, vector in items:
                cur.execute(
                    """
                    INSERT INTO retrieval_vectors
                        (passage_id, tenant_scope, visibility, may_generate_ai_derivative, vector)
                    VALUES (%s, %s, %s, %s, %s::vector)
                    ON CONFLICT (passage_id) DO UPDATE SET vector = EXCLUDED.vector
                    """,
                    (passage_id, tenant_scope, visibility, may_ai, _vec_literal(vector)),
                )

    def _enable_iterative_scan(self, cur: object, max_scan_tuples: int) -> None:
        # SET LOCAL so it binds to this transaction only (ADR-053 uses the same discipline).
        # SET does not accept bound parameters ($1), so the values are interpolated — both are
        # code-controlled (a module constant and an int coerced here), never user input.
        cur.execute(f"SET LOCAL hnsw.iterative_scan = {ITERATIVE_SCAN_MODE}")  # type: ignore[attr-defined]
        cur.execute(f"SET LOCAL hnsw.max_scan_tuples = {int(max_scan_tuples)}")  # type: ignore[attr-defined]

    def search_under_predicate(
        self,
        vector: Sequence[float],
        k: int,
        *,
        tenant_scopes: Sequence[str],
        required_visibility: Visibility = "metadata_only",
        require_ai_derivative: bool = False,
        iterative: bool = True,
        max_scan_tuples: int = DEFAULT_MAX_SCAN_TUPLES,
    ) -> list[tuple[str, float]]:
        """Top-``k`` permitted neighbours — the ADR-012 predicate as an indexed WHERE (ADR-050).

        ``iterative=False`` reproduces the pre-ADR-050 post-filter behaviour, for the live test
        that demonstrates the difference. The predicate is a WHERE on indexed control-field
        columns, never a ``passage_id = ANY(...)`` post-filter of a fixed candidate set.
        """
        min_rank = visibility_rank(required_visibility)
        all_visibilities: tuple[Visibility, ...] = ("metadata_only", "abstract_only", "full_text")
        allowed_visibilities = [v for v in all_visibilities if visibility_rank(v) >= min_rank]
        lit = _vec_literal(vector)
        with self._conn.cursor() as cur:
            # Wrap in an explicit transaction so SET LOCAL applies to the query below.
            cur.execute("BEGIN")
            try:
                if iterative:
                    self._enable_iterative_scan(cur, max_scan_tuples)
                sql = """
                    SELECT passage_id, 1 - (vector <=> %s::vector) AS score
                    FROM retrieval_vectors
                    WHERE tenant_scope = ANY(%s)
                      AND visibility = ANY(%s)
                """
                params: list[object] = [lit, list(tenant_scopes), allowed_visibilities]
                if require_ai_derivative:
                    sql += " AND may_generate_ai_derivative"
                sql += " ORDER BY vector <=> %s::vector LIMIT %s"
                params.extend([lit, k])
                rows = cur.execute(sql, params).fetchall()
            finally:
                cur.execute("COMMIT")
        return [(str(pid), float(score)) for pid, score in rows]


__all__ = [
    "DEFAULT_MAX_SCAN_TUPLES",
    "ITERATIVE_SCAN_MODE",
    "PgVectorFilteredStore",
]
