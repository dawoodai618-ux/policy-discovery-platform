# Per-tenant data retention and deletion policy (ADR-049 (a))

> **Internal working policy (M3).** Retention windows in `[BRACKETS]` are placeholders to be
> confirmed with the compliance owner and per contract.

## Principles

1. **Rebuildable ≠ retained.** Only the system of record (Postgres) and the object store hold
   authoritative data; lexical/vector indexes, the answer cache, and traces are derived and
   rebuildable (ADR-007), so deletion targets the SoR + object store and lets derived stores
   follow by rebuild/invalidation.
2. **Isolation makes deletion structural.** Tenant-private data is physically partitioned per
   tenant (ADR-020), so per-tenant hard deletion is a partition drop, not a filtered sweep.
3. **Anchors, not text, in eval and telemetry** (ADR-040/033) — the labelled eval set and the
   observability traces carry no passage text, so they need no content-deletion path.

## Data classes and retention

| Data class | Store | Default retention | Deletion mechanism |
|---|---|---|---|
| Tenant-private documents + derivatives | Postgres partition + object store | Life of subscription + `[30]` days | Partition drop + object-store purge by content hash |
| Shared-corpus documents | Postgres + object store | Corpus lifecycle (not tenant-scoped) | Editorial/rights-driven removal |
| Vectors / lexical index | Derived stores | Follows source | Rebuild after source deletion |
| **Answer cache** | Redis | `[TTL]`; anchor-tracked | Revocation lane invalidates entries derived from a removed passage (ADR-048) |
| AI/RAG traces | Observability backend | `[90]` days | Retention policy expiry (anchors/hashes only) |
| Audit log | Audit store | `[1 year]` / per policy | Retention policy expiry (ADR-026/033) |
| Usage/metering events | Billing | Per financial-records requirement | Provider retention |
| Identity/auth metadata | Identity provider | Life of account | SCIM deprovision + provider deletion |

## Tenant offboarding

On termination or a verified deletion request:
1. Revoke entitlements (invalidate cached decisions) and the answer-cache entries anchored to
   the tenant's passages (ADR-039/048).
2. Drop the tenant's private partitions (documents, passages, vectors) and purge its object-
   store blobs by content hash.
3. Rebuild/prune affected derived indexes.
4. Confirm completion within `[N]` days and record it in the audit log.

Deletion of shared-corpus content the tenant did not own is out of scope of a tenant request.
