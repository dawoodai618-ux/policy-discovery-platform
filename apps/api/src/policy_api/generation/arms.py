"""Which arm serves this deployment — the single place model selection is resolved (ADR-059).

ADR-011/019 make every model a version-stamped, swappable component. That only pays off if the
swap happens in *one* place: a caller that reaches for a concrete model re-introduces exactly the
coupling the Protocols removed, and a second selection site is a second thing to get wrong when the
tier changes. Everything downstream takes a ``Generator``/``EntailmentJudge``/``Reranker``, so this
module is the only code that knows which one exists.

Resolution is **explicit env first, then best-available, then deterministic floor**:

===================  =========================================================================
``POLICY_AI_TIER``   behaviour
===================  =========================================================================
``extractive``       verbatim-span generator + lexical judge. No weights, no daemon, no network.
``local``            Ollama generator + NLI judge + BGE reranker (ADR-059 default when present).
``hosted``           Claude generator + Haiku judge — requires a funded ``ANTHROPIC_API_KEY``.
unset                probe ``local``, fall back to ``extractive``.
===================  =========================================================================

The floor is never an error path. A deployment with no weights, no daemon and no key still serves
grounded, cited, verified answers — less fluently — because the correctness layers (L1 anchor
validity, L3 numeric reconciliation) contain no model at all and L2 falls back to the deterministic
lexical judge. Degradation is in *phrasing*, never in what may be rendered.

Probing is cached: constructing a judge loads ~400 MB of weights, so resolution happens once per
process, not once per request.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from policy_schema.interfaces import EntailmentJudge, Generator, Reranker

from policy_api.generation.extractive import ExtractiveGenerator
from policy_api.generation.verify import LexicalEntailmentJudge
from policy_api.retrieval.rerank import LexicalOverlapReranker

Tier = Literal["extractive", "local", "hosted"]


@dataclass(frozen=True, slots=True)
class ModelArms:
    """The resolved tier and its components, stamped for traces and cache keys (ADR-033/048)."""

    tier: Tier
    generator: Generator
    judge: EntailmentJudge
    reranker: Reranker

    @property
    def stamp(self) -> str:
        """Stable identity of this arm set — cache-key and eval-baseline material (ADR-011)."""
        return (
            f"{self.tier}:{self.generator.name}@{self.generator.version}"
            f"/{self.judge.name}@{self.judge.version}"
            f"/{self.reranker.name}@{self.reranker.version}"
        )


def _floor_generator() -> Generator:
    return ExtractiveGenerator()


def _local_judge() -> EntailmentJudge | None:
    from policy_api.generation.nli import try_default_judge

    return try_default_judge()


def _local_reranker() -> Reranker | None:
    from policy_api.retrieval.bge import try_default_reranker

    return try_default_reranker()


def _hosted_arms() -> ModelArms | None:
    """Claude arms, retained by ADR-059 and selected only when a key is actually present."""
    from policy_api.slice.config import get_settings

    if not get_settings().anthropic_api_key:
        return None
    try:
        from policy_api.generation.claude import ClaudeEntailmentJudge
        from policy_api.slice.generate import ClaudeGenerator
    except ImportError:
        return None
    return ModelArms(
        tier="hosted",
        generator=ClaudeGenerator(),
        judge=ClaudeEntailmentJudge(),
        reranker=_local_reranker() or LexicalOverlapReranker(),
    )


def _local_arms() -> ModelArms:
    """Local tier, degrading component-by-component rather than all-or-nothing.

    A host with the NLI weights but no Ollama daemon still gets the real judge with the extractive
    generator, which is strictly better than falling all the way back — the judge is the component
    the grounding gate depends on, so it is the last thing to give up.
    """
    from policy_api.generation.ollama import OllamaGenerator

    generator: Generator = _floor_generator()
    if os.environ.get("OLLAMA_URL") or os.environ.get("OLLAMA_MODEL"):
        generator = OllamaGenerator()
    return ModelArms(
        tier="local",
        generator=generator,
        judge=_local_judge() or LexicalEntailmentJudge(),
        reranker=_local_reranker() or LexicalOverlapReranker(),
    )


def _extractive_arms() -> ModelArms:
    return ModelArms(
        tier="extractive",
        generator=_floor_generator(),
        judge=LexicalEntailmentJudge(),
        reranker=LexicalOverlapReranker(),
    )


@lru_cache(maxsize=1)
def resolve_arms() -> ModelArms:
    """Resolve the serving arms for this process (cached — weights load once)."""
    requested = (os.environ.get("POLICY_AI_TIER") or "").strip().lower()
    if requested == "extractive":
        return _extractive_arms()
    if requested == "hosted":
        hosted = _hosted_arms()
        if hosted is None:
            raise RuntimeError(
                "POLICY_AI_TIER=hosted but no ANTHROPIC_API_KEY is set — refusing to silently "
                "serve a different tier than the one requested"
            )
        return hosted
    if requested == "local":
        return _local_arms()
    if requested:
        raise ValueError(f"unknown POLICY_AI_TIER {requested!r} (extractive|local|hosted)")

    # Unset: prefer the real local judge if its weights are present, else the floor.
    judge = _local_judge()
    if judge is None:
        return _extractive_arms()
    return _local_arms()


__all__ = ["ModelArms", "Tier", "resolve_arms"]
