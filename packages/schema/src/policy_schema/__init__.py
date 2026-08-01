"""policy-schema — shared canonical schema + version-stamped component interfaces.

M1 introduces the thin real subset (four-level model, anchors, grounding types, and the
pluggable-component Protocols). M2+ extends these in place rather than replacing them.
"""

from policy_schema.interfaces import (
    EmbeddingModel,
    Generator,
    MetadataStore,
    VectorHit,
    VectorItem,
    VectorStore,
)
from policy_schema.models import (
    SHARED,
    Anchor,
    AnchorMapping,
    Answer,
    Channel,
    Claim,
    Document,
    Manifestation,
    Passage,
    PassageKind,
    PersistedVector,
    Rights,
    Table,
    TableCell,
    TenantScope,
    Visibility,
    Work,
    visibility_rank,
)

__version__ = "0.0.0"

__all__ = [
    "SHARED",
    "Anchor",
    "AnchorMapping",
    "Answer",
    "Channel",
    "Claim",
    "Document",
    "EmbeddingModel",
    "Generator",
    "Manifestation",
    "MetadataStore",
    "Passage",
    "PassageKind",
    "PersistedVector",
    "Rights",
    "Table",
    "TableCell",
    "TenantScope",
    "Visibility",
    "VectorHit",
    "VectorItem",
    "VectorStore",
    "Work",
    "__version__",
    "visibility_rank",
]
