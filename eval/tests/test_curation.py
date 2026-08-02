"""The eval-panel submission contract (ADR-040 tooling; the panel writes the labels).

These tests pin the *validator* engineering ships so the domain panel's wave-1/wave-2
deliverables (open #10) can be ingested in one command. They never assert a label value —
they assert the submission is *well-formed*: referential integrity between the query
registry and the anchor-only judgements/goldens, the ADR-040 abstention consistency, and
the anchor-string grammar (ADR-010/036/045). Query *text* is the user's own input and lives
in the registry legitimately; passage text never appears anywhere (still guarded elsewhere).
"""

from __future__ import annotations

import pytest
from policy_eval.curation import (
    VALID_GRADES,
    VALID_KINDS,
    VALID_PROFILES,
    QuerySpec,
    load_queries,
    parse_anchor_version,
    validate_submission,
    validate_wave,
)
from policy_eval.goldens import (
    assert_no_passage_text,
    load_tier1_judgements,
    load_tier2_goldens,
)
from policy_eval.tier1 import Judgement
from policy_eval.tier2 import GoldenAnswer

pytestmark = pytest.mark.g3


# --- fixtures: a minimal, internally consistent submission ------------------------------


def _queries() -> list[QuerySpec]:
    return [
        QuerySpec("q-a", "What was the fiscal deficit in 2023?", "ai_generate", "numeric", "en", 1),
        QuerySpec("q-b", "Summarise the energy subsidy reform.", "ai_generate", "summary", "en", 1),
        QuerySpec("q-z", "What is the currency of Mars?", "ai_generate", "no_answer", "en", 2),
    ]


def _judgements() -> list[Judgement]:
    return [
        Judgement("q-a", "man-x:v1:p2:0-96", 1, 3),
        Judgement("q-a", "man-x:v1:p2:97-210", 1, 1),
        Judgement("q-b", "man-x:v1:p4:0-140", 1, 3),
    ]


def _goldens() -> list[GoldenAnswer]:
    return [
        GoldenAnswer("q-a", frozenset({"man-x:v1:p2:0-96"}), False),
        GoldenAnswer("q-b", frozenset({"man-x:v1:p4:0-140"}), False),
        GoldenAnswer("q-z", frozenset(), True),
    ]


# --- anchor grammar ---------------------------------------------------------------------


def test_parse_anchor_version_text_span() -> None:
    assert parse_anchor_version("man-sample01:v1:p2:0-96") == 1
    assert parse_anchor_version("man-x:v7:p10:141-300") == 7


def test_parse_anchor_version_cell_form() -> None:
    # Table cell anchors append :t<id>:r<row>:c<col> (ADR-045).
    assert parse_anchor_version("man-x:v3:p5:0-0:t1:r2:c4") == 3


def test_parse_anchor_version_rejects_malformed() -> None:
    assert parse_anchor_version("not-an-anchor") is None
    assert parse_anchor_version("man-x:p2:0-96") is None  # no version
    assert parse_anchor_version("man-x:vONE:p2:0-96") is None


# --- the happy path ---------------------------------------------------------------------


def test_consistent_submission_validates() -> None:
    report = validate_submission(_queries(), _judgements(), _goldens())
    assert report.ok, report.errors
    assert report.n_queries == 3
    assert report.n_no_answer == 1


def test_shipped_placeholder_set_is_well_formed() -> None:
    report = validate_submission(load_queries(), load_tier1_judgements(), load_tier2_goldens())
    assert report.ok, report.errors


# --- referential integrity --------------------------------------------------------------


def test_duplicate_query_id_rejected() -> None:
    qs = _queries() + [QuerySpec("q-a", "dup", "search", "factual", "en", 1)]
    report = validate_submission(qs, _judgements(), _goldens())
    assert not report.ok
    assert any("duplicate query_id" in e for e in report.errors)


def test_judgement_for_unknown_query_rejected() -> None:
    js = _judgements() + [Judgement("q-ghost", "man-x:v1:p1:0-10", 1, 2)]
    report = validate_submission(_queries(), js, _goldens())
    assert not report.ok
    assert any("q-ghost" in e for e in report.errors)


