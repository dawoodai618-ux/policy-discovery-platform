"""Quantitative extraction — numbers out of documents in the requested shape (F14, ADR-046).

The highest-value repetitive task in policy research is transcribing figures into a spreadsheet, and
it is the *hardest* case for the grounding guarantee — which is why it gets its own verification
layer. Four rules carry it:

* **Schema-directed.** The user describes the wanted output in natural language; the system infers a
  structured schema (:func:`infer_schema`), renders it back to confirm (:func:`describe_schema`),
  then runs. The schema reuses ADR-015's structured-output mechanism for a user-given shape.
* **Every value is a cited datum** — ``{value, unit, period, basis, anchor, confidence}`` — never a
  bare number. The anchor resolves to a table cell (ADR-045) or a prose span.
* **L3 replaces entailment for numerics.** Each numeric cell is reconciled exactly against its
  source span (``verify.l3_reconcile``); a mismatch abstains the cell — rendered **explicitly empty
  with a reason**, never a plausible guess.
* **No silent coercion.** Where a numeric column mixes incompatible units/bases, the cells are
  **flagged**, not harmonised — the numeric form of ADR-017's conflict-surfacing rule.

Single-document extraction ships here (B3). Cross-document matrices are B5 (ADR-046/034). Small
extractions return in the chat turn; large ones are ADR-024 async jobs exporting CSV/XLSX with a
**provenance column per row** — implemented in :func:`to_csv` (XLSX writer is a seam).

**Serving contract (ADR-038/046).** This module is the verify-and-shape half; the retrieval that
feeds it is the caller's (the extract endpoint is a transport seam). Redistribution is *not* a
retrieval predicate — ``redistribution_allowed`` is a Document-level fact and is not denormalised
onto a Passage (see ``retrieval.pipeline`` contract). So the extract serving path retrieves under
the ``ai_generate`` profile and enforces the extra ``redistribution_allowed`` requirement at the
**boundary**, by re-checking the closure against the SoR with the ``extract`` profile
(``generation.boundary.sor_recheck``) before any cell is emitted — the check exercised by
``tests/test_extraction.py::test_extract_profile_gates_redistribution_at_the_boundary``.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from policy_schema.models import CitedDatum

from policy_api.generation.verify import l3_reconcile

CellStatus = Literal["ok", "abstained", "flagged"]

# Column-name hints that a column holds a number (drives the L3 route + unit-conflict flagging).
_NUMERIC_HINTS: tuple[str, ...] = (
    "amount",
    "value",
    "figure",
    "number",
    "count",
    "total",
    "percent",
    "share",
    "rate",
    "gdp",
    "budget",
    "deficit",
    "spend",
)


@dataclass(frozen=True, slots=True)
class Column:
    """One output column of the requested shape; ``numeric`` routes its cells through L3."""

    name: str
    numeric: bool = False


@dataclass(frozen=True, slots=True)
class ExtractionSchema:
    """The user-declared output shape, inferred from natural language and confirmed before a run."""

    columns: tuple[Column, ...]

    @property
    def numeric_columns(self) -> frozenset[str]:
        return frozenset(c.name for c in self.columns if c.numeric)


@dataclass(frozen=True, slots=True)
class RawCell:
    """A model-emitted cell *before* verification — anchor + as-written value and qualifiers."""

    column: str
    value: str
    anchor_id: str
    unit: str | None = None
    period: str | None = None
    basis: str | None = None


@runtime_checkable
class ExtractionEmitter(Protocol):
    """The model that fills the schema: rows of :class:`RawCell`, each citing an anchor (ADR-015).

    Deterministic stub in tests; the Claude implementation is a seam (``claude_judge``-style).
    """

    def emit(
        self,
        request: str,
        schema: ExtractionSchema,
        context: str,
        allowed_anchor_ids: Sequence[str],
    ) -> list[list[RawCell]]: ...


@dataclass(frozen=True, slots=True)
class ExtractionCell:
    """A verified output cell. ``datum`` is ``None`` when abstained (explicitly empty + reason)."""

    column: str
    datum: CitedDatum | None
    status: CellStatus
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ExtractionRow:
    cells: tuple[ExtractionCell, ...]

    def cell(self, column: str) -> ExtractionCell | None:
        for c in self.cells:
            if c.column == column:
                return c
        return None

    @property
    def anchor_ids(self) -> tuple[str, ...]:
        """Distinct source anchors this row cites, in first-seen order — the provenance set."""
        seen: dict[str, None] = {}
        for c in self.cells:
            if c.datum is not None:
                seen.setdefault(c.datum.anchor_id, None)
        return tuple(seen)


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    columns: tuple[str, ...]
    rows: tuple[ExtractionRow, ...]


def infer_schema(request: str) -> ExtractionSchema:
    """Best-effort parse of a NL request into a column schema (rendered back for confirmation).

    Reads a trailing "with a, b, c" / "columns: a, b, c" clause; a column is numeric if its name
    matches a quantity hint. This is the inference half of the ADR-046 confirm-then-run flow; the
    user always sees and can correct it before extraction runs.
    """
    match = re.search(r"(?:with|columns?:?|containing)\s+(.+)$", request, flags=re.IGNORECASE)
    tail = match.group(1) if match else request
    tail = re.sub(r"\bunits?\b", "", tail, flags=re.IGNORECASE)  # "units" qualifies, isn't a column
    names = [part.strip(" .") for part in re.split(r",|\band\b", tail) if part.strip(" .")]
    columns = tuple(
        Column(name=name, numeric=any(h in name.lower() for h in _NUMERIC_HINTS)) for name in names
    )
    return ExtractionSchema(columns=columns or (Column("value", numeric=True),))


def describe_schema(schema: ExtractionSchema) -> str:
    """Human-readable schema to show the user for confirmation before running (ADR-046)."""
    parts = [f"{c.name} (number)" if c.numeric else c.name for c in schema.columns]
    return "Columns: " + ", ".join(parts)


def _verify_cell(
    raw: RawCell,
    schema: ExtractionSchema,
    closure_text_by_anchor: Mapping[str, str],
    allowed_anchor_ids: frozenset[str],
) -> ExtractionCell:
    if raw.anchor_id not in allowed_anchor_ids:
        # L1: cited outside the supplied-context closure — abstain, do not guess.
        return ExtractionCell(raw.column, None, "abstained", "citation outside closure (L1)")
    datum = CitedDatum(
        value=raw.value,
        anchor_id=raw.anchor_id,
        unit=raw.unit,
        period=raw.period,
        basis=raw.basis,
    )
    if raw.column in schema.numeric_columns:
        source = closure_text_by_anchor.get(raw.anchor_id, "")
        if not l3_reconcile(datum, source):
            return ExtractionCell(
                raw.column, None, "abstained", "numeric reconciliation failed (L3)"
            )
    return ExtractionCell(raw.column, datum, "ok")


def _flag_unit_conflicts(rows: list[list[ExtractionCell]], schema: ExtractionSchema) -> None:
    """Non-coercion (ADR-046): if a numeric column mixes units, flag its cells — never harmonise."""
    for column in schema.numeric_columns:
        units = {
            cell.datum.unit
            for row in rows
            for cell in row
            if cell.column == column and cell.status == "ok" and cell.datum is not None
        }
        distinct = {u for u in units if u is not None}
        if len(distinct) > 1:
            for row in rows:
                for i, cell in enumerate(row):
                    if cell.column == column and cell.status == "ok":
                        row[i] = ExtractionCell(
                            cell.column, cell.datum, "flagged", "conflicting units in column"
                        )


def extract(
    request: str,
    schema: ExtractionSchema,
    *,
    emitter: ExtractionEmitter,
    context: str,
    closure_text_by_anchor: Mapping[str, str],
    allowed_anchor_ids: Sequence[str],
) -> ExtractionResult:
    """Run schema-directed extraction: emit -> per-cell L1+L3 -> non-coercion flagging (ADR-046)."""
    allowed = frozenset(allowed_anchor_ids)
    raw_rows = emitter.emit(request, schema, context, list(allowed_anchor_ids))
    verified: list[list[ExtractionCell]] = [
        [_verify_cell(raw, schema, closure_text_by_anchor, allowed) for raw in raw_row]
        for raw_row in raw_rows
    ]
    _flag_unit_conflicts(verified, schema)
    rows = tuple(ExtractionRow(cells=tuple(row)) for row in verified)
    return ExtractionResult(columns=tuple(c.name for c in schema.columns), rows=rows)


def to_csv(result: ExtractionResult) -> str:
    """Export with a provenance column per row (ADR-046). Abstained cells render as empty."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([*result.columns, "provenance"])
    for row in result.rows:
        values: list[str] = []
        for column in result.columns:
            cell = row.cell(column)
            if cell is None or cell.datum is None:
                values.append("")  # abstained/missing → explicitly empty
            elif cell.status == "flagged":
                values.append(f"{cell.datum.value} [flagged: {cell.reason}]")
            else:
                values.append(cell.datum.value)
        writer.writerow([*values, ";".join(row.anchor_ids)])
    return buffer.getvalue()


__all__ = [
    "Column",
    "ExtractionCell",
    "ExtractionEmitter",
    "ExtractionResult",
    "ExtractionRow",
    "ExtractionSchema",
    "RawCell",
    "describe_schema",
    "extract",
    "infer_schema",
    "to_csv",
]
