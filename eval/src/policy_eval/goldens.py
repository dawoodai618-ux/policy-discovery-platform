"""Load the in-repo golden files and enforce the ADR-040 anchor-only discipline.

The whole reason the labelled set can live in the repository and run in CI is that it
references passages by **anchor id and parse_version, never by text** (ADR-040 / Chain E).
:func:`assert_no_passage_text` makes that a checked property rather than a convention: any
free-text passage field in a golden file is a release blocker, not a note.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from policy_eval.tier1 import Judgement
from policy_eval.tier2 import GoldenAnswer

GOLDENS_DIR = Path(__file__).resolve().parents[2] / "goldens"

# Keys that would smuggle passage text into an eval file (ADR-040 forbids all of them).
_FORBIDDEN_KEYS = frozenset({"text", "passage_text", "content", "body", "snippet"})


def assert_no_passage_text(obj: object, *, where: str = "<golden>") -> None:
    """Recursively reject any forbidden text-bearing key (ADR-040 discipline)."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in _FORBIDDEN_KEYS:
                raise ValueError(f"{where}: forbidden passage-text key {key!r} (ADR-040)")
            assert_no_passage_text(value, where=f"{where}.{key}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            assert_no_passage_text(item, where=f"{where}[{i}]")


def _load_json(path: Path) -> object:
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert_no_passage_text(raw, where=path.name)
    return raw


def load_tier1_judgements(path: Path | None = None) -> list[Judgement]:
    path = path or GOLDENS_DIR / "tier1_judgements.json"
    raw = _load_json(path)
    assert isinstance(raw, list)
    out: list[Judgement] = []
    for row in raw:
        assert isinstance(row, dict)
        out.append(
            Judgement(
                query_id=str(row["query_id"]),
                anchor_id=str(row["anchor_id"]),
                parse_version=int(row["parse_version"]),
                grade=int(row["grade"]),
            )
        )
    return out


def load_tier2_goldens(path: Path | None = None) -> list[GoldenAnswer]:
    path = path or GOLDENS_DIR / "tier2_goldens.json"
    raw = _load_json(path)
    assert isinstance(raw, list)
    out: list[GoldenAnswer] = []
    for row in raw:
        assert isinstance(row, dict)
        anchors: Iterable[object] = row.get("expected_anchor_ids", [])
        out.append(
            GoldenAnswer(
                query_id=str(row["query_id"]),
                expected_anchor_ids=frozenset(str(a) for a in anchors),
                should_abstain=bool(row["should_abstain"]),
            )
        )
    return out


__all__ = [
    "GOLDENS_DIR",
    "assert_no_passage_text",
    "load_tier1_judgements",
    "load_tier2_goldens",
]
