"""The ADR-040 anchor-only discipline is a checked property of every golden file."""

from __future__ import annotations

import pytest
from policy_eval.goldens import (
    assert_no_passage_text,
    load_tier1_judgements,
    load_tier2_goldens,
)

pytestmark = pytest.mark.g3


def test_shipped_goldens_load_and_carry_no_text() -> None:
    # Loading validates and runs assert_no_passage_text internally; reaching here is the pass.
    assert load_tier1_judgements()
    assert load_tier2_goldens()


def test_a_text_bearing_golden_is_rejected() -> None:
    smuggled = [{"query_id": "q1", "anchor_id": "a", "text": "the deficit rose to 5.2%"}]
    with pytest.raises(ValueError, match="forbidden passage-text key"):
        assert_no_passage_text(smuggled)


def test_nested_text_key_is_rejected() -> None:
    smuggled = {"q": {"passages": [{"anchor_id": "a", "body": "leaked"}]}}
    with pytest.raises(ValueError, match="ADR-040"):
        assert_no_passage_text(smuggled)


def test_anchor_only_payload_is_accepted() -> None:
    clean = [{"query_id": "q1", "expected_anchor_ids": ["a", "b"], "should_abstain": False}]
    assert_no_passage_text(clean)  # does not raise
