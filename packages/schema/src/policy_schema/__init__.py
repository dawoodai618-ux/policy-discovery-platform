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
    Anchor,
    Answer,
    Claim,
    Document,
    Manifestation,
    Passage,
    PassageKind,
    Visibility,
    Work,
)

__version__ = "0.0.0"

__all__ = [
    "Anchor",
    "Answer",
    "Claim",
    "Document",
    "EmbeddingModel",
    "Generator",
    "Manifestation",
    "MetadataStore",
    "Passage",
    "PassageKind",
    "Visibility",
    "VectorHit",
    "VectorItem",
    "VectorStore",
    "Work",
    "__version__",
]
