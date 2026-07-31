"""M1 walking skeleton (ADR-052).

A single-tenant, one-document-deep cut through the whole grounding chain using the real
named stack: ingest a PDF -> paragraph chunk with immutable anchors -> embed (local BGE)
-> store in Postgres+pgvector -> retrieve -> Claude Opus 4.8 structured claims -> L1
anchor-validity gate -> cited answer or honest abstention.

This code is a *spike*: M2 (tenancy/RLS/entitlements) and M4 (durable Temporal pipeline)
replace it rather than extend it.
"""
