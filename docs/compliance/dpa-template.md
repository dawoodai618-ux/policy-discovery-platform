# Data Processing Agreement (DPA) — template

> **Internal working template (M3).** Not an executed agreement and not legal advice; the
> final DPA is prepared with counsel before any external tenant onboards (M8). Placeholders
> are in `[BRACKETS]`.

This DPA supplements the master subscription agreement between **[PROVIDER]** ("Processor")
and **[CUSTOMER]** ("Controller") and governs the processing of Customer Personal Data and
Customer Content.

## 1. Roles and scope
The Processor processes Customer Content and Personal Data solely to provide the discovery,
reading, retrieval, and grounded-AI services, on the Controller's documented instructions.

## 2. Nature and purpose of processing
Ingestion, indexing, retrieval, grounded generation (summaries, cited Q&A, quantitative
extraction), and operation of the multi-tenant platform.

## 3. Categories of data
Customer Content (documents the Controller uploads or licenses), user identifiers and
authentication metadata, and usage/metering events. Passage text is processed only where a
resolved entitlement profile permits (`read` / `ai_generate` / `extract`).

## 4. Subprocessors
The Processor engages the subprocessors listed in
[`subprocessor-register.md`](subprocessor-register.md). The Controller is notified of
additions or replacements and may object on reasonable data-protection grounds. Content-
bearing subprocessors are bound to no-training and (where required) zero-retention terms.

## 5. Confidentiality and isolation
Tenant isolation is enforced by two independent layers — mandatory entitlement predicates
and Postgres row-level security (ADR-012/020) — and is verified by a non-bypassable release
gate that doubles as a production canary (ADR-031/033).

## 6. Security measures
Encryption in transit and at rest; sandboxed ingestion of untrusted files (ADR-026);
least-privilege access via the Entitlements service; audit logging; change management via
IaC and non-bypassable CI gates (ADR-031).

## 7. International transfers / residency
For residency-constrained Controllers, content-bearing processing is pinned to the
self-hosted tier and in-region storage (ADR-041); `[SCCs / adequacy mechanism]` apply where
transfers occur.

## 8. Data subject requests and assistance
The Processor assists the Controller in responding to data-subject requests, taking into
account the nature of processing.

## 9. Retention and deletion
Per [`data-retention-and-deletion.md`](data-retention-and-deletion.md); on termination the
Processor deletes or returns Customer Content within `[N]` days, including per-tenant hard
deletion of partitioned private data.

## 10. Audit
The Processor makes available a SOC 2 report and responds to reasonable audit requests,
subject to confidentiality.

## 11. AI-specific terms
No Customer Content is used to train or fine-tune any model (see the no-training commitment).
Users are informed they interact with an AI system and generated artifacts are marked, per
EU AI Act Article 50 (from M8).
