"""Eval-panel submission tooling — the turnkey ingest path for the open-#10 labelled set.

The labelled eval corpus is authored by a **domain panel** (2–3 practising policy
researchers + a librarian); **engineering builds this tooling and never writes a label**
(ADR-040). This module is the contract between that human deliverable and the CI gates:

* a **query registry** (``queries.json``) mapping each ``query_id`` to the question *text*
  and its metadata (predicate profile, answer kind, language, wave). Query text is the
  user's own input — it is **not** passage text, so it lives in-repo legitimately; the
  ADR-040 anchors-never-text rule governs the *judgement/golden* files, which stay text-free.
* :func:`validate_submission` — referential integrity between the registry and the
  anchor-only judgements/goldens, ADR-040 abstention consistency, the ADR-010/036/045 anchor
  grammar, and parse-version pinning. It asserts the submission is *well-formed*; it never
  judges a label's *value* (that is the panel's authority).
* :func:`validate_wave` — wave-completeness gates: wave 1 = 50 retrieval-judged queries;
  wave 2 = 150 queries + 60 golden answers including ~15 deliberate no-answer cases.

When the real corpus lands it replaces ``goldens/*.json`` wholesale (new ``parse_version``);
this validator does not change, only the numbers it counts do.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from policy_eval.goldens import GOLDENS_DIR
from policy_eval.tier1 import Judgement
from policy_eval.tier2 import GoldenAnswer

# The four per-path predicate profiles a query is evaluated under (ADR-022/038/050).
VALID_PROFILES = frozenset({"search", "read", "ai_generate", "extract"})
# Answer kinds the panel tags a query with; ``no_answer`` pins a deliberate abstention case.
VALID_KINDS = frozenset({"factual", "numeric", "summary", "no_answer"})
# The ADR-040 graded-relevance scale: 0 not-relevant · 1 marginal · 2 relevant · 3 answers.
VALID_GRADES = frozenset({0, 1, 2, 3})

# Canonical anchor string (policy_schema.models.Passage.anchor_id):
#   <manifestation_id>:v<parse_version>:p<page>:<start>-<end>[:t<table>:r<row>:c<col>]
ANCHOR_ID_RE = re.compile(
    r"^[A-Za-z0-9._-]+:v(?P<pv>\d+):p\d+:\d+-\d+(?::t[A-Za-z0-9._-]+:r\d+:c\d+)?$"
)


@dataclass(frozen=True, slots=True)
class QuerySpec:
    """One evaluation query: its stable id, the question text, and panel metadata.

    ``query`` is the user-facing question — not passage text — so it is stored here. The
    anchor-referenced judgement/golden files carry no text at all (ADR-040).
    """

    query_id: str
    query: str
    predicate_profile: str
    kind: str
    language: str
    wave: int
    notes: str = ""


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """The result of validating a submission: well-formed or a list of concrete errors."""

    ok: bool
    errors: tuple[str, ...]
    n_queries: int
    n_judgements: int
    n_goldens: int
    n_no_answer: int


def parse_anchor_version(anchor_id: str) -> int | None:
    """Return the ``parse_version`` embedded in a well-formed anchor id, else ``None``."""
    m = ANCHOR_ID_RE.match(anchor_id)
    return int(m.group("pv")) if m else None


def load_queries(path: Path | None = None) -> list[QuerySpec]:
    """Load the query registry. Unlike the golden loaders this permits query *text*."""
    path = path or GOLDENS_DIR / "queries.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    out: list[QuerySpec] = []
    for row in raw:
        assert isinstance(row, dict)
        out.append(
            QuerySpec(
                query_id=str(row["query_id"]),
                query=str(row["query"]),
                predicate_profile=str(row["predicate_profile"]),
                kind=str(row["kind"]),
                language=str(row["language"]),
                wave=int(row["wave"]),
                notes=str(row.get("notes", "")),
            )
        )
    return out


def validate_submission(
    queries: Sequence[QuerySpec],
    judgements: Sequence[Judgement],
    goldens: Sequence[GoldenAnswer],
) -> ValidationReport:
    """Check a panel submission is well-formed. Asserts structure, never a label's value."""
    errors: list[str] = []

    # --- query registry: uniqueness + field validity ---
    by_id: dict[str, QuerySpec] = {}
    for q in queries:
        if q.query_id in by_id:
            errors.append(f"duplicate query_id {q.query_id!r}")
        by_id[q.query_id] = q
        if q.predicate_profile not in VALID_PROFILES:
            errors.append(f"{q.query_id}: invalid predicate_profile {q.predicate_profile!r}")
        if q.kind not in VALID_KINDS:
            errors.append(f"{q.query_id}: invalid kind {q.kind!r}")
        if not q.query.strip():
            errors.append(f"{q.query_id}: empty query text")
        if not q.language.strip():
            errors.append(f"{q.query_id}: empty language tag")
        if q.wave not in (1, 2):
            errors.append(f"{q.query_id}: wave must be 1 or 2, got {q.wave}")

    # --- Tier-1 judgements: known query, grade range, anchor grammar, parse-version pin ---
    for j in judgements:
        if j.query_id not in by_id:
            errors.append(f"judgement references unknown query_id {j.query_id!r}")
        if j.grade not in VALID_GRADES:
            errors.append(f"{j.query_id}: grade {j.grade} outside {sorted(VALID_GRADES)}")
        pv = parse_anchor_version(j.anchor_id)
        if pv is None:
            errors.append(f"{j.query_id}: malformed anchor {j.anchor_id!r}")
        elif pv != j.parse_version:
            errors.append(
                f"{j.query_id}: parse_version {j.parse_version} != anchor v{pv} "
                f"({j.anchor_id!r}) — a stale label (ADR-036)"
            )

    # --- Tier-2 goldens: known query, anchor grammar, ADR-040 abstention consistency ---
    n_no_answer = 0
    for g in goldens:
        gq = by_id.get(g.query_id)
        if gq is None:
            errors.append(f"golden references unknown query_id {g.query_id!r}")
        for a in g.expected_anchor_ids:
            if parse_anchor_version(a) is None:
                errors.append(f"{g.query_id}: malformed golden anchor {a!r}")
        if g.should_abstain:
            n_no_answer += 1
            if g.expected_anchor_ids:
                errors.append(f"{g.query_id}: abstaining golden must have no anchors (ADR-040)")
            if gq is not None and gq.kind != "no_answer":
                errors.append(
                    f"{g.query_id}: golden abstains but query kind is {gq.kind!r}, not 'no_answer'"
                )
        else:
            if not g.expected_anchor_ids:
                errors.append(f"{g.query_id}: answerable golden needs >=1 expected anchor")
            if gq is not None and gq.kind == "no_answer":
                errors.append(f"{g.query_id}: query kind 'no_answer' but golden does not abstain")

    return ValidationReport(
        ok=not errors,
        errors=tuple(errors),
        n_queries=len(queries),
        n_judgements=len(judgements),
        n_goldens=len(goldens),
        n_no_answer=n_no_answer,
    )


