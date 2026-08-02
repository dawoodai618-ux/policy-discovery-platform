"""M8 EU AI Act Article 50 transparency disclosures (ADR-049)."""

from __future__ import annotations

from policy_api.saas.disclosure import (
    DISCLOSURE_VERSION,
    export_provenance_header,
    interaction_disclosure,
    mark_answer,
)
from policy_schema.models import Answer, Claim


def test_interaction_disclosure_names_ai() -> None:
    notice = interaction_disclosure()
    assert "AI system" in notice
    assert "verified" in notice


def test_answer_is_marked_ai_generated() -> None:
    answer = Answer(
        abstained=False, claims=[Claim(text="x", citation_anchor_ids=["a1"], confidence=0.9)]
    )
    disclosed = mark_answer(answer, model_version="claude-opus-4-8")
    assert disclosed.disclosure.ai_generated is True
    assert disclosed.disclosure.model_version == "claude-opus-4-8"
    assert disclosed.disclosure.disclosure_version == DISCLOSURE_VERSION
    assert disclosed.answer is answer  # marking never mutates the verified answer


def test_abstention_is_also_marked() -> None:
    """An abstention is an AI-produced decision; Article 50 does not exempt it."""
    disclosed = mark_answer(Answer.abstain())
    assert disclosed.answer.abstained is True
    assert disclosed.disclosure.ai_generated is True


def test_export_header_carries_marking_and_provenance() -> None:
    header = export_provenance_header(
        columns=["year", "sector", "amount"], model_version="claude-opus-4-8"
    )
    assert header[0].startswith("# ")
    assert "AI-generated" in header[0]
    assert DISCLOSURE_VERSION in header[0]
    assert "claude-opus-4-8" in header[0]
    # Every export row keeps a provenance column (ADR-046).
    assert header[-1] == "source_provenance"
    assert header[1:4] == ["year", "sector", "amount"]
