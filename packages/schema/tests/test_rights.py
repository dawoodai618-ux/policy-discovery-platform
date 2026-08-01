"""Schema extensions for M2 — rights descriptor, control fields, anchor tuple (ADR-012/036/045)."""

from __future__ import annotations

from policy_schema import (
    SHARED,
    Anchor,
    Document,
    Passage,
    Rights,
    visibility_rank,
)


def test_visibility_is_totally_ordered() -> None:
    assert visibility_rank("metadata_only") < visibility_rank("abstract_only")
    assert visibility_rank("abstract_only") < visibility_rank("full_text")


def test_document_exposes_rights_descriptor() -> None:
    doc = Document(
        id="d1",
        work_id="w1",
        title="t",
        source_url="http://x",
        tenant_scope="tenant-a",
        visibility="abstract_only",
        may_generate_ai_derivative=False,
        redistribution_allowed=True,
    )
    rights = doc.rights
    assert isinstance(rights, Rights)
    assert rights.tenant_scope == "tenant-a"
    assert rights.visibility == "abstract_only"
    assert rights.may_generate_ai_derivative is False
    assert rights.redistribution_allowed is True


def test_passage_defaults_are_single_tenant_shared() -> None:
    # M1-style construction (no control fields) still yields a valid shared passage.
    p = Passage(
        id="p1",
        manifestation_id="m1",
        parse_version=1,
        kind="paragraph",
        text="x",
        anchor=Anchor("m1", 1, 1, 0, 1, "s"),
    )
    assert p.tenant_scope == SHARED
    assert p.visibility == "full_text"
    assert p.may_generate_ai_derivative is True


def test_anchor_id_omits_table_coords_when_absent() -> None:
    anchor = Anchor("m1", 1, 2, 3, 4, "sec")
    assert anchor.anchor_id == "m1:v1:p2:3-4"


def test_anchor_id_includes_table_cell_when_present() -> None:
    anchor = Anchor("m1", 1, 2, 3, 4, "sec", table_id="T1", row=0, col=2)
    assert anchor.anchor_id == "m1:v1:p2:3-4:tT1:r0:c2"
