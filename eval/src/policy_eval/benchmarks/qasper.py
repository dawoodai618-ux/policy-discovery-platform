"""QASPER → ADR-010 anchors: human-authored ground truth without a recruited panel (ADR-060).

ADR-040 wanted a labelled set whose judgements were written by domain-competent humans reading real
documents, referencing **anchors and never passage text**. It assumed those humans would be a panel
we recruited. They could not be recruited (ADR-060), but the *essential* property — labels authored
by humans independent of the system under test — does not require them to be ours.

QASPER supplies it: 5,049 questions over 1,585 papers, CC BY 4.0, written by practitioners who saw
only a title and abstract (so the questions genuinely demand retrieval rather than restating a
paragraph), each answerable question carrying the **evidence paragraphs** the answerer used, and
810 questions marked **unanswerable**. That last block is what no synthetic set can honestly
manufacture and exactly what the ADR-047 abstention slice and ADR-043's two-sided SLI need: cases
where the correct behaviour is to refuse.

Conversion is mechanical and that is the point — no judgement is exercised here, so none can be
smuggled in:

1. Each paper becomes a manifestation; each full-text paragraph becomes a Passage carrying an
   ADR-010 anchor at ``parse_version`` 1.
2. Each question becomes a query. Its evidence paragraphs are matched back to the paragraphs they
   came from, and the **anchors** of those paragraphs become the Tier-1 judgements and the Tier-2
   expected set. Text is read to locate a paragraph and then discarded.
3. Unanswerable questions become goldens with ``should_abstain`` true and an empty expected set.

**Domain shift is real and is not hidden** (ADR-060): these are NLP papers, not policy grey
literature. The resulting numbers validate the *mechanism* — filtered retrieval, fusion, rerank,
closure construction, L1/L2/L3, abstention — under realistic long-document structure. They do not
establish policy-domain retrieval quality, which is what the locally-authored policy slice is for.

The emitted goldens contain anchors, ids and grades only; ``goldens.assert_no_passage_text`` is
run over them before they are written, so the discipline is enforced rather than intended.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from policy_schema.models import Anchor

# Grades follow the existing Tier-1 convention (0 = irrelevant … 3 = fully relevant). QASPER marks
# evidence as used-or-not rather than graded, so evidence is a 3 and everything else is absent.
# Inventing intermediate grades from an unlabelled distinction would be fabricated ground truth.
EVIDENCE_GRADE = 3


@dataclass(frozen=True, slots=True)
class ConvertedPassage:
    """One paragraph of a benchmark paper, with the anchor a citation will resolve to."""

    passage_id: str
    manifestation_id: str
    anchor_id: str
    page: int
    char_start: int
    char_end: int
    section_path: str
    text: str


@dataclass(frozen=True, slots=True)
class ConvertedSet:
    """The complete conversion: a corpus to retrieve over and anchor-only goldens to score against.

    They are separated deliberately. The goldens go in the repository because they are small and
    carry no passage text; the corpus is rebuildable from the source dataset and stays out of it.
    """

    passages: list[ConvertedPassage]
    queries: list[dict[str, Any]]
    tier1: list[dict[str, Any]]
    tier2: list[dict[str, Any]]


def _normalise(text: str) -> str:
    """Whitespace-insensitive key for matching an evidence string back to its paragraph."""
    return " ".join(text.split()).strip().lower()


def _paper_passages(paper_id: str, paper: Mapping[str, Any]) -> list[ConvertedPassage]:
    """Flatten a paper's sections into anchored paragraph passages."""
    manifestation_id = f"man-qasper-{paper_id}"
    passages: list[ConvertedPassage] = []
    cursor = 0
    index = 0

    for section in paper.get("full_text") or []:
        section_name = str(section.get("section_name") or "body")
        for paragraph in section.get("paragraphs") or []:
            body = str(paragraph)
            if not body.strip():
                continue
            anchor = Anchor(
                manifestation_id=manifestation_id,
                parse_version=1,
                # QASPER has no page geometry; paragraph ordinal stands in for `page` so anchors
                # stay unique and ordered. The reader's coordinate overlay is a PDF concern and
                # this corpus is never rendered — only retrieved over and cited.
                page=index,
                char_start=cursor,
                char_end=cursor + len(body),
                section_path=section_name,
            )
            passages.append(
                ConvertedPassage(
                    passage_id=f"{manifestation_id}-p{index}",
                    manifestation_id=manifestation_id,
                    anchor_id=anchor.anchor_id,
                    page=index,
                    char_start=cursor,
                    char_end=cursor + len(body),
                    section_path=section_name,
                    text=body,
                )
            )
            cursor += len(body) + 1
            index += 1
    return passages


