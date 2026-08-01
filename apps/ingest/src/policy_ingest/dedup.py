"""Near-duplicate detection: MinHash → LSH → Union-Find clustering into Works (ADR-009).

Grey literature has no stable identifiers, so the "same report" appears at many URLs and in
many renditions. This clusters those into one **Work** without a stable id. Pairs whose
estimated Jaccard similarity lands in a configurable grey band are *ambiguous* and route to a
HITL review queue rather than auto-merging — a wrong merge destroys provenance.

Hand-rolled and deterministic (no heavy dependency), which keeps it CI-light and testable.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

_TOKEN = re.compile(r"\w+")
_MERSENNE = (1 << 61) - 1


def shingles(text: str, k: int = 3) -> set[str]:
    """Word-level k-shingles — the set MinHash estimates Jaccard over."""
    tokens = _TOKEN.findall(text.lower())
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def _hash(value: str, seed: int) -> int:
    digest = hashlib.blake2b(
        value.encode("utf-8"), digest_size=8, salt=seed.to_bytes(2, "big")
    ).digest()
    return int.from_bytes(digest, "big") % _MERSENNE


def minhash(shingle_set: set[str], num_perm: int = 64) -> tuple[int, ...]:
    """A MinHash signature: the per-permutation minimum shingle hash."""
    if not shingle_set:
        return tuple(0 for _ in range(num_perm))
    return tuple(min(_hash(s, seed) for s in shingle_set) for seed in range(num_perm))


def signature_jaccard(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """Estimated Jaccard = fraction of signature slots that agree."""
    if not a or not b:
        return 0.0
    agree = sum(1 for x, y in zip(a, b, strict=True) if x == y)
    return agree / len(a)


def _lsh_candidates(
    signatures: dict[str, tuple[int, ...]], bands: int, rows: int
) -> set[frozenset[str]]:
    """LSH banding: docs sharing any band-bucket are candidate near-duplicate pairs."""
    buckets: dict[tuple[int, tuple[int, ...]], list[str]] = {}
    for doc_id, sig in signatures.items():
        for b in range(bands):
            band = tuple(sig[b * rows : (b + 1) * rows])
            buckets.setdefault((b, band), []).append(doc_id)
    candidates: set[frozenset[str]] = set()
    for members in buckets.values():
        if len(members) < 2:
            continue
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                candidates.add(frozenset((members[i], members[j])))
    return candidates


@dataclass
class _UnionFind:
    parent: dict[str, str] = field(default_factory=dict)

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


@dataclass(frozen=True, slots=True)
class DedupResult:
    works: dict[str, list[str]]  # work_id -> member document ids
    review: list[tuple[str, str]]  # ambiguous pairs routed to HITL


def cluster_works(
    docs: list[tuple[str, str]],
    *,
    num_perm: int = 64,
    bands: int = 16,
    merge_threshold: float = 0.8,
    review_low: float = 0.5,
    work_id_prefix: str = "work",
) -> DedupResult:
    """Cluster (doc_id, text) pairs into Works; ambiguous pairs go to review (ADR-009).

    ``bands`` must divide ``num_perm``; a pair estimated ≥ ``merge_threshold`` merges, a pair
    in ``[review_low, merge_threshold)`` is ambiguous, below ``review_low`` is distinct.
    """
    rows = num_perm // bands
    signatures = {doc_id: minhash(shingles(text), num_perm) for doc_id, text in docs}
    uf = _UnionFind()
    for doc_id, _ in docs:
        uf.find(doc_id)  # singletons still form a Work

    review: list[tuple[str, str]] = []
    for pair in sorted(_lsh_candidates(signatures, bands, rows), key=sorted):
        a, b = sorted(pair)
        sim = signature_jaccard(signatures[a], signatures[b])
        if sim >= merge_threshold:
            uf.union(a, b)
        elif sim >= review_low:
            review.append((a, b))

    clusters: dict[str, list[str]] = {}
    for doc_id, _ in docs:
        clusters.setdefault(uf.find(doc_id), []).append(doc_id)

    works: dict[str, list[str]] = {}
    for i, (_root, members) in enumerate(sorted(clusters.items())):
        works[f"{work_id_prefix}-{i}"] = sorted(members)
    return DedupResult(works=works, review=review)
