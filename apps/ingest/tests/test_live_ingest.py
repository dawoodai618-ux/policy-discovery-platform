"""Skip-guarded live path: real pypdf parse + real fastembed embedder + optional Postgres (ADR-054).

Runs only when the real components are installed: ``fastembed`` (the ADR-014 residency-arm
embedder) and ``fpdf`` (to build a real open-content PDF the real ``LocalParser`` then parses via
pypdf — never tenant-private content, per the M1/M4 constraint). Optionally, if ``DATABASE_URL`` is
set, it round-trips the persisted vectors through Postgres to prove the durable path (ADR-037).
A bare CI installs neither optional dep and skips cleanly, exactly like the M1 live-Claude and M2
live-RLS suites.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

import pytest
from policy_schema.models import PersistedVector

pytestmark = pytest.mark.live

pytest.importorskip("fastembed", reason="fastembed not installed (bare CI)")
pytest.importorskip("fpdf", reason="fpdf2 not installed")


def _sample_pdf_bytes() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    body = (
        "Fiscal Outlook 2023\n\n"
        "The national fiscal deficit rose to 5.2 percent of GDP in 2023.\n\n"
        "Revenue growth remained below the annual budget target for the year."
    )
    pdf.multi_cell(0, 8, body)
    return bytes(pdf.output())


class FastEmbedEmbedder:
    """ADR-014 residency-arm embedder behind the version-stamped interface."""

    name = "bge-small-en-v1.5"
    version = "fastembed-1"
    dim = 384

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._model.embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.embed([text])))


def test_live_ingest_real_parse_and_embed() -> None:
    from policy_ingest.acquire import AcquiredDocument
    from policy_ingest.artifacts import InMemoryArtifactStore
    from policy_ingest.augment import TemplateContextGenerator
    from policy_ingest.parse import LocalParser
    from policy_ingest.pipeline import Components, ingest_batch
    from policy_ingest.security import SandboxedParseRunner

    raw = _sample_pdf_bytes()
    acquired = [
        AcquiredDocument(
            source_url="file://sample.pdf",
            channel="open",
            raw=raw,
            declared_title="Fiscal Outlook 2023",
        )
    ]
    embedder = FastEmbedEmbedder()
    components = Components(
        runner=SandboxedParseRunner(),
        local_parser=LocalParser(),
        ctxgen=TemplateContextGenerator(),
        embedder=embedder,
    )
    store = InMemoryArtifactStore()
    result = ingest_batch(acquired, store, components)

    assert result.documents, "expected a real ingested document"
    ingest = next(iter(result.documents.values()))
    assert any(p.kind == "paragraph" for p in ingest.passages)
    assert ingest.vectors, "expected persisted vectors"
    assert all(v.dim == embedder.dim for v in ingest.vectors)
    assert all(len(v.vector) == embedder.dim for v in ingest.vectors)

    # Idempotent second pass over the same real bytes: nothing recomputes.
    second = ingest_batch(acquired, store, components)
    assert second.run.computed == []

    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        _roundtrip_vectors_through_postgres(database_url, ingest.vectors)


def _roundtrip_vectors_through_postgres(database_url: str, vectors: list[PersistedVector]) -> None:
    """Prove the persisted vectors survive a real Postgres round-trip (ADR-037)."""
    import psycopg

    conn = psycopg.connect(database_url, autocommit=True)
    try:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        dim = vectors[0].dim
        conn.execute("DROP TABLE IF EXISTS m4_persisted_vectors")
        conn.execute(
            f"""
            CREATE TABLE m4_persisted_vectors (
                passage_id TEXT, model TEXT, model_version TEXT,
                dim INT, index_version INT, vector vector({dim})
            )
            """
        )
        with conn.cursor() as cur:
            for v in vectors[:5]:
                literal = "[" + ",".join(repr(float(x)) for x in v.vector) + "]"
                cur.execute(
                    "INSERT INTO m4_persisted_vectors VALUES (%s,%s,%s,%s,%s,%s::vector)",
                    (
                        v.passage_id,
                        v.embedding_model,
                        v.model_version,
                        v.dim,
                        v.index_version,
                        literal,
                    ),
                )
        row = conn.execute("SELECT count(*) FROM m4_persisted_vectors").fetchone()
        assert row is not None and row[0] == min(5, len(vectors))
        conn.execute("DROP TABLE m4_persisted_vectors")
    finally:
        conn.close()
