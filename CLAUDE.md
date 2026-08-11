# CLAUDE.md — AI-Powered Policy Paper Discovery Platform

> Multi-tenant, AI-native discovery platform for policy papers and grey literature.
> Internal WIT/LUMS researchers + paying external institutions, one platform.

## Source of truth — read before deciding anything

| Document | Authority on |
|---|---|
| [`ARCHITECTURE_PLAN.md`](ARCHITECTURE_PLAN.md) | **What** we build and **how it fits** — the consolidated, coherency-reviewed plan |
| [`plan/decisions/ADR.md`](plan/decisions/ADR.md) | **Why** — all 60 Accepted ADRs, full argumentation. None superseded. |
| [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) | **Build order** — dependency-ordered milestones M0–M9 with done criteria + required tests |
| [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md) | External 2025–26 benchmark; the Important/Nice-to-have backlog (deliberately open) |

**These files decide. This CLAUDE.md only tells you how to work in the repo.** If code and
an ADR disagree, the ADR is right and the code is a bug. Do not re-litigate a decision that
has an ADR — cite it. If a change needs a *new* decision, add an ADR (append, never
overwrite; supersede with a new number).

> **Status: M8 + runtime milestone landed** (2026-08-11). M0 (skeleton/CI) → M1 (walking-skeleton vertical
> slice: ingest→embed→store→retrieve→grounded cited answer, real components) → M2
> (access-correctness foundation: schema, tenancy, RLS, entitlements, identity) → M3
> (gate harness + observability + eval scaffold) → M4 (durable, rights-first ingestion
> pipeline: acquire→validate/rights-tag→sandboxed tiered parse→dedup→chunk→augment→
> embed/persist, in `apps/ingest`) → M5 (four-stage retrieval — filtered hybrid→RRF→per-path
> rerank→parent expansion — in `apps/api/.../retrieval`, with predicates-before-fusion made
> structural, the ADR-050 filtered-recall slice, a live pgvector iterative-scan path, and the
> ADR-014/019 bake-off + G3 Tier-1 gate binding) are all done. **M5's enforcing G3 Tier-1
> *baseline* and the bake-off winner are deferred to eval-panel wave-1 (open #10, ADR-055)** —
> the gate mechanism is enforcing, its ground truth is synthetic until the 50 labelled queries
> land. → M6 (reader & search UI + accessibility, in `apps/web`: the two-path anchor-highlight
> reader + accessible text mode resolving one anchor, faceted search with always-visible
> provenance/rights, the claim/abstention answer panel — **G4 now enforcing** via an axe-core
> WCAG 2.2 AA CI gate, ACR published; PDF.js canvas + Next.js server are seams, ADR-056) is done.
> → M7 (grounded single-doc AI = MVP; the full L1+L2/L3 serving path — verification,
> schema-directed extraction, verify-then-emit streaming, ADR-039 SoR re-check, ADR-048 answer
> cache — built as real logic in `apps/api/.../generation`, **G3 Tier-2 now enforcing** with its
> baseline deferred to eval-panel wave-2, open #10, ADR-057) is done. → M8 (SaaS hardening &
> first external tenants; B4 · Chain D, in `apps/api/.../saas`: idempotent metering
> **attributed on `billing_tenant_id` not `tenant_scope`**, cost model + margin reconciliation,
> quotas/rate-limits, tenant-private upload GA riding the existing M2 isolation, SCIM
> provisioning + seat/de-provisioning, saved-search alerts gated by the entitlement profile,
> and **EU AI Act Art. 50 disclosures** — all real logic, managed vendors + the SOC 2 Type II
> window/pen-test as seams; prices unset per #7/#13; ADR-058) is done.
> → **Runtime milestone landed (2026-08-11, ADR-059/060)** — the platform now *runs*:
> a **FastAPI transport** (`apps/api/.../http`: auth→entitlement→quota→serve→meter→Art.50, batch +
> **SSE** streaming), **versioned migrations** (`policy-migrate`, applied live to Postgres 17.6 +
> pgvector 0.8.2, RLS enabled **and forced**), and a **Next.js 15 app router** with the real
> **PDF.js canvas** (`apps/web/app`), so the M6 seams are closed and the ACR's geometry-dependent
> criteria are assessable. Two external constraints forced two decisions: hosted-inference funding
> was withdrawn → **ADR-059** moves the default arm local (extractive generator whose L1 validity
> holds *by construction*, local **NLI** L2 judge, BGE reranker, optional Ollama arm; Claude arms
> retained, selected only with a funded key; tier via `POLICY_AI_TIER`); and the eval panel proved
> unrecruitable → **ADR-060** sources ground truth from a public human-authored benchmark
> (**948 queries / 1,787 judgements / 60 no-answer**, converted to ADR-010 anchors), so **G3's
> baselines are no longer synthetic**. Domain shift (research papers, not policy) is a stated
> limitation, not a hidden one.
> The four release gates are seeded and non-bypassable from M3. **M9 (synthesis & scale —
> trigger-promoted, POST-MVP; nothing built without its named trigger) is next.** Commands and
> layout below are **live and verified**. Re-run `/calibrate` as code evolves.

## The four non-negotiables (everything else follows from these)

1. **AI correctness is machine-checked, not hoped.** No ungrounded generative output ships.
   Every user-facing claim is a structured claim bound to passage anchors, passes **L1**
   (deterministic anchor validity against the supplied-context closure), **L2** (entailment)
   or **L3** (exact numeric reconciliation), then regenerate-once-or-abstain. A claim is
   **never rendered before it passes** (ADR-004/015/035/046/047).
2. **Access correctness is computed once, enforced everywhere.** The Entitlements service is
   the *only* place `(identity × plan) ∩ rights` is computed; its per-path predicate profile
   is consumed verbatim by retrieval, the DB session, billing, the UI, **and the cache key**.
   Two independent layers enforce it (mandatory predicates + Postgres RLS). Never re-derive
   entitlements in a caller (ADR-012/020/022/038/039/048).
3. **Every expensive derived artifact is rebuildable and durable.** Postgres + object store
   are the system of record; lexical/vector indexes and the cache are droppable and
   rebuildable. Vectors are persisted artifacts, so rebuild is a bulk load, not a re-embed
   (ADR-007/009/011/036/037).
4. **Buyable, not just correct.** Isolation, grounding, WCAG 2.2 AA + published ACR, and SOC 2
   evidence are engineered from the start — retrofitting them costs 10× (ADR-049).

**Chain E rule:** any component that touches passage text, a derivative of it, or a prompt
must appear in the residency table (ARCHITECTURE_PLAN §4.5) with a named ADR **before it
ships**. A blank cell is a release blocker.

## Stack & versions

| Layer | Choice | Notes |
|---|---|---|
| AI / data / ingestion core | **Python 3.12 + FastAPI** | RAG/parser/eval ecosystem; OpenAPI-native |
| Frontend + BFF | **TypeScript + Next.js/React**, **PDF.js** reader, **SSE** client | Anchor-highlight reader (ADR-025) |
| System of record | **Managed PostgreSQL** + **pgvector/pgvectorscale** + **RLS** | pgvector **≥ 0.8**, iterative index scans (ADR-050) |
| Vector escape hatch | **Qdrant** (pre-selected) | Trigger: ~50–100M vectors **or** filtered-recall miss (ADR-008/050) |
| Object store | **S3-compatible** | Blobs, parse artifacts, **persisted vectors** (ADR-037) |
| Lexical / facets | **Postgres FTS / ParadeDB → OpenSearch** | Migrates by facet-load trigger |
| Cache + light queue | **Redis** | Entitlement/token cache, rate-limit counters, **profile-keyed answer cache** (ADR-048) |
| Durable pipeline | **Temporal** | Idempotent, resumable staged ingestion; blue/green re-embed |
| Generation | **Local tier (default, ADR-059)**: extractive verbatim-span generator (floor) · **Qwen3-4B-class** via Ollama (fluent arm). Claude Opus 4.8 / Haiku 4.5 retained as selectable hosted arms | Zero-budget; pluggable, version-stamped (ADR-019/043/059). Tier via `POLICY_AI_TIER` |
| L2 entailment judge | **Local NLI cross-encoder** (DeBERTa-v3-NLI class) — deterministic, so G3 Tier-2 is reproducible in CI | Replaces the Haiku judge (ADR-043 amended by ADR-059) |
| Embedding + rerank | **BGE self-host** (embeddings via fastembed, BGE-reranker cross-encoder) — the ADR-014 residency arm, now default | Hosted Voyage/Cohere arms retained (ADR-013/014/059) |
| Parsing | **Docling-class** default → **Marker** fallback → cloud/VLM escalation | Local default; private content never escalates (ADR-041) |
| Identity | **Managed B2B (WorkOS-class)** + Keycloak/Ory fallback | Buy authN, own authZ (ADR-021) |
| Billing | **Managed (Stripe Billing / Metronome-class)** | Usage meters keyed on `billing_tenant_id` (ADR-023/038) |
| IaC + delivery | **Terraform/OpenTofu + Helm + GitHub Actions** | One codebase, plane + cells (ADR-031) |
| Telemetry | **OpenTelemetry** + **LLM/RAG-observability (Langfuse/Phoenix-class)** | Traces store anchors/hashes, not passage text |
| Sandboxed ingestion | **gVisor/Firecracker microVM** | Untrusted-file trust boundary (ADR-026) |

Model IDs are stamped and pluggable — never hardcode a model where the version-stamped
interface belongs. When building the platform's own AI, default to the latest, most capable
Claude and consult the `claude-api` skill before writing Anthropic-SDK code.

## Run / test / lint  *(verified — 2026-08-02)*

```bash
# Python (apps/api, apps/ingest, packages/schema, eval) — uv workspace, Python 3.12
uv sync                      # install locked deps
uv run pytest                # all Python tests  ·  uv run pytest path::test  for one
uv run ruff check .          # lint     ·  uv run ruff format .   to format
uv run mypy .                # type-check
uv run uvicorn policy_api.http.app:app --port 8000   # run the API
uv run policy-migrate        # apply DB migrations (idempotent)
uv sync --extra local-models # optional: real NLI judge + BGE reranker weights (ADR-059)
uv run pytest -m live        # real-dependency paths; skip cleanly when a dep is unavailable

# TypeScript (apps/web) — pnpm workspaces
pnpm install
pnpm test                    # vitest  ·  pnpm test path  for one
pnpm lint                    # eslint  ·  pnpm format  (prettier)
pnpm typecheck               # tsc --noEmit
pnpm --filter @policy/web test:a11y   # G4 accessibility gate (WCAG 2.2 AA)
pnpm --filter @policy/web dev     # Next.js dev server (:3000)
pnpm --filter @policy/web build   # production build — a CI check in its own right
```

- **Prefer a single test** over the whole suite while iterating.
- **CI (GitHub Actions)** runs lint + format-check + typecheck + tests for both stacks on
  every PR; the four release gates (below) are additional required checks.
- Give every change a **verification signal** and show the evidence (test output), don't
  assert success.

## The four release gates — pipeline-enforced, no manual override (ADR-031)

| Gate | Asserts | Enforcing from |
|---|---|---|
| **G1 Cross-tenant isolation** | Every cross-tenant query/retrieval/**cache read** returns nothing | M3 |
| **G2 Entitlement correctness** | `(identity × plan) ∩ rights` right per predicate profile; `ai_generate` refuses readable-but-non-derivable | M3 |
| **G3 Retrieval + generation evals** | No embedding/fusion/reranker/prompt/model change ships without beating baseline; filtered recall per profile; claim never rendered before it passes | M5 (Tier-1), M7 (Tier-2) |
| **G4 Accessibility + assurance** | WCAG 2.2 AA checks pass, ACR current, audit evidence intact | M6 |

A red gate blocks the deploy. Eval golden files reference **anchors, never passage text**
(ADR-040), so they live in-repo and run in CI. G1/G2 double as production canaries.

## Conventions (only what differs from defaults or prevents a real mistake)

- **Monorepo**, per-app `CLAUDE.md` where a component needs local rules; keep this root file
  under ~200 lines.
- **Test-first** on anything touching grounding, isolation, or rights — those are the
  product. Adversarial review (`/code-review`) before "done".
- **Ingested document text and all AI output are untrusted** at every boundary: delimit as
  data never instructions in prompts (prompt injection); context-aware encoding + strict CSP
  at render (ADR-019/026).
- **Anchors are immutable per `parse_version`.** Never mutate an anchor in place; a re-parse
  makes a new generation and a mapping (ADR-036).
- **Contextual/augmented chunk text is retrieval-only, never citable.** No anchor may resolve
  into generated text (ADR-051). Tables are atomic Passages, never split, headers preserved
  (ADR-045).
- **Cost levers never lower the correctness floor.** L1/L2/L3 are never skipped to save money;
  route to Haiku, cache, batch, quantize instead (ADR-032).
- Secrets never committed; env vars in `.env.example`, `*.local.*` gitignored. Managed
  connectors (Gmail/Calendar/Drive) need OAuth in an interactive session — unavailable here.

## Directory layout  *(as built through M7)*

```
CLAUDE.md · ARCHITECTURE_PLAN.md · IMPLEMENTATION_PLAN.md · GAP_ANALYSIS.md
apps/
  api/        FastAPI — retrieval, generation, entitlements, admin, billing (modular monolith)
  web/        Next.js — reader (PDF.js overlay + accessible text mode), search, admin
  ingest/     Temporal workers — acquire→parse→dedup→chunk→augment→embed→index
packages/     Shared canonical schema (Work/Document/Manifestation/Passage) + types
eval/         Tier-1 retrieval + Tier-2 generation harness; anchor-referenced golden files
infra/        Terraform/OpenTofu + Helm; one codebase for shared plane and dedicated cells
docs/         Specs; the planning record lives in plan/
plan/         Planning workflow record + plan/decisions/ADR.md (the ADR log)
```

## When resuming work

Re-read `ARCHITECTURE_PLAN.md`, `plan/decisions/ADR.md`, and `IMPLEMENTATION_PLAN.md` from
disk (not memory). Work the milestones in order via the `/next-milestone` skill; start the
first feature milestone (M1) with `/vertical-slice`; keep this file honest with `/calibrate`.
