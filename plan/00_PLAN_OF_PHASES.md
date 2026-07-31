# 00 — Plan of Phases

> The phase breakdown for producing the architecture plan. Each phase has a
> **goal**, the **key questions** it must answer, its **dependencies**, and its
> **expected output file**. Phases run in order; each builds on prior outputs.

## How every phase runs (the mandatory method)

For **each** phase:

1. **Re-read from disk** (not memory): [`00_PROGRESS.md`](00_PROGRESS.md),
   [`00_PROJECT_BRIEF.md`](00_PROJECT_BRIEF.md), this file,
   [`decisions/ADR.md`](decisions/ADR.md), **and every prior phase output.**
2. **Research** the topic thoroughly (best practices, credible sources, trade-offs).
3. **Self-interrogate:** write the hard questions this phase must answer, then
   answer each — arguing ≥2 options and picking the best with explicit reasoning.
   Surface the non-obvious senior-architect questions (10× scale, wrong-citation
   prevention, cross-tenant isolation, cost blow-ups, failure modes).
4. **Record every real decision** in [`decisions/ADR.md`](decisions/ADR.md).
5. **Write the phase output file** — clear, digestible, Mermaid diagrams.
6. **Update** [`00_PROGRESS.md`](00_PROGRESS.md): mark complete + handoff notes.
7. **STOP.** Summarize decisions + open questions for the user; give the exact
   text to paste to continue. Never silently roll into the next phase.

> Guiding principle from our best-practices reference: separate research/planning
> from building, give each phase a verification/consistency check, and keep the
> plan internally consistent as it grows.

---

## Phase 1 — Requirements, users, constraints & landscape

- **Goal:** Establish who we serve, what they need, the constraints we operate
  under, and where this sits in the competitive/academic landscape. This is the
  foundation every later phase reasons against.
- **Key questions:**
  - Who are the concrete user personas (internal researchers, external tenants,
    admins, librarians) and what jobs-to-be-done does each have?
  - What are the functional requirements (search, read, synthesize, collaborate,
    manage subscriptions) and non-functional requirements (latency, accuracy,
    availability, compliance, cost)?
  - What corpus are we dealing with — sources, formats, volume, licensing/rights,
    growth rate? What does 10× look like?
  - What does the competitive landscape (existing policy/academic discovery tools)
    do well and badly, and where do we differentiate?
  - What constraints bind us (budget, team, timeline, data-rights, region/compliance)?
- **Dependencies:** none.
- **Output:** [`01_requirements.md`](01_requirements.md)

## Phase 2 — Data architecture

- **Goal:** Design how policy papers enter, are normalized, stored, modeled, and
  represented for AI (embeddings/vector store).
- **Key questions:**
  - Ingestion: what sources/adapters, what formats (PDF/HTML/scanned), how do we
    parse, OCR, deduplicate, and handle rights/licensing per source?
  - Canonical data model: what *is* a "paper" (metadata, authors, citations,
    versions, full text, chunks)? How do we model tenancy in the schema?
  - Storage: relational vs document vs object store for full text; how do
    chunking and the vector store relate to the source of truth?
  - Embeddings/vector store: which store, dimensionality, index type, per-tenant
    partitioning, re-embedding strategy when models change.
  - Scale: what breaks at 10× corpus size? Cost of storage + embeddings at scale?
- **Dependencies:** P1.
- **Output:** [`02_data.md`](02_data.md)

## Phase 3 — AI/ML architecture

- **Goal:** Design search, RAG, summarization, tagging, and the quality/
  hallucination controls that make outputs trustworthy for researchers.
- **Key questions:**
  - Search: hybrid keyword + vector? Ranking/re-ranking? Faceting?
  - RAG: retrieval → grounding → generation flow; how do we guarantee citations
    point to the *correct* source document and passage?
  - Summarization & synthesis: single-doc and cross-doc; citation-aware snippets.
  - Tagging/classification: taxonomy, auto-tagging, human-in-the-loop.
  - Quality & hallucination controls: grounding checks, evals (nDCG/MRR, golden
    files), guardrails, confidence surfacing, model selection & fallback.
- **Dependencies:** P1, P2.
- **Output:** [`03_ai.md`](03_ai.md)

## Phase 4 — Application & platform

- **Goal:** Design the APIs, frontend, multi-tenancy, auth, subscriptions, and
  security that deliver the product.
- **Key questions:**
  - API design (shape, versioning, contracts) and the frontend architecture for
    a best-in-class research UX.
  - Multi-tenancy model: how is one subscriber's data + usage isolated from
    another's (and from internal WIT/LUMS use)?
  - AuthN/AuthZ: identity (institutional SSO?), roles, per-tenant access control.
  - Subscriptions & billing: plans, entitlements, metering, rate limits.
  - Security & privacy: data protection, tenant isolation guarantees, PII,
    prompt-injection surface from ingested/third-party content.
- **Dependencies:** P1–P3.
- **Output:** [`04_application.md`](04_application.md)

## Phase 5 — Infrastructure, deployment, scalability, stack, cost, roadmap, risks

- **Goal:** Select the tech stack and design how we deploy, scale, and operate —
  with cost model, delivery roadmap, and risk register.
- **Key questions:**
  - Concrete tech-stack selection (with rationale) across all layers.
  - Deployment & environments; cloud/region choices; IaC.
  - Scalability & reliability: scaling search/vector/AI workloads; SLOs.
  - Cost model: unit economics per tenant/query/document; cost at 10×.
  - Roadmap: phased delivery from MVP to full platform.
  - Risk register: top risks + mitigations across data, AI, security, cost.
- **Dependencies:** P1–P4.
- **Output:** [`05_infra_and_stack.md`](05_infra_and_stack.md)

## Phase 6 — Coherency review & consolidated final document

- **Goal:** Review all phases for internal consistency, resolve contradictions,
  and produce one coherent, implementation-ready plan.
- **Key questions:**
  - Do all phases agree (schema ↔ AI ↔ API ↔ infra)? Any contradictions or gaps?
  - Are all ADRs consistent and still valid given later decisions?
  - Is the plan implementation-ready (a team could start Phase 0 of the build)?
- **Dependencies:** P1–P5.
- **Output:** [`../ARCHITECTURE_PLAN.md`](../ARCHITECTURE_PLAN.md)

---

## Note on phasing vs. the build phasing

These six phases plan the **architecture**. The *build* phasing (foundations →
ingestion → search → AI synthesis → SaaS → polish) is a downstream output that
Phase 5's roadmap will define. The two are complementary, not conflicting.
