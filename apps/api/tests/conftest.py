"""Shared fixtures for the M1 slice tests.

Deterministic tests (chunking, L1, abstention) need nothing external and always run.
Integration fixtures below skip cleanly when their real dependency is absent, so the
suite stays green in a bare CI while still exercising the real stack when Postgres is up
(`docker compose -f infra/docker-compose.yml up -d`) and, for generation, a key is set.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from pathlib import Path

import pytest
from policy_api.slice.embedding import BgeEmbedding
from policy_api.slice.stores import PostgresStore

DATA_DIR = Path(__file__).parent / "data"
SAMPLE_PDF = DATA_DIR / "sample_policy_brief.pdf"


@pytest.fixture(scope="session")
def sample_pdf() -> Path:
    if not SAMPLE_PDF.is_file():
        spec = importlib.util.spec_from_file_location(
            "make_sample_pdf", DATA_DIR / "make_sample_pdf.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build()
    return SAMPLE_PDF


@pytest.fixture(scope="session")
def embedder() -> BgeEmbedding:
    try:
        return BgeEmbedding()
    except Exception as exc:  # model download / runtime unavailable
        pytest.skip(f"local embedding model unavailable: {exc}")


@pytest.fixture(scope="session")
def ingested(sample_pdf: Path, embedder: BgeEmbedding) -> Iterator[PostgresStore]:
    from policy_api.slice.config import get_settings
    from policy_api.slice.pipeline import ingest_pdf

    dsn = get_settings().database_url
    try:
        store = PostgresStore(dsn, embedder.dim)
        store.ensure_schema()
    except Exception as exc:  # Postgres not up
        pytest.skip(f"Postgres+pgvector not available at {dsn!r}: {exc}")

    ingest_pdf(sample_pdf, store, embedder)
    try:
        yield store
    finally:
        store.close()
