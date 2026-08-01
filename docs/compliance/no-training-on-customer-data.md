# No-training-on-customer-data commitment (ADR-049 (a))

> **Internal working statement (M3).** The customer-facing wording is finalised with counsel
> before external onboarding (M8); the technical posture below is in force now.

## Commitment

Customer Content — tenant-private documents, licensed content, and any derivative of either
(passage text, prompts, embeddings, generated claims, extracted data) — is **never used to
train, fine-tune, or otherwise improve any model**, whether our own or a subprocessor's.

## How the architecture backs the commitment

- **Bounded subprocessors.** Only the subprocessors in
  [`subprocessor-register.md`](subprocessor-register.md) ever receive controlled content, and
  content-bearing model vendors (generation, embedding, reranker) must contractually commit to
  **no-training and, where required, zero data retention**. A vendor that cannot is ineligible
  for a content-bearing role — this is a stated bound on ADR-014/019 model selection.
- **Residency escape hatch.** Residency-constrained tenants route generation, embedding, and
  reranking to the **self-hosted tier inside our trust boundary** (BGE-M3 / BGE-reranker,
  self-hosted Claude-alternative path), so their content reaches no third party at all
  (ADR-014/041).
- **Telemetry cannot leak training data.** AI/RAG traces store **anchors and hashes, never
  passage text** (ADR-033/040 / Chain E I7), enforced by a test, so the observability backend
  is not a back door to a training corpus.
- **Eval set is anchor-only and shared-corpus-only.** The labelled eval corpus references
  passages by anchor and is drawn from shared content, never tenant-private content (ADR-040).

## Scope

This commitment covers all tenant and licensed content. Aggregate, fully de-identified
*operational* metrics (latency, cost, abstention rate) that contain no Customer Content may be
used to operate and improve the service.
