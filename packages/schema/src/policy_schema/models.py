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

# Acquisition channel a Document entered through (ADR-003/044). The channel is provenance,
# not a rights field — rights are computed on the Document — but it records how the content
# was obtained, which the licensed-vs-open-vs-private handling in the pipeline branches on.
Channel = Literal["open", "licensed", "tenant_private"]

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


def _is_numeric(text: str) -> bool:
    """True if ``text`` reads as a single quantitative token (drives numeric_density)."""
    stripped = text.strip().lstrip("+-").rstrip("%").replace(",", "").replace(" ", "")
    if not stripped:
        return False
    # Allow one decimal point and an optional trailing unit-free number like "5.2".
    try:
        float(stripped)
    except ValueError:
        return False
    return True


@dataclass(frozen=True, slots=True)
class TableCell:
    """One grid cell, retaining its *original* table coordinates (ADR-045).

    Coordinates are original-table indices, not group-local ones, so that a cell's
    identity survives a table being split into row groups: a header cell repeated into
    several row-group Passages keeps the same ``(row, col)`` in every one, and a body
    cell resolves to exactly one original location regardless of which group carries it.
    """

    row: int
    col: int
    text: str
    is_header: bool = False


@dataclass(frozen=True, slots=True)
class Table:
    """A structured cell grid preserved atomically alongside a table Passage (ADR-045).

    ``cells`` may be a *subset* of the original grid (one row group, with its header cells
    repeated in), but every cell keeps its original ``(row, col)`` so a cell anchor
    ``(table_id, row, col)`` resolves deterministically via :meth:`cell`.
    """

    table_id: str
    n_rows: int
    n_cols: int
    cells: tuple[TableCell, ...]

    def cell(self, row: int, col: int) -> str | None:
        """Resolve a cell anchor to its text, or None if this grid does not carry it."""
        for c in self.cells:
            if c.row == row and c.col == col:
                return c.text
        return None

    @property
    def numeric_density(self) -> float:
        """Fraction of *body* (non-header) cells that read as numbers (ADR-045/041)."""
        body = [c for c in self.cells if not c.is_header]
        if not body:
            return 0.0
        return sum(1 for c in body if _is_numeric(c.text)) / len(body)


@dataclass(frozen=True, slots=True)
class Passage:
    """An anchored, addressable span — the citable unit we chunk, embed, highlight.

    The three *controlling* fields are denormalised down from the owning Document
    (ADR-012) so retrieval in the lexical/vector stores — which live outside the
    transactional SoR — can filter on them as mandatory predicates. Defaults are the
    shared-corpus, fully-readable, AI-derivable case (M1's implicit single-tenant world).

    A ``table`` Passage additionally carries its structured ``Table`` grid and a
    ``numeric_density`` signal (ADR-045); both are null/zero for prose passages.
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
    table: Table | None = None
    numeric_density: float = 0.0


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
    channel: Channel = "open"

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
class AnchorMapping:
    """An old→new anchor mapping written at re-parse time (ADR-036).

    ``new_anchor_id is None`` records an *unresolvable* mapping — the honest state when a
    superseded span has no counterpart in the new generation. A dangling citation resolves
    to "refers to a superseded rendition" rather than silently to different text.
    """

    manifestation_id: str
    old_parse_version: int
    new_parse_version: int
    old_anchor_id: str
    new_anchor_id: str | None


@dataclass(frozen=True, slots=True)
class PersistedVector:
    """An embedding stored as a durable artifact, not merely index state (ADR-037).

    Keyed by ``(passage_id, embedding_model, model_version, dim, index_version)`` so an
    index rebuild — DR, a store migration, or a blue/green cutover — is a **bulk load of
    stored vectors**, not a re-inference pass. Only a model/dim change re-invokes the
    embedding provider.
    """

    passage_id: str
    embedding_model: str
    model_version: str
    dim: int
    index_version: int
    vector: tuple[float, ...]

    @property
    def key(self) -> tuple[str, str, str, int, int]:
        return (
            self.passage_id,
            self.embedding_model,
            self.model_version,
            self.dim,
            self.index_version,
        )


@dataclass(frozen=True, slots=True)
class CitedDatum:
    """One extracted numeric value, never a bare number (ADR-046).

    ``value`` is retained as the *source-written string* ("5.2", "1,240", "-3%") so L3 can
    re-read and reconcile the exact digits, sign and scale rather than a lossily-parsed
    float. ``anchor_id`` resolves to a table cell (ADR-045) or a prose char span. ``basis``
    records the stated comparison basis (nominal/real, fiscal-year definition, "% of GDP")
    so incompatible bases are *flagged*, never silently coerced.
    """

    value: str
    anchor_id: str
    unit: str | None = None
    period: str | None = None
    basis: str | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class Claim:
    """A generated assertion bound to the passage anchors that support it (ADR-015).

    A claim is either **prose** (verified by L2 entailment) or **numeric** — carrying one or
    more :class:`CitedDatum` in ``data``, each reconciled exactly by L3 (ADR-046). ``confidence``
    is set by the *grounding gate* once the claim passes, and is the only confidence surfaced to
    the reader — never a retrieval or rerank score, which would be quietly misleading (ADR-047).
    """

    text: str
    citation_anchor_ids: list[str] = field(default_factory=list)
    data: tuple[CitedDatum, ...] = ()
    confidence: float | None = None

    @property
    def is_numeric(self) -> bool:
        """True if the claim carries structured numeric data (the L1+L3 route, ADR-046)."""
        return bool(self.data)


@dataclass(frozen=True, slots=True)
class Answer:
    """The verified result: either supported claims, or an honest abstention (ADR-015)."""

    abstained: bool
    claims: list[Claim] = field(default_factory=list)
    reason: str | None = None

    @staticmethod
    def abstain(reason: str = "insufficient evidence in the available sources") -> Answer:
        return Answer(abstained=True, claims=[], reason=reason)
