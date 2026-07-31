"""Canonical corpus model — the four levels plus grounding types (ADR-006/010/015).

M1 uses a thin subset of the full schema. Rights/tenancy fields carry conservative
single-tenant defaults here; the denormalised control fields and RLS land in M2
(ADR-012/020). Types are shared so M2+ extends them rather than rewriting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Visibility = Literal["full_text", "abstract_only", "metadata_only"]
PassageKind = Literal["section", "paragraph"]


@dataclass(frozen=True, slots=True)
class Anchor:
    """An immutable citable location (ADR-010/036).

    Immutable *per parse generation*: the ``parse_version`` is part of the tuple, so a
    re-parse yields a new anchor rather than mutating this one (ADR-036).
    """

    manifestation_id: str
    parse_version: int
    page: int
    char_start: int
    char_end: int
    section_path: str

    @property
    def anchor_id(self) -> str:
        """Stable string form — the citation id, vector-row key, and reader target."""
        return (
            f"{self.manifestation_id}:v{self.parse_version}"
            f":p{self.page}:{self.char_start}-{self.char_end}"
        )


@dataclass(frozen=True, slots=True)
class Passage:
    """An anchored, addressable span — the citable unit we chunk, embed, highlight."""

    id: str
    manifestation_id: str
    parse_version: int
    kind: PassageKind
    text: str
    anchor: Anchor
    parent_id: str | None = None


@dataclass(frozen=True, slots=True)
class Work:
    """The abstract intellectual item — the dedup cluster (ADR-006)."""

    id: str
    title: str


@dataclass(frozen=True, slots=True)
class Document:
    """A concrete version/edition — carries provenance, licence, rights, tenancy."""

    id: str
    work_id: str
    title: str
    source_url: str
    license_id: str = "open-sample"
    visibility: Visibility = "full_text"
    may_generate_ai_derivative: bool = True


@dataclass(frozen=True, slots=True)
class Manifestation:
    """A specific file/rendition; ``content_hash`` gives free file-level dedup."""

    id: str
    document_id: str
    content_hash: str
    media_type: str = "application/pdf"


@dataclass(frozen=True, slots=True)
class Claim:
    """A generated assertion bound to the passage anchors that support it (ADR-015)."""

    text: str
    citation_anchor_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Answer:
    """The verified result: either supported claims, or an honest abstention (ADR-015)."""

    abstained: bool
    claims: list[Claim] = field(default_factory=list)
    reason: str | None = None

    @staticmethod
    def abstain(reason: str = "insufficient evidence in the available sources") -> Answer:
        return Answer(abstained=True, claims=[], reason=reason)
