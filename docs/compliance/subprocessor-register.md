# Subprocessor register (ADR-049 (a))

Every party that processes **tenant content, licensed content, or a derivative of either**
(passage text, prompts, embeddings, generated claims) is named here. A new component that
touches controlled content is added to this register **and** to the Chain E residency table
(`ARCHITECTURE_PLAN §4.5`) before it ships — a blank cell is a release blocker.

> **Status (M3):** the categories and default vendors are recorded; final vendor selection
> for identity (#14) and the embedding/reranker bake-off winner (ADR-014/019) are still open,
> so those rows name the *class* and the standing residency alternative.

| # | Category | Default vendor (class) | Data it processes | Residency alternative | ADR |
|---|---|---|---|---|---|
| 1 | Generation LLM | **Anthropic — Claude Opus 4.8 / Haiku 4.5** | Prompts: retrieved passage text + query, for `ai_generate`/`extract` only | self-host tier (future) | ADR-019/043 |
| 2 | Embeddings | **Voyage-4-large-class** (bake-off) | Passage + query text → vectors | **BGE-M3 self-hosted** (in trust boundary) | ADR-013/014 |
| 3 | Reranker | **Cohere Rerank 3.5-class** (bake-off) | Query + candidate passage text | **BGE-reranker self-hosted** | ADR-013/014 |
| 4 | Identity (authN) | **WorkOS-class** managed B2B | User identifiers, org/SSO metadata (no passage content) | **Keycloak/Ory self-hosted** | ADR-021 |
| 5 | Billing/metering | **Stripe Billing / Metronome-class** | Usage events keyed on `billing_tenant_id`; quantities/tokens only, **no passage content** (`saas/metering.py` `MeterSink` seam) | — | ADR-023/038 |
| 6 | AI/RAG observability | **Langfuse / Phoenix-class** | Traces — **anchors + hashes only, never passage text** (I7) | self-host in trust boundary | ADR-033/040 |
| 7 | Object store | **S3-compatible** | Blobs, parse artifacts, persisted vectors, contextual artifacts | in-region / dedicated cell | ADR-007/037 |
| 8 | Managed Postgres | **Managed PostgreSQL** | System of record: model, rights, tenancy, anchors | dedicated cell / self-host | ADR-007/020 |

## Standing commitments

- **Zero/low data retention is required of any hosted model subprocessor** (rows 1–3). A
  vendor that cannot commit to no-training-on-customer-data (see
  [`no-training-on-customer-data.md`](no-training-on-customer-data.md)) is not eligible for
  content-bearing rows — this bounds ADR-014/019 model choice.
- **Residency-constrained tenants** route rows 1–4 to the self-hosted alternative; private
  content never leaves the local tier (ADR-041).
- The register is reviewed whenever a subprocessor is added, changed, or removed, and the
  DPA (see [`dpa-template.md`](dpa-template.md)) enumerates the then-current list.
