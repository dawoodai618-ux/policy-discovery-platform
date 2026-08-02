# Project Status — AI-Powered Policy Paper Discovery Platform

> **Status as of 2 August 2026.** MVP-complete build: nine milestones delivered (M0–M8),
> 220 automated tests passing, four non-bypassable release gates enforced. M9 is post-MVP
> and deliberately held. A visual version of this report is the project's
> [status page](docs/index.html) (also served as the GitHub Pages site once published).

This file is a plain-language summary for reviewers. The authoritative record is
[`ARCHITECTURE_PLAN.md`](ARCHITECTURE_PLAN.md) (what we build), [`plan/decisions/ADR.md`](plan/decisions/ADR.md)
(why — 58 decisions), and [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) (build order).

## In one paragraph

This is a multi-tenant, AI-native platform for discovering policy papers and grey
literature. Its defining property is **trustworthy AI**: every answer the system gives is
broken into individual claims, each bound to a specific passage in a source document, and
**machine-verified before it is ever shown**. Questions the sources cannot answer are
**refused**, not fabricated. The whole platform was built in dependency order so that
correctness and access-control were engineered in from the start rather than bolted on.

## Milestones delivered

| # | Milestone | What it delivers | Status |
|---|---|---|---|
| M0 | Repository skeleton & CI | Monorepo, tooling, tests, continuous integration | ✅ Delivered |
| M1 | End-to-end proof of concept | One paper: ingest → embed → retrieve → grounded cited answer | ✅ Delivered |
| M2 | Access-correctness foundation | Tenant isolation, entitlements, row-level security | ✅ Delivered |
| M3 | Quality gates & observability | Four release gates made non-bypassable; eval harness; AI tracing | ✅ Delivered |
| M4 | Production ingestion pipeline | Durable, rights-first processing: parse, de-dup, chunk, embed | ✅ Delivered |
| M5 | Retrieval & ranking | Four-stage search measured under access filters | ✅ Delivered |
| M6 | Reader & search interface | Anchor-highlight reader + accessible text mode; WCAG 2.2 AA gate | ✅ Delivered |
| M7 | **Grounded single-doc AI — the MVP** | Cited answers under a full verification gate; numeric extraction; honest abstention | ✅ Delivered |
| M8 | SaaS hardening & external tenants | Metering, quotas, uploads, SSO/SCIM, AI-Act disclosures | ✅ Delivered |
| M9 | Synthesis & scale (post-MVP) | Cross-doc synthesis, scale-out, residency — built only on a trigger | ⏸️ Held by design |

## What's in progress / what's next

Two of these are **human or business** steps, not engineering — the code side is ready and
waiting:

1. **Evaluation panel (human).** The system grades its own answer quality against a set of
   real questions labelled by domain experts. That labelled set does not exist yet, so the
   quality gates currently score against a *synthetic placeholder*. Engineering has made
   ingesting the real set turnkey — a query registry and a one-command validator
   (`uv run policy-eval-validate`) now ship — but **3–4 policy researchers/librarians must
   author the labels** (see [`docs/eval-panel/curation-protocol.md`](docs/eval-panel/curation-protocol.md)).
   This is the single highest-leverage next action.
2. **Price sheet (business).** Billing, metering and quotas are built and deliberately
   price-agnostic. The actual prices are a decision to be made, then entered.
3. **Post-MVP features (M9).** Cross-document synthesis and scale-out are intentionally
   deferred; each is built only when a named trigger fires (real scale, real demand, or a
   regulated customer). Nothing here is built speculatively.

## How the quality is proven

- **220 automated tests** pass across the Python and TypeScript stacks.
- **Four release gates** block any change that regresses them: (G1) cross-tenant isolation,
  (G2) entitlement correctness, (G3) retrieval & generation quality, (G4) accessibility &
  assurance. They cannot be manually overridden.
- Strict type-checking (`mypy --strict`) and linting are clean.

## Scope — please read

This repository is a **tested codebase**, not yet a **deployed live application**. All nine
milestones are real, working logic with full test coverage. The surrounding cloud
infrastructure — the running web server, managed database, billing vendor, identity provider
— is integrated through clearly documented interface points ("seams") and is not yet stood
up on live servers. Deploying it is a separate, well-understood step. The GitHub Pages site
published from this repo is a **status page**, not the running product.

## Technology

Python 3.12 · FastAPI · TypeScript · Next.js · React · PostgreSQL + pgvector · Claude
Opus 4.8 & Haiku 4.5 · Temporal · Redis · S3-compatible object store · OpenTelemetry.
