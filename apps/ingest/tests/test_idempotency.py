"""Gate: idempotent re-run — re-chunk without re-parse, re-embed without re-chunk (ADR-009)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
from policy_ingest.acquire import AcquiredDocument
from policy_ingest.artifacts import InMemoryArtifactStore
from policy_ingest.augment import TemplateContextGenerator
from policy_ingest.embed import DeterministicEmbedder
from policy_ingest.pipeline import Components, ingest_batch
from policy_ingest.security import SandboxedParseRunner


def _components(make_parser: Callable[..., object]) -> Components:
    return Components(
        runner=SandboxedParseRunner(),
        local_parser=make_parser(),  # type: ignore[arg-type]
        ctxgen=TemplateContextGenerator(),
        embedder=DeterministicEmbedder(),
    )


def _acquired() -> list[AcquiredDocument]:
    text = "Fiscal outlook.\n\nThe deficit rose to 5.2% of GDP.\fSecond page of the report body."
    return [
        AcquiredDocument(
            source_url="http://x/report.pdf",
            channel="open",
            raw=text.encode("utf-8"),
            declared_title="report",
        )
    ]


def _kind(keys: list[str], prefix: str) -> list[str]:
    return [k for k in keys if k.startswith(prefix)]


def test_first_run_computes_all_stages(make_parser: Callable[..., object]) -> None:
    store = InMemoryArtifactStore()
    result = ingest_batch(_acquired(), store, _components(make_parser))
    computed = result.run.computed
    # One doc => one each of parse/chunk/augment/embed computed, nothing reused.
    assert _kind(computed, "parse:") and _kind(computed, "chunk:")
    assert _kind(computed, "augment:") and _kind(computed, "embed:")
    assert result.run.reused == []
    assert result.documents  # produced the canonical corpus


def test_identical_input_is_never_reprocessed(make_parser: Callable[..., object]) -> None:
    store = InMemoryArtifactStore()
    comp = _components(make_parser)
    ingest_batch(_acquired(), store, comp)
    second = ingest_batch(_acquired(), store, comp)
    # Everything reused, nothing computed the second time.
    assert second.run.computed == []
    assert _kind(second.run.reused, "parse:")
    assert _kind(second.run.reused, "embed:")


def test_rechunk_without_reparse(
    make_parser: Callable[..., object], monkeypatch: pytest.MonkeyPatch
) -> None:
    store = InMemoryArtifactStore()
    comp = _components(make_parser)
    ingest_batch(_acquired(), store, comp)

    # A chunker change bumps CHUNKER_VERSION -> chunk key changes, parse key does not.
    monkeypatch.setattr("policy_ingest.pipeline.CHUNKER_VERSION", "2")
    rerun = ingest_batch(_acquired(), store, comp)
    assert _kind(rerun.run.reused, "parse:"), "parse must be reused (not re-parsed)"
    assert _kind(rerun.run.computed, "chunk:"), "chunk must recompute under the new version"
    # Content-addressed: because the re-chunk produced byte-identical passages, the downstream
    # augment/embed stages correctly *reuse* rather than re-spend (ADR-009/037). Had the chunk
    # output changed, they would cascade — which is exactly what test_reembed_without_rechunk
    # demonstrates for an isolated downstream change.
    assert _kind(rerun.run.reused, "augment:")
    assert _kind(rerun.run.reused, "embed:")


def test_reembed_without_rechunk(make_parser: Callable[..., object]) -> None:
    store = InMemoryArtifactStore()
    comp = _components(make_parser)
    ingest_batch(_acquired(), store, comp)

    # A new embedding model version -> embed key changes; chunk/augment/parse unchanged.
    new_embedder = DeterministicEmbedder()
    new_embedder.version = "2"
    comp2 = replace(comp, embedder=new_embedder)
    rerun = ingest_batch(_acquired(), store, comp2)
    assert _kind(rerun.run.reused, "parse:")
    assert _kind(rerun.run.reused, "chunk:")
    assert _kind(rerun.run.reused, "augment:")
    assert _kind(rerun.run.computed, "embed:"), "only embed recomputes"
