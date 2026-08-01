"""ADR-050 iterative-scan + index-selection filtered recall — live pgvector, skip-guarded.

Recall under a selective predicate is a *database* behaviour, so — like the M1 pgvector and M2
RLS suites — this runs only when a real Postgres with pgvector ≥ 0.8 is reachable via
``DATABASE_URL``; otherwise it skips and the deterministic in-memory filtered-recall slice
(``test_filtered_recall.py``) still covers the pipeline logic. It asserts the two ADR-050
guarantees against the real engine: a ~1%-selectivity ``ai_generate`` predicate still surfaces
the relevant row (iterative scan), and the predicate is honoured (no non-derivable or
foreign-tenant row leaks).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from policy_api.retrieval.embedding import BagOfWordsEmbedder
from policy_api.retrieval.pgvector import PgVectorFilteredStore
from policy_schema.models import SHARED

pytestmark = [pytest.mark.live, pytest.mark.g3]

QUERY = "fiscal deficit percent of GDP"
ANSWER_TEXT = "The fiscal deficit rose to 5.2 percent of GDP in 2023."


def _database_url() -> str:
    from policy_api.slice.config import get_settings

    return get_settings().database_url


@pytest.fixture
def store() -> Iterator[PgVectorFilteredStore]:
    try:
        import psycopg  # noqa: F401
    except Exception as exc:  # psycopg not installed
        pytest.skip(f"psycopg unavailable: {exc}")

    embedder = BagOfWordsEmbedder()
    try:
        st = PgVectorFilteredStore(_database_url(), embedder.dim)
        st.ensure_schema()
    except Exception as exc:  # Postgres down, or pgvector < 0.8 (no HNSW / iterative scan)
        pytest.skip(f"Postgres+pgvector ≥ 0.8 not available: {exc}")

    st._conn.execute("DELETE FROM retrieval_vectors")
    rows = []
    # The one AI-derivable, on-topic answer row.
    rows.append(("answer", SHARED, "full_text", True, embedder.embed_query(ANSWER_TEXT)))
    # 200 non-derivable filler rows → ai_generate selectivity ≈ 0.5%.
    for i in range(200):
        vec = embedder.embed_query(f"unrelated administrative filler note {i}")
        rows.append((f"f{i}", SHARED, "full_text", False, vec))
    # A foreign-tenant row that IS on-topic and derivable — must be excluded by tenant scope.
    rows.append(("foreign", "tenant-OTHER", "full_text", True, embedder.embed_query(ANSWER_TEXT)))
    st.upsert(rows)
    try:
        yield st
    finally:
        st.close()


def test_iterative_scan_recalls_the_answer_at_harsh_selectivity(
    store: PgVectorFilteredStore,
) -> None:
    qv = BagOfWordsEmbedder().embed_query(QUERY)
    hits = store.search_under_predicate(
        qv,
        k=5,
        tenant_scopes=[SHARED, "tenant-a"],
        required_visibility="full_text",
        require_ai_derivative=True,
        iterative=True,
    )
    ids = [pid for pid, _ in hits]
    assert "answer" in ids  # found despite ~0.5% selectivity (ADR-050 iterative scan)
    assert "foreign" not in ids  # tenant predicate honoured
    assert all(not pid.startswith("f") for pid in ids)  # no non-derivable filler leaked


def test_predicate_is_index_selection_not_a_post_filter(store: PgVectorFilteredStore) -> None:
    # With the predicate lifted, the on-topic foreign row is a near neighbour and DOES surface —
    # proving the predicate (not a low rank) is what excludes it in the test above.
    qv = BagOfWordsEmbedder().embed_query(QUERY)
    hits = store.search_under_predicate(
        qv,
        k=5,
        tenant_scopes=[SHARED, "tenant-OTHER"],
        required_visibility="full_text",
        require_ai_derivative=True,
        iterative=True,
    )
    assert "foreign" in [pid for pid, _ in hits]