def validate_wave(
    queries: Sequence[QuerySpec],
    judgements: Sequence[Judgement],
    goldens: Sequence[GoldenAnswer],
    *,
    wave: int,
    min_queries: int,
    min_goldens: int = 0,
    min_no_answer: int = 0,
) -> ValidationReport:
    """Validate structure, then assert this wave's deliverable is complete.

    Wave 1 (M5 Tier-1): ``min_queries=50`` retrieval-judged queries. Wave 2 (M7 Tier-2):
    ``min_queries=150``, ``min_goldens=60``, ``min_no_answer=15``.
    """
    base = validate_submission(queries, judgements, goldens)
    errors = list(base.errors)

    wave_ids = {q.query_id for q in queries if q.wave == wave}
    if len(wave_ids) < min_queries:
        errors.append(f"wave {wave}: {len(wave_ids)} queries, need >= {min_queries}")

    wave_goldens = [g for g in goldens if g.query_id in wave_ids]
    if len(wave_goldens) < min_goldens:
        errors.append(f"wave {wave}: {len(wave_goldens)} golden answers, need >= {min_goldens}")

    wave_no_answer = sum(1 for g in wave_goldens if g.should_abstain)
    if wave_no_answer < min_no_answer:
        errors.append(f"wave {wave}: {wave_no_answer} no-answer goldens, need >= {min_no_answer}")

    return ValidationReport(
        ok=not errors,
        errors=tuple(errors),
        n_queries=base.n_queries,
        n_judgements=base.n_judgements,
        n_goldens=base.n_goldens,
        n_no_answer=base.n_no_answer,
    )


def main() -> int:
    """CLI: validate the in-repo submission. Wired as ``policy-eval-validate``."""
    from policy_eval.goldens import load_tier1_judgements, load_tier2_goldens

    report = validate_submission(load_queries(), load_tier1_judgements(), load_tier2_goldens())
    print(
        f"queries={report.n_queries} judgements={report.n_judgements} "
        f"goldens={report.n_goldens} no_answer={report.n_no_answer}"
    )
    if report.ok:
        print("OK — submission is well-formed.")
        return 0
    print(f"INVALID — {len(report.errors)} error(s):", file=sys.stderr)
    for e in report.errors:
        print(f"  - {e}", file=sys.stderr)
    return 1


__all__ = [
    "ANCHOR_ID_RE",
    "VALID_GRADES",
    "VALID_KINDS",
    "VALID_PROFILES",
    "QuerySpec",
    "ValidationReport",
    "load_queries",
    "main",
    "parse_anchor_version",
    "validate_submission",
    "validate_wave",
]
