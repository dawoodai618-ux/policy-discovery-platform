"""Deterministic generation stubs for M7 tests (importable, not a conftest — see ADR-055 note).

The real generator/judge/emitter are Claude (``generation.claude``); these provider-free stubs let
the full serving path, the grounding gate, extraction and streaming run in CI with no model call.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from policy_schema.models import Claim, Passage

from policy_api.generation.extract import ExtractionSchema, RawCell

_CONTEXT_LINE = re.compile(r"^\[(?P<anchor>[^\]]+)\]\s*(?P<text>.*)$")


def closure_text_by_anchor(closure: Sequence[Passage]) -> dict[str, str]:
    """Anchor id -> passage text, the map L2/L3 reconcile against."""
    return {p.anchor.anchor_id: p.text for p in closure}


def _parse_context(context: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in context.splitlines():
        match = _CONTEXT_LINE.match(line.strip())
        if match:
            pairs.append((match.group("anchor"), match.group("text")))
    return pairs


class EchoFirstPassageGenerator:
    """Emits one claim that quotes the first source verbatim — so it passes L1 and (lexical) L2.

    Reading the anchor + text straight out of the rendered context is exactly what a faithful model
    does; quoting guarantees the deterministic L2 judge scores 1.0, so the stub's *pass* is honest.
    """

    name = "echo-generator"
    version = "1"

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        pairs = _parse_context(context)
        if not pairs:
            return []
        anchor, text = pairs[0]
        return [Claim(text=text, citation_anchor_ids=[anchor])]


class FabricatingGenerator:
    """Emits a claim citing an anchor NOT in the closure — L1 must reject it (never ships)."""

    name = "fabricating-generator"
    version = "1"

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        return [Claim(text="A fabricated finding.", citation_anchor_ids=["man-fake:v1:p9:0-9"])]


class SilentGenerator:
    """Emits nothing — the honest abstention path (no supporting evidence)."""

    name = "silent-generator"
    version = "1"

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        return []


class ScriptedGenerator:
    """Returns preset claim lists, one per ``generate`` call — for the regenerate-once path."""

    name = "scripted-generator"
    version = "1"

    def __init__(self, scripts: Sequence[Sequence[Claim]]) -> None:
        self._scripts = [list(s) for s in scripts]
        self._call = 0

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        idx = min(self._call, len(self._scripts) - 1)
        self._call += 1
        return list(self._scripts[idx]) if self._scripts else []


class StubEmitter:
    """Returns preset extraction rows, ignoring the request — the deterministic F14 emitter."""

    def __init__(self, rows: Sequence[Sequence[RawCell]]) -> None:
        self._rows = [list(r) for r in rows]

    def emit(
        self,
        request: str,
        schema: ExtractionSchema,
        context: str,
        allowed_anchor_ids: Sequence[str],
    ) -> list[list[RawCell]]:
        return [list(r) for r in self._rows]


class ConstantJudge:
    """L2 judge that always returns a fixed score — to exercise threshold/borderline behaviour."""

    def __init__(self, score: float, *, name: str = "constant-judge") -> None:
        self.name = name
        self.version = "1"
        self._score = score

    def entails(self, claim_text: str, passages: Sequence[str]) -> float:
        return self._score


def build_closure_map(closure: Sequence[Passage]) -> Mapping[str, str]:
    return closure_text_by_anchor(closure)


__all__ = [
    "ConstantJudge",
    "EchoFirstPassageGenerator",
    "FabricatingGenerator",
    "ScriptedGenerator",
    "SilentGenerator",
    "StubEmitter",
    "build_closure_map",
    "closure_text_by_anchor",
]
