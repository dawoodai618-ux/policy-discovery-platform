"""policy-ingest — the durable, staged, rights-first ingestion pipeline (M4, ADR-009/054).

``acquire → validate/rights-tag → sandboxed tiered parse → dedup → chunk → augment →
embed/persist``, every stage a content-hash-keyed artifact so re-runs are selective and
idempotent. Heavy/external tiers (cloud/VLM parse, the microVM sandbox, the Haiku
augmentation model, the hosted embedder) are version-stamped seams with local defaults.
"""

from policy_ingest.acquire import (
    AcquiredDocument,
    LicensedAdapter,
    OpenSourceAdapter,
    OpenSourceItem,
    SourceAdapter,
    TenantPrivateAdapter,
)
from policy_ingest.anchors import map_generations
from policy_ingest.artifacts import (
    Artifact,
    ArtifactStore,
    InMemoryArtifactStore,
    StageRun,
    content_hash_bytes,
    staged,
)
from policy_ingest.augment import (
    AugmentedChunk,
    ContextGenerator,
    TemplateContextGenerator,
    augment_children,
)
from policy_ingest.chunk import chunk_document, chunk_table
from policy_ingest.dedup import DedupResult, cluster_works, minhash, shingles
from policy_ingest.embed import DeterministicEmbedder, embed_and_persist
from policy_ingest.parse import (
    LocalParser,
    ParsedDocument,
    Parser,
    tiered_parse,
)
from policy_ingest.pipeline import (
    CHUNKER_VERSION,
    BatchResult,
    Components,
    DocumentIngest,
    ingest_batch,
)
from policy_ingest.review_queue import ReviewItem, ReviewQueue
from policy_ingest.security import (
    MalwareDetected,
    SandboxedParseRunner,
    SanitizedFile,
    UnsafeFile,
    av_scan,
    enforce_limits,
    strip_active_content,
)
from policy_ingest.validate import ValidatedDocument, validate_and_tag

__version__ = "0.4.0"

__all__ = [
    "CHUNKER_VERSION",
    "AcquiredDocument",
    "Artifact",
    "ArtifactStore",
    "AugmentedChunk",
    "BatchResult",
    "Components",
    "ContextGenerator",
    "DedupResult",
    "DeterministicEmbedder",
    "DocumentIngest",
    "InMemoryArtifactStore",
    "LicensedAdapter",
    "LocalParser",
    "MalwareDetected",
    "OpenSourceAdapter",
    "OpenSourceItem",
    "ParsedDocument",
    "Parser",
    "ReviewItem",
    "ReviewQueue",
    "SandboxedParseRunner",
    "SanitizedFile",
    "SourceAdapter",
    "StageRun",
    "TemplateContextGenerator",
    "TenantPrivateAdapter",
    "UnsafeFile",
    "ValidatedDocument",
    "__version__",
    "augment_children",
    "av_scan",
    "chunk_document",
    "chunk_table",
    "cluster_works",
    "content_hash_bytes",
    "embed_and_persist",
    "enforce_limits",
    "ingest_batch",
    "map_generations",
    "minhash",
    "shingles",
    "staged",
    "strip_active_content",
    "tiered_parse",
    "validate_and_tag",
]
