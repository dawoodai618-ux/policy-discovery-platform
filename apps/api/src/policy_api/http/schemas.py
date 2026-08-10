"""Wire shapes for the API.

Two properties are deliberate rather than incidental:

* **No request model carries a tenant, a scope, or a predicate.** Access is derived from the
  authenticated session in ``deps.py`` (ADR-020/022). Omitting the field is stronger than
  validating it away, because there is then no version of the request that even expresses the
  attack.
* **Every AI response carries its Article 50 disclosure and its abstention state**, including when
  the answer is an abstention. An abstention is a rendered state, not an empty payload (ADR-047),
  and an un-marked AI artifact is a compliance defect (ADR-058 / EU AI Act Art. 50).

Claims arrive here already verified — the transport cannot render an unverified claim because it
never receives one (ADR-004/047).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=10, ge=1, le=50)


class CitedDatumOut(BaseModel):
    value: str
    unit: str | None = None
    period: str | None = None
    basis: str | None = None
    anchor_id: str


class ClaimOut(BaseModel):
    text: str
    citation_anchor_ids: list[str]
    confidence: float | None = None
    data: list[CitedDatumOut] = Field(default_factory=list)


class AnswerOut(BaseModel):
    """A verified answer or an honest abstention — never anything in between."""

    abstained: bool
    reason: str | None = None
    claims: list[ClaimOut] = Field(default_factory=list)
    # ADR-058: users are told they are interacting with AI, and artifacts are marked.
    ai_disclosure: str
    model_stamp: str
    cache_hit: bool = False
    # Anchors dropped by the ADR-039 source-of-record re-check, surfaced for auditability.
    rights_dropped_anchor_ids: list[str] = Field(default_factory=list)


class PassageOut(BaseModel):
    id: str
    anchor_id: str
    text: str
    kind: str
    parse_version: int
    manifestation_id: str


class SearchResultOut(BaseModel):
    passages: list[PassageOut]
    # F6: provenance and rights travel with every result, never as a separate lookup.
    total: int


class HealthOut(BaseModel):
    status: str
    ai_tier: str
    model_stamp: str


__all__ = [
    "AnswerOut",
    "AskRequest",
    "CitedDatumOut",
    "ClaimOut",
    "HealthOut",
    "PassageOut",
    "SearchRequest",
    "SearchResultOut",
]
