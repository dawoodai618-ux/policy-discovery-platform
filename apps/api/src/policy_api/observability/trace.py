"""The AI-request trace (ADR-033) — anchors and hashes only, never passage text (Chain E).

A :class:`Tracer` is threaded (optionally) through the generation pipeline and records one
:class:`AiRequestTrace` per request. The load-bearing discipline is that **text is hashed
at the moment it is handed in and discarded** — the query and each claim become a SHA-256,
so no controlled passage text (or a derivative of it) can ever come to rest in the
telemetry backend. Anchor ids are identifiers, not content, so they are recorded verbatim.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import asdict, dataclass


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ClaimTrace:
    """One generated claim, reduced to a hash + its cited anchors + its L1 outcome."""

    text_sha256: str
    cited_anchor_ids: tuple[str, ...]
    l1_passed: bool


@dataclass(frozen=True, slots=True)
class AiRequestTrace:
    """The full span of one AI request — safe to ship to a telemetry backend."""

    query_sha256: str
    retrieval_anchor_ids: tuple[str, ...]
    reranked_anchor_ids: tuple[str, ...]
    claims: tuple[ClaimTrace, ...]
    abstained: bool
    model_name: str
    model_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class Tracer:
    """Collects the spans of one AI request, hashing text on the way in."""

    def __init__(self) -> None:
        self._query_sha256: str = _sha256("")
        self._retrieval: tuple[str, ...] = ()
        self._reranked: tuple[str, ...] = ()
        self._claims: list[ClaimTrace] = []
        self._abstained: bool = False
        self._model_name: str = ""
        self._model_version: str = ""
        self._input_tokens: int = 0
        self._output_tokens: int = 0
        self._cost_usd: float = 0.0

    def record_query(self, query: str) -> None:
        self._query_sha256 = _sha256(query)

    def record_retrieval(self, anchor_ids: Sequence[str]) -> None:
        self._retrieval = tuple(anchor_ids)

    def record_rerank(self, anchor_ids: Sequence[str]) -> None:
        self._reranked = tuple(anchor_ids)

    def record_claim(self, text: str, cited_anchor_ids: Sequence[str], l1_passed: bool) -> None:
        self._claims.append(
            ClaimTrace(
                text_sha256=_sha256(text),
                cited_anchor_ids=tuple(cited_anchor_ids),
                l1_passed=l1_passed,
            )
        )

    def record_abstain(self) -> None:
        self._abstained = True

    def record_generation(
        self,
        model_name: str,
        model_version: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        self._model_name = model_name
        self._model_version = model_version
        self._input_tokens = input_tokens
        self._output_tokens = output_tokens
        self._cost_usd = cost_usd

    def build(self) -> AiRequestTrace:
        return AiRequestTrace(
            query_sha256=self._query_sha256,
            retrieval_anchor_ids=self._retrieval,
            reranked_anchor_ids=self._reranked,
            claims=tuple(self._claims),
            abstained=self._abstained,
            model_name=self._model_name,
            model_version=self._model_version,
            input_tokens=self._input_tokens,
            output_tokens=self._output_tokens,
            cost_usd=self._cost_usd,
        )


__all__ = ["AiRequestTrace", "ClaimTrace", "Tracer"]
