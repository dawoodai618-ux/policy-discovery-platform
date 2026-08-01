"""Generational anchors — a re-parse makes a new generation and an old→new mapping (ADR-036).

An anchor is immutable within a ``parse_version``. Re-parsing a Manifestation (a better
parser, an OCR/VLM rerun) produces a **new Passage generation**; the prior generation is
retained, not mutated, and a mapping from each old anchor to its best-matching new anchor —
or the honest **unresolvable** state (``new_anchor_id = None``) — is written. Anything holding
an anchor outside the request (exported citations, saved answers, shared links) resolves
through the mapping, so improving the parser never silently corrupts a citation.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.models import AnchorMapping, Passage

from policy_ingest.dedup import minhash, shingles, signature_jaccard


def _key(p: Passage) -> tuple[str, int]:
    return (p.anchor.section_path, p.anchor.page)


def map_generations(
    old_passages: Sequence[Passage],
    new_passages: Sequence[Passage],
    *,
    match_threshold: float = 0.4,
) -> list[AnchorMapping]:
    """Match each old anchor to the most similar new anchor in the same section/page (ADR-036).

    Similarity is MinHash-estimated Jaccard over the passage text; below ``match_threshold``
    (or no candidate in the same section) the old anchor is recorded as *unresolvable*.
    """
    if not old_passages:
        return []
    new_pv = new_passages[0].parse_version if new_passages else old_passages[0].parse_version
    manifestation_id = old_passages[0].manifestation_id

    new_by_key: dict[tuple[str, int], list[Passage]] = {}
    for np in new_passages:
        new_by_key.setdefault(_key(np), []).append(np)
    new_sigs = {np.id: minhash(shingles(np.text)) for np in new_passages}

    mappings: list[AnchorMapping] = []
    for op in old_passages:
        candidates = new_by_key.get(_key(op), [])
        best_id: str | None = None
        best_sim = match_threshold
        op_sig = minhash(shingles(op.text))
        for cand in candidates:
            sim = signature_jaccard(op_sig, new_sigs[cand.id])
            if sim >= best_sim:
                best_sim = sim
                best_id = cand.id
        best_anchor = None
        if best_id is not None:
            best_anchor = next(np.anchor.anchor_id for np in new_passages if np.id == best_id)
        mappings.append(
            AnchorMapping(
                manifestation_id=manifestation_id,
                old_parse_version=op.parse_version,
                new_parse_version=new_pv,
                old_anchor_id=op.anchor.anchor_id,
                new_anchor_id=best_anchor,
            )
        )
    return mappings
