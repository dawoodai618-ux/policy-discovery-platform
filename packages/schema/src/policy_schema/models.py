"""Canonical corpus model — the four levels plus grounding types (ADR-006/010/015).

M1 used a thin single-tenant subset. M2 extends it in place (ADR-012/020/038): a
``Rights`` descriptor on Document, and the three access-*controlling* fields
(``tenant_scope``, ``visibility``, ``may_generate_ai_derivative``) denormalised down onto
every Passage so a retrieval store outside the transactional SoR can never return a
forbidden row. All new fields carry M1-compatible defaults, so existing construction is
unaffected — the slice keeps working while the access foundation is built beside it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Visibility = Literal["full_text", "abstract_only", "metadata_only"]
PassageKind = Literal["section", "paragraph", "sentence", "table"]

# ``tenant_scope`` is either the sentinel SHARED (the pooled shared corpus, visible to
# every tenant subject to plan/rights) or a concrete tenant id (private to one tenant).
TenantScope = str
SHARED: TenantScope = "shared"

# metadata_only < abstract_only < full_text — used to compare a grant against a demand
# (e.g. the ``read`` path demands full_text). Higher rank = more content exposed.
_VISIBILITY_ORDER: dict[Visibility, int] = {
    "metadata_only": 0,
    "abstract_only": 1,
    "full_text": 2,
}


def visibility_rank(visibility: Visibility) -> int:
    """Ordinal rank of a visibility tier; higher exposes more content."""
    return _VISIBILITY_ORDER[visibility]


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
    # Table-cell coordinates (ADR-045). Null for every non-table Passage; the tuple shape
    # exists from M2 so table Passages (M4) slot in without a schema migration (ADR-036).
    table_id: str | None = None
    row: int | None = None
    col: int | None = None

    @property
    def anchor_id(self) -> str:
        """Stable string form — the citation id, vector-row key, and reader target."""
        base = (
            f"{self.manifestation_id}:v{self.parse_version}"
            f":p{self.page}:{self.char_start}-{self.char_end}"
        )
        if self.table_id is not None:
            base += f":t{self.table_id}:r{self.row}:c{self.col}"
        return base


@dataclass(frozen=True, slots=True)
class Passage:
    """An anchored, addressable span — the citable unit we chunk, embed, highlight.

    The three *controlling* fields are denormalised down from the owning Document
    (ADR-012) so retrieval in the lexical/vector stores — which live outside the
    transactional SoR — can filter on them as mandatory predicates. Defaults are the
    shared-corpus, fully-readable, AI-derivable case (M1's implicit single-tenant world).
    """

    id: str
    manifestation_id: str
    parse_version: int
    kind: PassageKind
    text: str
    anchor: Anchor
    parent_id: str | None = None
    tenant_scope: TenantScope = SHARED
    visibility: Visibility = "full_text"
    may_generate_ai_derivative: bool = True


@dataclass(frozen=True, slots=True)
class Work:
    """The abstract intellectual item — the dedup cluster (ADR-006)."""

    id: str
    title: str


@dataclass(frozen=True, slots=True)
class Rights:
    """Per-document rights descriptor (ADR-003/012) — the whole access story of a Document.

    ``tenant_scope`` is SHARED or a concrete tenant id; the other four fields govern *what*
    may be done with the content regardless of who owns it.
    """

    tenant_scope: TenantScope = SHARED
    license_id: str = "open-sample"
    visibility: Visibility = "full_text"
    may_generate_ai_derivative: bool = True
    redistribution_allowed: bool = False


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
    tenant_scope: TenantScope = SHARED
    redistribution_allowed: bool = False

    @property
    def rights(self) -> Rights:
        """The Document's rights as a single descriptor (ADR-012)."""
        return Rights(
            tenant_scope=self.tenant_scope,
            license_id=self.license_id,
            visibility=self.visibility,
            may_generate_ai_derivative=self.may_generate_ai_derivative,
            redistribution_allowed=self.redistribution_allowed,
        )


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
