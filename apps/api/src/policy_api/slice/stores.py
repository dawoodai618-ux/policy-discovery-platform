"""Postgres + pgvector store — the plan's real system-of-record + vector index.

One connection backs both the ``MetadataStore`` (canonical passages/anchors) and the
``VectorStore`` (pgvector ANN) protocols. Single-tenant for M1: no ``tenant_scope``, no
RLS, no per-tenant partition — those are the whole point of M2 (ADR-012/020) and are
deliberately absent here (ADR-052).

Vectors are passed as ``::vector`` literals rather than via a type adapter, so the code is
robust across pgvector-python versions.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from policy_schema.interfaces import VectorHit, VectorItem
from policy_schema.models import Anchor, Passage


def _vec_literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


class PostgresStore:
    """Implements ``policy_schema.MetadataStore`` and ``policy_schema.VectorStore``."""

    def __init__(self, dsn: str, dim: int) -> None:
        import psycopg

        self._dim = dim
        self._conn = psycopg.connect(dsn, autocommit=True)

    def close(self) -> None:
        self._conn.close()

    def ensure_schema(self) -> None:
        self._conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id            TEXT PRIMARY KEY,
                title         TEXT NOT NULL,
                source_url    TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS passages (
                id               TEXT PRIMARY KEY,
                manifestation_id TEXT NOT NULL,
                parse_version    INT  NOT NULL,
                kind             TEXT NOT NULL,
                text             TEXT NOT NULL,
                page             INT  NOT NULL,
                char_start       INT  NOT NULL,
                char_end         INT  NOT NULL,
                section_path     TEXT NOT NULL,
                parent_id        TEXT
            )
            """
        )
        self._conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS embeddings (
                passage_id    TEXT PRIMARY KEY REFERENCES passages(id) ON DELETE CASCADE,
                model         TEXT NOT NULL,
                model_version TEXT NOT NULL,
                dim           INT  NOT NULL,
                vector        vector({self._dim}) NOT NULL
            )
            """
        )

    # --- provenance (beyond the MetadataStore protocol; used to name the source) ---

    def save_document(self, doc_id: str, title: str, source_url: str) -> None:
        self._conn.execute(
            """
            INSERT INTO documents (id, title, source_url) VALUES (%s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title,
                                           source_url = EXCLUDED.source_url
            """,
            (doc_id, title, source_url),
        )

    # --- MetadataStore ---

    def save_passages(self, passages: Sequence[Passage]) -> None:
        with self._conn.cursor() as cur:
            for p in passages:
                cur.execute(
                    """
                    INSERT INTO passages (id, manifestation_id, parse_version, kind, text,
                                          page, char_start, char_end, section_path, parent_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET text = EXCLUDED.text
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
                    ),
                )

    def _row_to_passage(self, row: tuple[Any, ...]) -> Passage:
        (pid, man, pv, kind, text, page, cstart, cend, section, parent) = row
        return Passage(
            id=pid,
            manifestation_id=man,
            parse_version=pv,
            kind=kind,
            text=text,
            anchor=Anchor(
                manifestation_id=man,
                parse_version=pv,
                page=page,
                char_start=cstart,
                char_end=cend,
                section_path=section,
            ),
            parent_id=parent,
        )

    _SELECT = (
        "SELECT id, manifestation_id, parse_version, kind, text, page, "
        "char_start, char_end, section_path, parent_id FROM passages"
    )

    def get_passage(self, passage_id: str) -> Passage | None:
        row = self._conn.execute(f"{self._SELECT} WHERE id = %s", (passage_id,)).fetchone()
        return self._row_to_passage(row) if row is not None else None

    def get_children(self, parent_id: str) -> list[Passage]:
        rows = self._conn.execute(
            f"{self._SELECT} WHERE parent_id = %s ORDER BY char_start", (parent_id,)
        ).fetchall()
        return [self._row_to_passage(r) for r in rows]

    # --- VectorStore ---

    def upsert(self, items: Sequence[VectorItem]) -> None:
        with self._conn.cursor() as cur:
            for passage_id, vector, meta in items:
                dim_meta = meta.get("dim", self._dim)
                dim = dim_meta if isinstance(dim_meta, int) else self._dim
                cur.execute(
                    """
                    INSERT INTO embeddings (passage_id, model, model_version, dim, vector)
                    VALUES (%s, %s, %s, %s, %s::vector)
                    ON CONFLICT (passage_id) DO UPDATE SET vector = EXCLUDED.vector,
                                                           model = EXCLUDED.model,
                                                           model_version = EXCLUDED.model_version,
                                                           dim = EXCLUDED.dim
                    """,
                    (
                        passage_id,
                        str(meta.get("model", "")),
                        str(meta.get("model_version", "")),
                        dim,
                        _vec_literal(vector),
                    ),
                )

    def search(self, vector: Sequence[float], k: int) -> list[VectorHit]:
        rows = self._conn.execute(
            """
            SELECT passage_id, 1 - (vector <=> %s::vector) AS score
            FROM embeddings
            ORDER BY vector <=> %s::vector
            LIMIT %s
            """,
            (_vec_literal(vector), _vec_literal(vector), k),
        ).fetchall()
        return [(str(pid), float(score)) for pid, score in rows]