def test_golden_for_unknown_query_rejected() -> None:
    gs = _goldens() + [GoldenAnswer("q-ghost", frozenset({"man-x:v1:p1:0-10"}), False)]
    report = validate_submission(_queries(), _judgements(), gs)
    assert not report.ok
    assert any("q-ghost" in e for e in report.errors)


# --- field validity ---------------------------------------------------------------------


def test_grade_out_of_range_rejected() -> None:
    js = [Judgement("q-a", "man-x:v1:p2:0-96", 1, 5)]
    report = validate_submission(_queries(), js, _goldens())
    assert not report.ok
    assert any("grade" in e for e in report.errors)
    assert 5 not in VALID_GRADES


def test_invalid_profile_rejected() -> None:
    qs = [QuerySpec("q-a", "q", "superuser", "factual", "en", 1)]
    report = validate_submission(qs, [], [])
    assert not report.ok
    assert any("predicate_profile" in e for e in report.errors)
    assert "superuser" not in VALID_PROFILES


def test_invalid_kind_rejected() -> None:
    qs = [QuerySpec("q-a", "q", "search", "vibes", "en", 1)]
    report = validate_submission(qs, [], [])
    assert not report.ok
    assert any("kind" in e for e in report.errors)
    assert "vibes" not in VALID_KINDS


# --- parse-version pinning (ADR-036) ----------------------------------------------------


def test_parse_version_must_match_anchor() -> None:
    # Judgement declares parse_version 2 but the anchor is pinned to v1 — a stale label.
    js = [Judgement("q-a", "man-x:v1:p2:0-96", 2, 3)]
    report = validate_submission(_queries(), js, _goldens())
    assert not report.ok
    assert any("parse_version" in e for e in report.errors)


def test_malformed_judgement_anchor_rejected() -> None:
    js = [Judgement("q-a", "garbage", 1, 3)]
    report = validate_submission(_queries(), js, _goldens())
    assert not report.ok
    assert any("anchor" in e for e in report.errors)


# --- ADR-040 abstention consistency -----------------------------------------------------


def test_abstain_golden_must_have_no_anchors() -> None:
    gs = [GoldenAnswer("q-z", frozenset({"man-x:v1:p1:0-10"}), True)]
    report = validate_submission(_queries(), [], gs)
    assert not report.ok
    assert any("abstain" in e.lower() for e in report.errors)


def test_no_answer_kind_must_abstain() -> None:
    # q-z is kind=no_answer but its golden claims a real answer.
    gs = [GoldenAnswer("q-z", frozenset({"man-x:v1:p1:0-10"}), False)]
    report = validate_submission(_queries(), [], gs)
    assert not report.ok
    assert any("no_answer" in e for e in report.errors)


def test_answerable_golden_needs_anchors() -> None:
    gs = [GoldenAnswer("q-a", frozenset(), False)]
    report = validate_submission(_queries(), [], gs)
    assert not report.ok
    assert any("anchor" in e for e in report.errors)


# --- wave completeness ------------------------------------------------------------------


def test_wave_completeness_fails_when_short() -> None:
    report = validate_wave(_queries(), _judgements(), _goldens(), wave=1, min_queries=50)
    assert not report.ok
    assert any("wave 1" in e for e in report.errors)


def test_wave_completeness_passes_when_met() -> None:
    report = validate_wave(_queries(), _judgements(), _goldens(), wave=1, min_queries=2)
    assert report.ok, report.errors


def test_wave2_no_answer_quota_enforced() -> None:
    report = validate_wave(
        _queries(), _judgements(), _goldens(), wave=2, min_queries=1, min_no_answer=5
    )
    assert not report.ok
    assert any("no-answer" in e for e in report.errors)


# --- ADR-040: passages stay text-free even though queries carry text --------------------


def test_query_registry_carries_text_but_anchor_files_do_not() -> None:
    specs = load_queries()
    assert any(s.query for s in specs)  # queries legitimately carry their text
    # The anchor-referenced files remain text-free (the redistribution-critical property):
    # load_tier1_judgements runs assert_no_passage_text internally, so reaching here is proof.
    assert load_tier1_judgements()
    # And the guard still rejects passage text smuggled beside an anchor.
    with pytest.raises(ValueError, match="ADR-040"):
        assert_no_passage_text([{"anchor_id": "man-x:v1:p1:0-10", "snippet": "leaked text"}])