def _answers(qa: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    for entry in qa.get("answers") or []:
        answer = entry.get("answer")
        if isinstance(answer, Mapping):
            yield answer


def _is_unanswerable(qa: Mapping[str, Any]) -> bool:
    """True when every annotator marked the question unanswerable from the paper.

    Requiring unanimity is the conservative reading: if one annotator found evidence, the question
    is answerable and grading an abstention as correct would reward a false refusal. ADR-043 tracks
    over-abstention as a defect, so the abstention slice must not be padded with disputed cases.
    """
    answers = list(_answers(qa))
    return bool(answers) and all(bool(a.get("unanswerable")) for a in answers)


def _evidence_anchors(qa: Mapping[str, Any], by_text: Mapping[str, ConvertedPassage]) -> list[str]:
    """Anchors of the paragraphs annotators cited as evidence, in stable order."""
    anchors: list[str] = []
    seen: set[str] = set()
    for answer in _answers(qa):
        for evidence in answer.get("evidence") or []:
            passage = by_text.get(_normalise(str(evidence)))
            # Evidence that is a figure/table caption has no matching full-text paragraph; it is
            # skipped rather than guessed at, which is why a question can convert to zero anchors
            # and then be dropped below.
            if passage is not None and passage.anchor_id not in seen:
                seen.add(passage.anchor_id)
                anchors.append(passage.anchor_id)
    return anchors


def convert(papers: Mapping[str, Any], *, wave: int = 1, limit: int | None = None) -> ConvertedSet:
    """Convert a QASPER-shaped mapping of ``paper_id -> paper`` into corpus + anchor goldens."""
    passages: list[ConvertedPassage] = []
    queries: list[dict[str, Any]] = []
    tier1: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []

    for paper_id, paper in list(papers.items())[:limit]:
        paper_passages = _paper_passages(paper_id, paper)
        if not paper_passages:
            continue
        passages.extend(paper_passages)
        by_text = {_normalise(p.text): p for p in paper_passages}

        for qa in paper.get("qas") or []:
            question = str(qa.get("question") or "").strip()
            query_id = str(qa.get("question_id") or "").strip()
            if not question or not query_id:
                continue

            unanswerable = _is_unanswerable(qa)
            anchors = [] if unanswerable else _evidence_anchors(qa, by_text)
            # An answerable question whose evidence we could not locate carries no ground truth,
            # so it is dropped. Keeping it would silently score every system as having missed
            # evidence that was never in the corpus.
            if not unanswerable and not anchors:
                continue

            queries.append(
                {
                    "query_id": query_id,
                    "query": question,
                    "predicate_profile": "ai_generate",
                    #  is the existing vocabulary (curation.VALID_KINDS); QASPER questions are
                    # information-seeking, and  is what pins the abstention slice.
                    "kind": "no_answer" if unanswerable else "factual",
                    "language": "en",
                    "wave": wave,
                    "notes": f"QASPER {paper_id} (CC BY 4.0) — ADR-060 converted ground truth.",
                }
            )
            tier1.extend(
                {
                    "query_id": query_id,
                    "anchor_id": anchor,
                    "parse_version": 1,
                    "grade": EVIDENCE_GRADE,
                }
                for anchor in anchors
            )
            tier2.append(
                {
                    "query_id": query_id,
                    "expected_anchor_ids": anchors,
                    "should_abstain": unanswerable,
                }
            )

    return ConvertedSet(passages=passages, queries=queries, tier1=tier1, tier2=tier2)


def write(converted: ConvertedSet, *, goldens_dir: Path, corpus_path: Path) -> None:
    """Write anchor-only goldens into the repo and the text corpus outside it."""
    from policy_eval.goldens import assert_no_passage_text

    goldens_dir.mkdir(parents=True, exist_ok=True)
    corpus_path.parent.mkdir(parents=True, exist_ok=True)

    payloads = {
        "queries.json": converted.queries,
        "tier1_judgements.json": converted.tier1,
        "tier2_goldens.json": converted.tier2,
    }
    for name, payload in payloads.items():
        # Enforced, not intended: the ADR-040 rule is checked before anything is committed.
        assert_no_passage_text(payload, where=name)
        (goldens_dir / name).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    corpus_path.write_text(
        json.dumps(
            [
                {
                    "passage_id": p.passage_id,
                    "manifestation_id": p.manifestation_id,
                    "anchor_id": p.anchor_id,
                    "page": p.page,
                    "char_start": p.char_start,
                    "char_end": p.char_end,
                    "section_path": p.section_path,
                    "text": p.text,
                }
                for p in converted.passages
            ],
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def load_papers(path: Path) -> dict[str, Any]:
    """Read a QASPER split (``{paper_id: paper}``) from JSON."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected a mapping of paper_id -> paper")
    return raw


def summarise(converted: ConvertedSet) -> dict[str, int]:
    no_answer = sum(1 for row in converted.tier2 if row["should_abstain"])
    return {
        "passages": len(converted.passages),
        "queries": len(converted.queries),
        "judgements": len(converted.tier1),
        "goldens": len(converted.tier2),
        "no_answer": no_answer,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """``policy-eval-import-qasper <qasper.json> [--limit N] [--wave N]``."""
    import argparse

    parser = argparse.ArgumentParser(description="Convert a QASPER split into anchor goldens.")
    parser.add_argument("source", type=Path, help="QASPER split JSON (e.g. qasper-dev-v0.3.json)")
    parser.add_argument("--limit", type=int, default=None, help="convert only the first N papers")
    parser.add_argument("--wave", type=int, default=1)
    parser.add_argument("--goldens-dir", type=Path, default=Path("eval/goldens"))
    parser.add_argument("--corpus", type=Path, default=Path("eval/corpus/qasper_corpus.json"))
    args = parser.parse_args(argv)

    converted = convert(load_papers(args.source), wave=args.wave, limit=args.limit)
    write(converted, goldens_dir=args.goldens_dir, corpus_path=args.corpus)
    for key, value in summarise(converted).items():
        print(f"{key:>12}: {value}")
    return 0


__all__ = [
    "EVIDENCE_GRADE",
    "ConvertedPassage",
    "ConvertedSet",
    "convert",
    "load_papers",
    "main",
    "summarise",
    "write",
]
