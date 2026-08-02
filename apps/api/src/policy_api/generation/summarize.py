"""Single-doc summary = hierarchical map-reduce with structural citation propagation (ADR-017/035).

Long policy PDFs routinely exceed a context window, so a single lossy mega-prompt is the wrong tool.
Instead: **map** — summarise each section over its own passages, each output claim carrying passage
citations; **reduce** — compose the section summaries into the whole-document summary. The load-
bearing rule from ADR-035 is that the reduce step's *input is generated summary text, not passages*,
so citations must be **carried as structured data** and the reduce step **may only re-emit anchors
carried up from the map step — it never mints new ones**. That is enforced here structurally: the
reduce generation is constrained to the carried-anchor set and re-verified by L1 against it, so a
reduce claim citing anything outside what the map step actually grounded is dropped, not shipped.

Every claim, map and reduce, still passes the same L1+L2 gate (``verify``) as any other answer.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from policy_schema.interfaces import EntailmentJudge, Generator
from policy_schema.models import Answer, Claim

from policy_api.generation.verify import verify

_SUMMARY_QUERY = "Summarise this document section, citing the passages you use."


@dataclass(frozen=True, slots=True)
class Section:
    """One section handed to the map step: its rendered context and the anchors it may cite."""

    section_id: str
    context_text: str
    allowed_anchor_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MapResult:
    """A section's verified summary claims and the anchors they grounded (the carried set)."""

    section_id: str
    claims: tuple[Claim, ...]

    @property
    def carried_anchor_ids(self) -> frozenset[str]:
        return frozenset(a for c in self.claims for a in c.citation_anchor_ids)


def map_section(
    section: Section,
    *,
    generator: Generator,
    closure_text_by_anchor: Mapping[str, str],
    judge: EntailmentJudge | None = None,
) -> MapResult:
    """Summarise one section; only its verified, grounded claims are carried upward."""
    claims = generator.generate(_SUMMARY_QUERY, section.context_text, section.allowed_anchor_ids)
    answer, _ = verify(
        claims,
        closure_text_by_anchor=closure_text_by_anchor,
        allowed_anchor_ids=section.allowed_anchor_ids,
        judge=judge,
    )
    return MapResult(section_id=section.section_id, claims=tuple(answer.claims))


def _render_reduce_context(results: Sequence[MapResult]) -> str:
    """Compose the reduce input from {section summary, carried anchors} pairs (ADR-035)."""
    blocks: list[str] = []
    for result in results:
        for claim in result.claims:
            cites = " ".join(f"[{a}]" for a in claim.citation_anchor_ids)
            blocks.append(f"{claim.text} {cites}")
    return "\n".join(blocks)


def map_reduce_summary(
    sections: Sequence[Section],
    *,
    generator: Generator,
    closure_text_by_anchor: Mapping[str, str],
    judge: EntailmentJudge | None = None,
) -> Answer:
    """Map each section, then reduce; the reduce step may only re-emit carried anchors (ADR-035)."""
    map_results = [
        map_section(
            section,
            generator=generator,
            closure_text_by_anchor=closure_text_by_anchor,
            judge=judge,
        )
        for section in sections
    ]
    carried: frozenset[str] = frozenset()
    for result in map_results:
        carried |= result.carried_anchor_ids
    if not carried:
        return Answer.abstain()

    reduce_context = _render_reduce_context(map_results)
    reduce_claims = generator.generate(
        "Compose a single-document summary from these section summaries.",
        reduce_context,
        sorted(carried),
    )
    # Structural propagation: the reduce step is constrained to the carried set and re-verified by
    # L1 against it, so it cannot introduce (mint) an anchor the map step did not ground.
    reduce_answer, _ = verify(
        reduce_claims,
        closure_text_by_anchor=closure_text_by_anchor,
        allowed_anchor_ids=sorted(carried),
        judge=judge,
    )
    return reduce_answer


__all__ = ["MapResult", "Section", "map_reduce_summary", "map_section"]
