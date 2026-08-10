"""Converting public human-authored labels into anchor goldens (ADR-060).

The conversion is where ground truth could quietly become fiction, so these tests pin the places
that would be tempting to fudge: a question whose evidence cannot be located must be dropped rather
than scored against an empty set, a disputed unanswerable must not pad the abstention slice, and no
passage text may reach a golden file.

The fixture is a QASPER-shaped mapping written inline, so the suite needs no download and no
network — the same reason the M3 harness ships a placeholder set.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from policy_eval.benchmarks.qasper import convert, load_papers, summarise, write
from policy_eval.goldens import assert_no_passage_text

pytestmark = pytest.mark.g3  # this set *is* the G3 ground truth

_PARA_A = "Transformer models improved BLEU by 2.0 points on WMT 2014 English-to-German."
_PARA_B = "We trained on eight NVIDIA P100 GPUs for twelve hours."
_PARA_C = "Related work explores recurrent architectures for sequence transduction."


def _papers() -> dict[str, Any]:
    return {
        "paper1": {
            "title": "A Study",
            "full_text": [
                {"section_name": "Results", "paragraphs": [_PARA_A, _PARA_B]},
                {"section_name": "Related Work", "paragraphs": [_PARA_C]},
            ],
            "qas": [
                {
                    "question": "How much did BLEU improve?",
                    "question_id": "q-answerable",
                    "answers": [{"answer": {"unanswerable": False, "evidence": [_PARA_A]}}],
                },
                {
                    "question": "What is the authors' favourite colour?",
                    "question_id": "q-unanswerable",
                    "answers": [
                        {"answer": {"unanswerable": True, "evidence": []}},
                        {"answer": {"unanswerable": True, "evidence": []}},
                    ],
                },
                {
                    "question": "Disputed — one annotator found evidence",
                    "question_id": "q-disputed",
                    "answers": [
                        {"answer": {"unanswerable": True, "evidence": []}},
                        {"answer": {"unanswerable": False, "evidence": [_PARA_B]}},
                    ],
                },
                {
                    "question": "Evidence is a figure caption we cannot locate",
                    "question_id": "q-unlocatable",
                    "answers": [
                        {"answer": {"unanswerable": False, "evidence": ["Figure 3 shows ..."]}}
                    ],
                },
            ],
        }
    }


class TestCorpusConstruction:
    def test_each_paragraph_becomes_one_anchored_passage(self) -> None:
        converted = convert(_papers())
        assert len(converted.passages) == 3
        assert all(p.anchor_id.startswith("man-qasper-paper1:v1:") for p in converted.passages)

    def test_anchors_are_unique_and_carry_the_parse_version(self) -> None:
        converted = convert(_papers())
        anchor_ids = [p.anchor_id for p in converted.passages]
        assert len(set(anchor_ids)) == len(anchor_ids)
        assert all(":v1:" in a for a in anchor_ids)

    def test_char_offsets_match_the_paragraph_they_describe(self) -> None:
        # An anchor whose span does not match its text cannot resolve in the reader (ADR-025).
        for passage in convert(_papers()).passages:
            assert passage.char_end - passage.char_start == len(passage.text)


class TestGroundTruthFidelity:
    def test_answerable_question_maps_evidence_to_the_right_anchor(self) -> None:
        converted = convert(_papers())
        target = next(p for p in converted.passages if p.text == _PARA_A)

        judgements = [j for j in converted.tier1 if j["query_id"] == "q-answerable"]
        assert [j["anchor_id"] for j in judgements] == [target.anchor_id]
        assert all(j["grade"] == 3 for j in judgements)

    def test_unanimous_unanswerable_becomes_an_abstention_golden(self) -> None:
        converted = convert(_papers())
        golden = next(g for g in converted.tier2 if g["query_id"] == "q-unanswerable")
        assert golden["should_abstain"] is True
        assert golden["expected_anchor_ids"] == []

    def test_disputed_question_is_not_counted_as_a_no_answer_case(self) -> None:
        """One annotator found evidence, so refusing is a *false* abstention.

        Padding the abstention slice with disputed cases would reward over-refusal, which ADR-043
        tracks as a defect in its own right.
        """
        converted = convert(_papers())
        golden = next(g for g in converted.tier2 if g["query_id"] == "q-disputed")
        assert golden["should_abstain"] is False
        assert golden["expected_anchor_ids"]

    def test_question_whose_evidence_cannot_be_located_is_dropped(self) -> None:
        # Keeping it would score every system as having missed evidence absent from the corpus.
        converted = convert(_papers())
        assert all(q["query_id"] != "q-unlocatable" for q in converted.queries)
        assert all(g["query_id"] != "q-unlocatable" for g in converted.tier2)

    def test_every_query_has_either_judgements_or_an_abstention_golden(self) -> None:
        converted = convert(_papers())
        graded = {j["query_id"] for j in converted.tier1}
        abstaining = {g["query_id"] for g in converted.tier2 if g["should_abstain"]}
        assert {q["query_id"] for q in converted.queries} == graded | abstaining


class TestAdr040Discipline:
    def test_no_golden_payload_carries_passage_text(self) -> None:
        converted = convert(_papers())
        for name, payload in (
            ("queries", converted.queries),
            ("tier1", converted.tier1),
            ("tier2", converted.tier2),
        ):
            assert_no_passage_text(payload, where=name)

    def test_written_goldens_contain_anchors_not_prose(self, tmp_path: Path) -> None:
        converted = convert(_papers())
        goldens = tmp_path / "goldens"
        corpus = tmp_path / "corpus" / "qasper.json"

        write(converted, goldens_dir=goldens, corpus_path=corpus)

        blob = (goldens / "tier1_judgements.json").read_text(encoding="utf-8")
        assert _PARA_A not in blob  # the evidence text never leaves the corpus file
        assert "man-qasper-paper1:v1:" in blob
        # The corpus is the one place text lives, and it is written outside the goldens directory.
        assert _PARA_A in corpus.read_text(encoding="utf-8")

    def test_written_goldens_reload_through_the_existing_loaders(self, tmp_path: Path) -> None:
        from policy_eval.goldens import load_tier1_judgements, load_tier2_goldens

        goldens = tmp_path / "goldens"
        write(convert(_papers()), goldens_dir=goldens, corpus_path=tmp_path / "c.json")

        assert load_tier1_judgements(goldens / "tier1_judgements.json")
        assert load_tier2_goldens(goldens / "tier2_goldens.json")


class TestRoundTripAndSummary:
    def test_load_papers_round_trips(self, tmp_path: Path) -> None:
        source = tmp_path / "qasper.json"
        source.write_text(json.dumps(_papers()), encoding="utf-8")
        assert convert(load_papers(source)).queries

    def test_summary_counts_the_abstention_slice(self) -> None:
        assert summarise(convert(_papers()))["no_answer"] == 1
