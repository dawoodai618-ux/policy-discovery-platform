"""Contextual chunk augmentation — a staged artifact, indexed/embedded, never citable (ADR-051).

Before embedding and lexical indexing, each child chunk is augmented with a short generated
statement situating it in its document. The augmented text is what gets embedded and lexically
indexed (both arms — the lexical half carries most of the published gain), but it is **never
citable**: anchors continue to resolve to the *original* span, and the ADR-035 closure is
computed over original passages. No user-facing citation ever points at generated context.

``ContextGenerator`` is the Haiku-tier seam; ``TemplateContextGenerator`` is the deterministic
local default used in CI (real Haiku runs in the skip-guarded live test, ADR-054).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from policy_schema.models import Passage


@runtime_checkable
class ContextGenerator(Protocol):
    """Generates situating context for a child chunk (ADR-051); version-stamped."""

    name: str
    version: str

    def situate(self, *, child_text: str, parent_text: str, doc_title: str) -> str: ...


class TemplateContextGenerator:
    """Deterministic local default: a templated situating prefix (no model call).

    Faithful to the shape of the ADR-051 artifact — a short context string prepended to the
    child text for retrieval — without a provider call, so CI exercises the non-citable
    discipline deterministically.
    """

    name = "template-context"
    version = "1"

    def situate(self, *, child_text: str, parent_text: str, doc_title: str) -> str:
        head = parent_text.strip().splitlines()[0] if parent_text.strip() else doc_title
        return f"In '{doc_title}', under '{head[:80]}':"


@dataclass(frozen=True, slots=True)
class AugmentedChunk:
    """A child chunk plus its retrieval-only augmented text (ADR-051).

    ``original_text`` and ``anchor_id`` are the citable substrate (resolve to the source span);
    ``augmented_text`` is retrieval material only and must never enter a citation path.
    """

    passage_id: str
    anchor_id: str
    original_text: str
    augmented_text: str
    context: str
    generator_name: str
    generator_version: str


def augment_children(
    children: Sequence[Passage],
    parents_by_id: dict[str, Passage],
    doc_title: str,
    ctxgen: ContextGenerator,
) -> list[AugmentedChunk]:
    """Produce the contextual-retrieval artifact for each child chunk (ADR-051)."""
    out: list[AugmentedChunk] = []
    for child in children:
        parent = parents_by_id.get(child.parent_id or "")
        parent_text = parent.text if parent is not None else ""
        context = ctxgen.situate(
            child_text=child.text, parent_text=parent_text, doc_title=doc_title
        )
        out.append(
            AugmentedChunk(
                passage_id=child.id,
                anchor_id=child.anchor.anchor_id,
                original_text=child.text,
                augmented_text=f"{context} {child.text}",
                context=context,
                generator_name=ctxgen.name,
                generator_version=ctxgen.version,
            )
        )
    return out
