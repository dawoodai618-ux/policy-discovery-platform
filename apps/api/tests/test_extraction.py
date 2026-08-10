"""Schema-directed extraction (F14): cited cells, L1+L3, non-coercion, CSV provenance (ADR-046)."""

from __future__ import annotations

from policy_api.access.entitlements import ControlFields
from policy_api.generation.boundary import DictRightsSource, sor_recheck
from policy_api.generation.extract import (
    Column,
    ExtractionSchema,
    RawCell,
    extract,
    infer_schema,
    to_csv,
)
from policy_api.generation.testing import StubEmitter
from policy_api.retrieval.testing import entitlement_for
from policy_schema.models import Anchor, Passage

_CLOSURE = {
    "a1": "The fiscal deficit rose to 5.2 percent of GDP in 2023.",
    "a2": "Health spending was 1240 million rupees in 2022.",
}
_ALLOWED = ["a1", "a2"]


def test_infer_schema_reads_columns_and_flags_numerics() -> None:
    schema = infer_schema("pull the budget figures as a table with year, sector, amount, and units")
    names = [c.name for c in schema.columns]
    assert names == ["year", "sector", "amount"]  # "units" is a qualifier, not a column
    assert schema.numeric_columns == frozenset({"amount"})


def test_cells_pass_l1_and_l3_or_abstain() -> None:
    schema = ExtractionSchema((Column("year"), Column("amount", numeric=True)))
    rows = [
        [RawCell("year", "2023", "a1"), RawCell("amount", "5.2", "a1", unit="percent")],
        [
            RawCell("year", "2022", "a2"),
            RawCell("amount", "9.9", "a2"),
        ],  # 9.9 not in source -> L3 fail
        [RawCell("year", "2021", "ghost")],  # anchor outside closure -> L1 fail
    ]
    result = extract(
        "x",
        schema,
        emitter=StubEmitter(rows),
        context="",
        closure_text_by_anchor=_CLOSURE,
        allowed_anchor_ids=_ALLOWED,
    )
    r0, r1, r2 = result.rows
    assert r0.cell("amount").status == "ok"  # type: ignore[union-attr]
    assert r1.cell("amount").status == "abstained"  # type: ignore[union-attr]
    assert "L3" in (r1.cell("amount").reason or "")  # type: ignore[union-attr]
    assert r2.cell("year").status == "abstained"  # type: ignore[union-attr]


def test_conflicting_units_are_flagged_never_harmonised() -> None:
    schema = ExtractionSchema((Column("amount", numeric=True),))
    rows = [
        [RawCell("amount", "5.2", "a1", unit="percent")],
        [RawCell("amount", "1240", "a2", unit="million")],  # incompatible basis in the same column
    ]
    result = extract(
        "x",
        schema,
        emitter=StubEmitter(rows),
        context="",
        closure_text_by_anchor=_CLOSURE,
        allowed_anchor_ids=_ALLOWED,
    )
    statuses = {row.cells[0].status for row in result.rows}
    assert statuses == {"flagged"}  # surfaced, not silently converted


def test_csv_export_carries_a_provenance_column_and_empty_abstentions() -> None:
    schema = ExtractionSchema((Column("year"), Column("amount", numeric=True)))
    rows = [
        [RawCell("year", "2023", "a1"), RawCell("amount", "5.2", "a1", unit="percent")],
        [RawCell("amount", "9.9", "a2")],  # abstains -> renders explicitly empty
    ]
    result = extract(
        "x",
        schema,
        emitter=StubEmitter(rows),
        context="",
        closure_text_by_anchor=_CLOSURE,
        allowed_anchor_ids=_ALLOWED,
    )
    csv_text = to_csv(result)
    header, first, second = csv_text.strip().splitlines()
    assert header == "year,amount,provenance"
    assert first == "2023,5.2,a1"  # provenance column carries the cell anchor(s)
    assert second.startswith(",,")  # abstained amount is empty, not a plausible guess


def test_extract_profile_gates_redistribution_at_the_boundary() -> None:
    """The serving contract: retrieve under ``ai_generate``, enforce redistribution at the boundary.

    ``redistribution_allowed`` is not denormalised onto a Passage, so it cannot be a retrieval
    predicate. The extract serving path therefore retrieves as an AI-derivative operation and
    re-checks the closure against the SoR with the ``extract`` profile — which additionally demands
    ``redistribution_allowed`` (ADR-038/046). This pins that the boundary makes that distinction.
    """
    passage = Passage(
        id="p1",
        manifestation_id="m1",
        parse_version=1,
        kind="paragraph",
        text="Health spending was 1240 million rupees in 2022.",
        anchor=Anchor("m1", 1, 1, 0, 47, "p1"),
    )
    ai_profile = entitlement_for(ai=True).profile("ai_generate")
    extract_profile = entitlement_for(ai=True).profile("extract")

    # A document that may feed AI answers but is NOT cleared for bulk redistribution.
    non_redistributable = DictRightsSource(
        {"m1": ControlFields(may_generate_ai_derivative=True, redistribution_allowed=False)}
    )
    assert not sor_recheck([passage], non_redistributable, ai_profile).abstained  # answerable
    assert sor_recheck([passage], non_redistributable, extract_profile).abstained  # not extractable

    # Cleared for redistribution -> the extract boundary now permits it.
    redistributable = DictRightsSource(
        {"m1": ControlFields(may_generate_ai_derivative=True, redistribution_allowed=True)}
    )
    assert not sor_recheck([passage], redistributable, extract_profile).abstained
