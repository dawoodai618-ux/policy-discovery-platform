"""Live L2 judge + extraction on real Claude (Haiku/Opus) — skip-guarded on ANTHROPIC_API_KEY.

Deterministic tests cover the gate logic; this exercises the real ADR-043 Haiku judge and ADR-046
extraction emitter end to end when a key is present, as M1's real-Claude path does.
"""

from __future__ import annotations

import pytest
from policy_api.generation.extract import Column, ExtractionSchema, extract
from policy_api.slice.config import get_settings

pytestmark = pytest.mark.live

_DEFICIT = "The fiscal deficit rose to 5.2 percent of GDP in 2023."


def _require_key() -> str:
    key = get_settings().anthropic_api_key
    if not key:
        pytest.skip("ANTHROPIC_API_KEY not set — live generation path not exercised")
    return key


def test_haiku_judge_entails_supported_and_rejects_unsupported() -> None:
    key = _require_key()
    from policy_api.generation.claude import ClaudeEntailmentJudge

    judge = ClaudeEntailmentJudge(api_key=key)
    supported = judge.entails("The deficit was 5.2 percent of GDP in 2023.", [_DEFICIT])
    unsupported = judge.entails("Unemployment reached eleven percent in 2023.", [_DEFICIT])
    assert supported > unsupported
    assert supported >= 0.6  # comfortably above the conservative launch threshold


def test_opus_escalator_constructs() -> None:
    key = _require_key()
    from policy_api.generation.claude import ClaudeEntailmentJudge

    assert ClaudeEntailmentJudge.opus(api_key=key).version == "claude-opus-4-8"


def test_real_extraction_emits_cited_reconcilable_cells() -> None:
    key = _require_key()
    from policy_api.generation.claude import ClaudeExtractionEmitter

    schema = ExtractionSchema((Column("year"), Column("amount", numeric=True)))
    closure = {"a1": _DEFICIT}
    context = f"[a1] {_DEFICIT}"
    result = extract(
        "pull the deficit figure with year and amount",
        schema,
        emitter=ClaudeExtractionEmitter(api_key=key),
        context=context,
        closure_text_by_anchor=closure,
        allowed_anchor_ids=["a1"],
    )
    amounts = [r.cell("amount") for r in result.rows if r.cell("amount") is not None]
    assert any(c.status == "ok" and c.datum is not None for c in amounts)  # type: ignore[union-attr]
