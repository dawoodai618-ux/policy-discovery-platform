"""Content-hash-keyed artifact store — the idempotency substrate (ADR-009/054).

Every ingestion stage writes a durable artifact keyed by ``stage:<source-content-hash>``
plus the producing component's version stamp. Re-running a stage whose key already exists
**reuses** the stored artifact instead of recomputing, and a change in an upstream hash or a
producer version changes only the affected key — so ``re-chunk without re-parse`` and
``re-embed without re-chunk`` fall out of the key scheme, not out of ad-hoc bookkeeping.

This *is* the Temporal-activity invariant (idempotent, resumable, keyed on content); the
in-memory store here is the local default. A real object store (S3) is a drop-in behind the
same shape — serialization to bytes is the only seam (ADR-037/054).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

T = TypeVar("T")


def content_hash_bytes(data: bytes) -> str:
    """SHA-256 of raw bytes — the anchor of the whole artifact chain (ADR-009)."""
    return hashlib.sha256(data).hexdigest()


def content_hash_obj(value: Any) -> str:
    """Stable content hash of a produced artifact via canonical JSON (default=repr)."""
    canonical = json.dumps(value, sort_keys=True, default=repr, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Artifact:
    """A stored stage output: its key and the content hash downstream stages key on."""

    key: str
    content_hash: str


class ArtifactStore(Protocol):
    """Durable, content-hash-keyed store. In-memory local default; S3 is the same shape."""

    def has(self, key: str) -> bool: ...

    def get(self, key: str) -> Any | None: ...

    def content_hash(self, key: str) -> str | None: ...

    def put(self, key: str, value: Any, content_hash: str | None = None) -> Artifact: ...


class InMemoryArtifactStore:
    """Local default ``ArtifactStore`` — holds live objects plus their content hash."""

    def __init__(self) -> None:
        self._values: dict[str, Any] = {}
        self._hashes: dict[str, str] = {}

    def has(self, key: str) -> bool:
        return key in self._values

    def get(self, key: str) -> Any | None:
        return self._values.get(key)

    def content_hash(self, key: str) -> str | None:
        return self._hashes.get(key)

    def put(self, key: str, value: Any, content_hash: str | None = None) -> Artifact:
        digest = content_hash if content_hash is not None else content_hash_obj(value)
        self._values[key] = value
        self._hashes[key] = digest
        return Artifact(key=key, content_hash=digest)


@dataclass
class StageRun:
    """Records, per pipeline run, which stage keys were *computed* vs *reused* (ADR-054).

    Makes the idempotency + selective-re-run done-criterion an observable, testable property.
    """

    computed: list[str]
    reused: list[str]

    def __init__(self) -> None:
        self.computed = []
        self.reused = []


def staged(
    store: ArtifactStore,
    run: StageRun,
    key: str,
    compute: Any,  # Callable[[], T]
) -> Any:
    """Reuse ``key`` if present (record a reuse), else compute + persist (record a compute)."""
    if store.has(key):
        run.reused.append(key)
        return store.get(key)
    value = compute()
    store.put(key, value)
    run.computed.append(key)
    return value
