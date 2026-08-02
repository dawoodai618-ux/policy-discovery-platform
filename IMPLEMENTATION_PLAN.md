# Implementation Plan — Build Backlog

> **Status:** Draft for milestone-order approval. Generated 2026-07-31 from
> [`ARCHITECTURE_PLAN.md`](ARCHITECTURE_PLAN.md) and [`plan/decisions/ADR.md`](plan/decisions/ADR.md),
> which remain the **source of truth**. This file sequences *how* we build; it never
> re-decides *what* or *why* — where this plan and an ADR disagree, the ADR wins and this
> file is wrong.
> **Milestones M0–M4 are landed (2026-08-01); M5's machinery is landed (2026-08-02) with its
> enforcing G3 Tier-1 baseline deferred to eval-panel wave-1 (open #10, ADR-055); M6 (reader &
> search UI + accessibility, G4 enforcing) is landed (2026-08-02, ADR-056); M7 (grounded single-doc
> AI = MVP; full L1+L2/L3 gate, extraction, streaming, SoR re-check, answer cache; G3 Tier-2 enforcing
> with its baseline deferred to eval-panel wave-2, open #10, ADR-057) is landed (2026-08-02);
> M8 (SaaS hardening & first external tenants; B4 · Chain D: metering/attribution, cost reconciliation,
> quotas, tenant-upload GA, SCIM, saved-search alerts, Art. 50 disclosures — real logic, managed vendors +
> the SOC 2 Type II window + pen-test as seams, ADR-058) is landed (2026-08-02). M9 (POST-MVP,
> trigger-promoted) is next.**
> This file remains the ordered backlog; done markers below track progress.

---

## How to read this plan

**Milestones (M#) are a build backlog, not the delivery phases.** The architecture's
delivery phases **B0–B5** (ARCHITECTURE_PLAN §11) describe *capability maturity*; the
milestones below describe *build order*, and they deliberately differ in two ways the
skill brief mandates:

- **M0 is the repo skeleton only** — structure, deps, test runner, lint/format, CI, one
  trivial passing test. Nothing else.
- **M1 is a thin end-to-end vertical slice at trivial scale** — a *walking skeleton* that
  proves the whole chain (ingest one paper → embed → store → retrieve → grounded cited
  answer) with **real components**, before any layer is hardened. It is a risk-reduction
  spike, cutting a one-document-deep path through what B1/B2/B3 will later build at scale.

After M1, milestones return to the architecture's dependency order (foundation →
ingestion → retrieval → reader → grounded AI → SaaS → trigger-promoted scale), each
hardening a layer the slice only stubbed.

**The four release gates** (ARCHITECTURE_PLAN §9) are the spine. They are *seeded* as
their subject matter lands and become *non-bypassable* in M3:

| Gate | Asserts | First seeded | Enforced from |
|---|---|---|---|
| **G1 Cross-tenant isolation** | No query/retrieval/cache read returns a foreign tenant's rows | M2 | M3 |
| **G2 Entitlement correctness** | `(identity × plan) ∩ rights` is right, per predicate profile | M2 | M3 |
| **G3 Retrieval + generation evals** | No embedding/fusion/reranker/prompt/model change ships without beating baseline | M3/M5 | M5 (Tier-1), M7 (Tier-2) |
| **G4 Accessibility + assurance** | WCAG 2.2 AA checks pass, ACR current, audit evidence intact | M3 (scaffold) | M6 |

### Two standing constraints that bind every milestone

1. **The M1 walking skeleton is a non-production spike.** It runs single-tenant, on
   **open/shared sample content only** — never tenant-private or licensed content — and is
   **never exposed to an external user**. This keeps it consistent with Chain A (access
   correctness) and Chain E (content residency) even though the isolation foundation does
   not exist until M2. *"Nothing user-facing ships until the gates exist"* (ADR-034) holds:
   M1 ships to nobody.
2. **Every component that touches passage text, a derivative of it, or a prompt must appear
   in the Chain E residency table (ARCHITECTURE_PLAN §4.5) with a named ADR before it ships.**
   A blank cell is a release blocker.

### Open-question dependencies (do not guess — ARCHITECTURE_PLAN §14)

The one critical-path technical question (#10, the labelled eval set) is **resolved**
(ADR-040) but needs **people**: 2–3 practising policy researchers + a librarian, ~6 hours
each. **Recruiting that panel is the single thing to start this week** — it runs in
parallel with M0–M4 and gates the wave-1 bake-off in **M5**. Milestones carry an
explicit ⚠️ where they depend on an unresolved *business* fact; none of those blocks
*architecture*, only *values*:

| Ref | Open question | Working assumption | Blocks |
|---|---|---|---|
| #10 | Eval-set curation (people, not decision) | Domain panel recruited now | **M5** Tier-1 gate, **M7** Tier-2 gate |
| #1 | WIT identity / discipline focus | Peer institution; taxonomy local layer empty | M4 (local tags), M5 (query mix) — cheap, late-binding |
| #2/#8 | Residency regimes / hard-residency tenant | None at MVP; self-host + cell shape-only | M9 (self-host tier, cell) |
| #3 | Existing licensed content | Channel modelled, unpopulated | M4 (licensed adapter), M8 |
| #7/#13 | Plan tiers / price points | Structure fixed, prices unset | M8 (price sheet only — machinery is price-agnostic) |
| #14 | Identity-provider choice | WorkOS-class, behind ADR-021 abstraction | M2 (final vendor pick) |
| #15 | Which tenant needs a dedicated cell | None at launch | M9 (cell provisioning) |

---

## Milestone order (summary)

```
M0  Repo skeleton & CI                         (slice of B0 delivery)
M1  Thin end-to-end vertical slice — spike     (walking skeleton; B1→B3 one doc deep)
M2  Access-correctness foundation              (B0 core · Chain A · seeds G1,G2)
M3  Gate harness + observability + eval scaffold (B0 spine · gates non-bypassable · G4 scaffold)
M4  Production ingestion pipeline              (B1 · Chains C,E)
M5  Retrieval & ranking + filtered-recall      (B2 retrieval · Chain B · G3 Tier-1)   ⚠️ needs eval panel
M6  Reader & search UI + accessibility         (B2 read · Chain B terminal · G4 enforced)
M7  Grounded single-doc AI = MVP               (B3 · full Chain B · G3 Tier-2)         ⚠️ needs eval panel
M8  SaaS hardening & first external tenants     (B4 · Chain D)                          ⚠️ pricing/residency
M9  Synthesis & scale — trigger-promoted        (B5 · POST-MVP, each on a named trigger)
```

Rationale for the order: **risk is retired earliest.** M1 proves the riskiest thing (the
whole grounding chain works at all) before investment. M2–M3 build the two properties that
are *"the product"* and cost 10× if retrofitted — isolation and the gates. Only then does
the corpus (M4) → retrieval quality (M5) → the reader (M6) → the graded AI (M7) stack up,
each on a substrate that already enforces correctness. Revenue-facing SaaS (M8) waits for
internal quality; speculative scale (M9) waits for triggers.

---

## M0 — Repo skeleton & CI  ✅ **Done (2026-08-01)**

> **Status:** Complete. uv workspace (`apps/api`, `apps/ingest`, `packages/schema`, `eval`)
> + pnpm workspace (`apps/web`) scaffolded; one trivial passing test per stack; `ruff`,
> `mypy`, `pytest`, `eslint`, `prettier`, `tsc`, `vitest` all green locally; CI wired in
> `.github/workflows/ci.yml`; `git init` done. Toolchain choice **uv** (not Poetry) recorded
> in CLAUDE.md; Python floor set to **3.12** (`requires-python = ">=3.12"`, runs on the local
> 3.13). CI green-on-PR remains to be observed once a GitHub remote exists.

**Goal:** an empty but fully wired monorepo a team can commit into on day one. No product
code, no architecture — just the substrate that makes every later milestone verifiable.

**Tasks**
- Monorepo layout (see [CLAUDE.md](CLAUDE.md) "Directory layout"): `apps/api` (Python),
  `apps/web` (TypeScript), `apps/ingest` (Python), `packages/` (shared schema/types),
  `eval/`, `infra/`, `docs/`, plus the existing `plan/` and top-level plan docs.
- **Dependency management:** Python 3.12 with **uv** (workspace, locked); TypeScript with
  **pnpm** workspaces. Pin versions; commit lockfiles. *(uv vs. Poetry is the only genuine
  M0 tooling choice — decide and record it in CLAUDE.md.)*
- **Test runners:** `pytest` (Python), `vitest` (TypeScript). One trivial passing test each.
- **Lint/format/typecheck:** `ruff` (lint + format) + `mypy` (Python); `eslint` + `prettier`
  + `tsc --noEmit` (TypeScript).
- **Pre-commit** hooks running the above on staged files.
- **CI (GitHub Actions):** on every PR — install (cached), lint, format-check, typecheck,
  unit tests, for both stacks. Branch protection requires green CI.
- Root `CLAUDE.md`, `README.md`, `.gitignore` (incl. `*.local.*`), `.env.example`.

**Done when**
- `git init` done; CI is green on the trivial tests.
- `uv run pytest`, `pnpm test`, `ruff check`, `mypy`, `tsc`, `eslint` all runnable locally
  and in CI, and all pass.
- CLAUDE.md commands are real (calibrate them against the actual scripts — see `/calibrate`).

**Tests that must pass:** the one trivial unit test per stack; the CI pipeline itself
(lint + format + typecheck + test) green on a PR.

**Realises:** ADR-029 (stack), ADR-031 (IaC/CI shape — gate *wiring* deferred to M3).
**Depends on:** nothing. **Flags:** none.

---

## M1 — Thin end-to-end vertical slice (walking skeleton, spike)  ✅ **Landed (2026-08-01)**

> **Status:** Built. The slice lives in `apps/api/src/policy_api/slice/` (spike; M2/M4 replace
> it) with canonical types + version-stamped interfaces in `packages/schema`. Real named stack
> per **ADR-052**: Postgres+pgvector (metadata + vectors, `infra/docker-compose.yml`), local BGE
> embeddings via `fastembed` (ADR-014 residency arm), real Claude Opus 4.8 generation with
> structured claims via a strict tool schema, deterministic **L1** anchor-validity, and
> regenerate-once-or-abstain. One command: `uv run policy-slice ingest <pdf>` / `ask "<q>"`.
> **Deferred to later milestones (per this section's "omits"):** RRF/BM25 fusion + reranker (M5,
> pass-through now), L2/L3 verification (M7), contextual augmentation/dedup/OCR (M4), multi-tenancy
> (M2). **Verified locally:** 9 deterministic tests green (chunking anchors resolve to source
> spans; **L1 rejects fabricated/partial/uncited anchors**; abstention fires), `ruff` + `mypy`
> clean. The live pgvector-round-trip + real-Claude tests are skip-guarded and run once
> `docker compose -f infra/docker-compose.yml up -d` and `ANTHROPIC_API_KEY` are set — they were
> executed live on **2026-08-01** against **real Postgres 17.6 + pgvector and a real Claude Opus
> 4.8 call**: all **18 tests green**, and a live `ask` returned cited claims that passed L1 and
> resolved to the exact source span (the 45% target) while the unanswerable query **abstained**.
> The build machine had no admin rights (no WSL2/Docker), so real pgvector was reached via a
> **managed cloud Postgres (Supabase) session pooler**, on **open sample content only** per the M1
> constraint; the committed `infra/docker-compose.yml` path is unchanged and works wherever Docker
> is available. Hosted-DB residency for real tenant data is an M2 concern, not M1.

**Goal:** prove the single most important thing before spending on any layer — that
**ingest → embed → store → retrieve → grounded, cited, verified answer** closes end-to-end
with **real components** at trivial scale. Use the `/vertical-slice` skill.

> **This is a spike, not a foundation.** It is single-tenant, open-content-only, not
> externally exposed, and its code is expected to be **hardened or replaced** by M2+. It
> deliberately omits: multi-tenancy, RLS, entitlements, rights, L2/L3 verification, the eval
> gate, contextual augmentation, dedup, OCR/VLM, reranker quality, dedicated stores, and
> scale. It exists to de-risk the chain, not to ship.

**Tasks** (one document deep, real infra via docker-compose: Postgres+pgvector, S3-compatible, Redis)
- **Ingest** one open-access policy PDF: local parser (Docling-class) → hierarchical
  parent/child chunking with immutable anchors at a single `parse_version` (ADR-010) →
  store Passages + anchors in Postgres, blobs/parse artifacts in object store.
- **Embed** each child chunk via **one** hosted embedding model behind a version-stamped
  retrieval interface (ADR-011); store vectors in pgvector.
- **Retrieve:** filtered hybrid (Postgres FTS BM25 + pgvector) → RRF fusion (ADR-013) →
  parent expansion → compute the **supplied-context closure** (ADR-035). Reranker may be a
  pass-through stub this milestone.
- **Generate:** structured claims bound to anchors via the ADR-015 tool schema, on
  **Claude Opus 4.8** (`claude-opus-4-8`) → **L1** deterministic anchor-validity against the
  closure → **emit or abstain** ("insufficient evidence in the available sources").
- **Surface:** a minimal reader or API response where the citation resolves to the exact
  source passage (anchor → highlight/offset).

**Done when**
- One command ingests the sample PDF end-to-end.
- A question returns a **grounded, cited answer** whose citation resolves to the correct
  passage in the source.
- A query with no supporting evidence **abstains** rather than fabricating.

**Tests that must pass**
- End-to-end: ingest sample PDF → ask a known-answerable question → assert a cited answer
  whose anchor resolves to the expected passage span.
- **L1 rejects a fabricated / out-of-closure anchor** (the gate's atomic guarantee).
- Abstention path fires on a deliberately unanswerable query.

**Realises:** ADR-006/009/010/011/013/015/035 (thin cut). **Depends on:** M0.
**Flags:** none — L1 is deterministic, so M1 is **not** blocked on the eval panel.

---

## M2 — Access-correctness foundation (schema · tenancy · RLS · entitlements · identity)  ✅ **Landed (2026-08-01)**

> **Status:** Built. Chain A stands up as a new `apps/api/src/policy_api/access/` package
> (replacing the M1 slice stores per ADR-052's trigger; recorded in **ADR-053**):
> `entitlements.py` is the single authority computing `(identity × plan) ∩ rights` → per-path
> **predicate profiles** (`search|read|ai_generate|extract`) + feature grants + quotas, cached
> with explicit invalidation and stamped into a short-lived `RequestToken` (`token.py`);
> `identity.py` is the ADR-021 abstraction with an in-memory self-host/fallback provider;
> `db.py` is the Postgres **RLS backstop** over a dedicated `access` schema. The shared schema
> (`packages/schema`) gained the `Rights` descriptor, the three control fields denormalised onto
> `Passage`, and the `(parse_version, table_id, row, col)` anchor shape (ADR-012/036/045).
> `billing_tenant_id` is carried distinct from `tenant_scope` (ADR-038). **Verified:** 24
> deterministic **G2** tests (per-profile intersection incl. the readable-but-non-derivable
> `ai_generate` refusal, extract/redistribution, feature gating, caching/expiry) + schema tests
> run always and are green; `ruff` + `mypy` clean. The **G1** RLS suite (4 tests) is skip-guarded
> like M1 and was run **live on 2026-08-01 against real managed Postgres** (`DATABASE_URL`): a
> foreign tenant's rows are empty on every path, and — the load-bearing assertion — **the RLS
> backstop holds with the app-layer predicate deliberately removed** (a bare `SELECT` still
> returns nothing foreign), which required **FORCE RLS + a `SET LOCAL ROLE` into a non-privileged
> role** because the managed connection role is `BYPASSRLS` (ADR-053). **Deferred per plan:**
> physical per-tenant partitioning is shape-only; the managed identity vendor (#14) and plan
> prices/quota values (#7/#13) are unbound; the SoR re-check + revocation lane (ADR-039) and G1/G2
> becoming *non-bypassable* CI gates land in M3.

**Goal:** build the load-bearing substrate the spike skipped — the one place access is
computed and the two independent layers that enforce it. This is Chain A end-to-end, and it
must exist before any real (multi-tenant, rights-bearing) content or user.

**Tasks**
- **Four-level canonical schema** Work→Document→Manifestation→Passage (ADR-006) with the
  rights descriptor `{tenant_scope, license_id, visibility, may_generate_ai_derivative,
  redistribution_allowed}` on Document, and the **controlling fields denormalised** onto
  every Passage/vector/lexical record (ADR-012). Anchor tuple extended with
  `(parse_version, table_id, row, col)` shape (ADR-036/045) even where null.
- **Postgres RLS** as the DB backstop, with server-set session context
  (`SET LOCAL app.tenant_id / app.entitlements`) driven from the authenticated token, never
  client input (ADR-020). Tenant-private data physically **partitioned** (shape).
- **Entitlements service** — the single authority: `(identity × plan) ∩ rights` →
  **per-path predicate profiles** `search | read | ai_generate | extract` + feature grants
  + quotas; cached with explicit invalidation; stamped into a short-lived request token
  (ADR-022/038). `billing_tenant_id` (acting tenant) carried distinctly from `tenant_scope`
  (ADR-038).
- **Identity** integration behind the ADR-021 abstraction (WorkOS-class managed authN;
  Keycloak/Ory fallback shape); tenant-scoped RBAC roles (reader/researcher/librarian/
  tenant-admin/platform-admin), ReBAC-ready.

**Done when**
- A cross-tenant query, retrieval, and DB read all return **nothing** for a foreign tenant.
- The entitlement intersection is correct **per profile** — notably `ai_generate` refuses a
  passage that is *readable* but has `may_generate_ai_derivative = false`.
- Session context is provably set server-side; a client cannot claim another tenant.

**Tests that must pass**
- **G1 cross-tenant isolation suite** (seed): every cross-tenant query/retrieval/read empty.
- **G2 entitlement-correctness suite** (seed): per-profile intersection cases, incl. the
  readable-but-non-derivable `ai_generate` refusal (ADR-038).
- RLS backstop holds with the app-layer predicate deliberately removed.

**Realises:** ADR-006/012/020/021/022/038. **Depends on:** M0.
**Flags:** ⚠️ #14 (final identity-provider vendor — abstraction lets it be a config swap);
#7/#13 (plan/quota *values* — build the machinery, leave prices unset).

---

## M3 — Gate harness + observability + eval scaffold  ✅ **Landed (2026-08-01)**

> **Status:** Built. The operational spine stands up across three places. **(1) Eval harness**
> (`eval/src/policy_eval/`): Tier-1 retrieval metrics (`metrics.py` — nDCG@k/MRR/recall@k) +
> runner (`tier1.py`), Tier-2 generation runner (`tier2.py` — citation-validity,
> abstention-correctness, faithfulness via a `Judge` protocol with a deterministic
> `AnchorOverlapJudge` stub; the real ADR-015 L2 judge is M7), and anchor-only golden loaders
> (`goldens.py`) whose `assert_no_passage_text` makes the **ADR-040 anchors-never-text**
> discipline a *checked* property. A tiny placeholder golden set lives in `eval/goldens/`
> (incl. a deliberate no-answer case); real labels are the M5/M7 domain-panel deliverable.
> **(2) Gate harness** (`gate.py`): `enforce()` raises `GateBlocked` on any block with **no
> override argument** (ADR-031), plus `isolation_gate` (G1), `entitlement_gate` (G2), and
> `eval_gate`/`should_cutover` (G3 = the ADR-011 blue/green eval-gated cutover). **(3)
> AI/RAG observability** (`apps/api/.../observability/trace.py`): a `Tracer` threaded
> (optionally) through `answer_query` emits one `AiRequestTrace` per request — retrieval/rerank
> anchor ids, per-claim L1 outcome, abstention, model+tokens/cost — and **hashes query/claim
> text on capture so no passage text ever reaches the trace** (Chain E / I7, ADR-033/040).
> **CI:** a non-bypassable `gates` job runs `pytest -m "g1 or g2 or g3 or g4"`; the M2 G1/G2
> suites and the new G3/G4 tests are marker-tagged. **Compliance track opened** (`docs/compliance/`,
> ADR-049 B0): SOC 2 control→TSC mapping *started*, subprocessor register, DPA template,
> retention/deletion policy, and no-training commitment. **Verified locally (2026-08-01):** the
> full suite is green (**81 passed**; gates selection **46 passed**), `ruff` + `ruff format` +
> `mypy` clean — including the meta-test that **`enforce` blocks on a seeded G1 leak and a
> seeded G2 over-grant** (against the real access primitives, no override), a **complete
> end-to-end slice trace**, the **no-passage-text-in-traces** assertion, and Tier-1/Tier-2
> runners green on the placeholder goldens. **Design choices recorded (no new ADR — scaffolding
> within ADR-011/019/031/033/040/049):** the gate harness lives in `policy_eval` generic over
> `policy_schema` (so eval stays CI-light and the G1/G2 binding to real profiles happens in the
> `apps/api` meta-test); trace redaction = hash-not-text. **Deferred per plan:** G3 stays a
> *scaffold* until M5 (Tier-1) / M7 (Tier-2) when real labels land; G4 enforcing at M6; Temporal
> blue/green plumbing and OTel infra wiring are M4; the compliance owner is a staffing decision.
> A latent M2 over-broad annotation in `test_rls_isolation.py` (`_database_url`) was narrowed to
> `-> str` to keep `mypy` clean.

**Goal:** turn the separately-declared gates into one **non-bypassable pipeline**, and stand
up the eval + AI-observability scaffolding everything downstream is measured by. This is the
operational spine; per ADR-034 nothing user-facing ships until it exists.

**Tasks**
- **Wire the four gates into CI as hard, non-overridable checks** (ADR-031): G1 isolation +
  G2 entitlement (from M2) block merge; G3 (retrieval/generation eval) and G4
  (accessibility/assurance) enter as **scaffolds** that become enforcing in M5/M7/M6.
- **Eval harness** (ADR-019/040): Tier-1 (retrieval: nDCG@k/MRR/recall@k) and Tier-2
  (generation: citation validity, faithfulness, abstention correctness) runners; golden
  files versioned in-repo; the eval store references **ADR-010 anchors + parse_version,
  never passage text** (ADR-040). Labels arrive with the domain panel (M5/M7).
- **Blue/green cutover** mechanism for index/model versions, eval-gated (ADR-011/031).
- **AI/RAG observability** (Langfuse/Phoenix-class): trace retrieval set → reranked passages
  → structured claims → L1/L2 outcome → abstention → tokens/cost, feeding both the eval
  harness and cost telemetry; OpenTelemetry for infra (ADR-033). **Governed per Chain E:
  traces store anchors/hashes, not passage text (I7 discipline).**
- **Compliance track opens** (ADR-049 B0 part): map existing controls (M2 isolation, ADR-026
  audit, ADR-031 gates) to SOC 2 TSC; stand up the subprocessor register, DPA template,
  retention/deletion policy, and the no-training-on-customer-data commitment.

**Done when**
- An injected isolation or eval failure **blocks the pipeline** with no manual override.
- A slice query emits a complete end-to-end trace.
- The eval harness runs its golden-file mechanism (even against a tiny placeholder set).
- The compliance artifacts exist and the control-to-TSC mapping is started.

**Tests that must pass**
- Meta-test: pipeline **blocks** on a seeded G1/G2 failure.
- Eval-harness smoke test runs Tier-1 + Tier-2 runners green on placeholder goldens.
- Observability trace-shape assertions; a test asserting traces carry **no** passage text.

**Realises:** ADR-011/019/031/033/040/049(B0). **Depends on:** M2.
**Flags:** ⚠️ **#10 — recruit the eval domain panel now**; the harness is real but its
labels (and thus the *enforcing* G3 gate) land in M5/M7.

---

## M4 — Production ingestion pipeline (B1)  ✅ **Landed (2026-08-01)**

> **Status:** Built as a new `apps/ingest/src/policy_ingest/` package (realization recorded in
> **ADR-054**): the staged, rights-first pipeline `acquire → validate/rights-tag → sandboxed tiered
> parse → dedup → chunk → augment → embed/persist`, wired end to end in `pipeline.py:ingest_batch`.
> The load-bearing substrate is a **content-hash-keyed artifact store** (`artifacts.py`): each stage
> memoises on `stage:<source-hash>:<producer-version>`, so identical input is never reprocessed and a
> change re-runs only downstream stages whose input hash changed — the real Temporal-activity
> invariant, with `# activity` seams marked but no live cluster (no Docker/admin here, as in M1/M2).
> **Real logic, seam-only infra:** self-built **open/licensed(unpopulated)/tenant-private adapters**
> (ADR-044); **rights-tag-before-exposure** made structural (the sandbox/parse stage accepts only a
> `ValidatedDocument` and refuses an un-tagged one); the ADR-026 **trust boundary** (size/type limits,
> EICAR AV check, active-content stripping) with the microVM as an infra seam; **tiered parse**
> (ADR-041) local-default + confidence-triggered cloud/VLM escalation under a budget, where
> **private/residency content never escalates** (→ review queue); hand-rolled **MinHash→LSH→Union-Find
> dedup** into Works with a HITL review band (ADR-009); structure-aware **hierarchical chunking** +
> **atomic table Passages** with repeated-header row-group splits and cell anchors (ADR-010/045);
> **contextual augmentation** as a staged, retrieval-only, **never-citable** artifact (ADR-051);
> **embed → persist vectors as durable artifacts** keyed `(passage_id, model, version, dim,
> index_version)` (ADR-037); and **generational anchors** — re-parse → new `parse_version` + old→new
> mapping with an explicit *unresolvable* state (ADR-036). Schema gained `Table`/`TableCell`,
> `Channel`, `AnchorMapping`, `PersistedVector`, and `numeric_density`. **Verified locally
> (2026-08-01):** the six required gate tests + tiered-parse + security + version tests are green (**28
> ingest tests; 108 repo-wide**), `ruff` + `ruff format` + `mypy --strict` clean. The **live** path
> (real pypdf parse + real `fastembed` BGE embedder, both installed here; optional Postgres vector
> round-trip on `DATABASE_URL`) is `@pytest.mark.live`, skip-guarded on optional deps, and **ran green**
> on a real fpdf-built open-content PDF. **Deferred per ADR-054:** the Temporal worker plane, the
> microVM/AV engine, the cloud/VLM parse tiers, and real-Haiku augmentation are marked seams; local
> table *parse* quality (an ADR-045 eval slice) awaits the Docling/cloud tier; the M1 `policy_api.slice`
> stays as the query path until **M5** replaces retrieval, keeping the M3 trace gate green.

**Goal:** replace the M1 one-document spike with the durable, idempotent, rights-first
pipeline at corpus scale — Chains C (evolvability) and E (residency) made real.

**Tasks** (Temporal durable staged pipeline; every stage a content-hash-keyed artifact, ADR-009)
- **Acquire** via self-built adapters for open sources (ADR-044, curated-deep); licensed
  channel modelled but **unpopulated** (#3); tenant-private channel wired (GA deferred to M8).
- **Validate & rights-tag before any full text or derivative is exposed** (ADR-009/012).
- **Sandboxed parse** — AV scan, network-isolated worker, strip active content (ADR-026) —
  then **tiered parse**: local open parser default (Docling-class → Marker fallback),
  confidence-triggered cloud escalation, capped VLM residual under a page-% budget; **private
  / residency-bound content never escalates off the local tier** (ADR-041).
- **Normalize → dedup** MinHash→LSH→Union-Find into Works, with a HITL ambiguous-cluster
  queue (ADR-009).
- **Hierarchical anchored chunking**, incl. **table Passages** (atomic, never split, headers
  preserved, cell anchors) with a `numeric_density` escalation signal (ADR-010/045).
- **Contextual augmentation** as a staged artifact between chunk and embed — situate each
  child chunk; embed **and** lexically index the augmented text; **never citable** (ADR-051).
- **Embed → persist vectors as durable artifacts** (`(passage_id, model, version, dim,
  index_version)`), then index lexical + vector (ADR-011/037).
- **Generational anchors:** a re-parse creates a new `parse_version`, retains the old, and
  writes an old→new mapping (ADR-036).

**Done when**
- The pipeline ingests a batch of open sources idempotently (identical input never
  reprocessed; re-chunk without re-parse; re-embed without re-chunk).
- Tables are chunked atomically with headers; a single cell is citable.
- Rights are attached before exposure; private content stays on the local parse tier.

**Tests that must pass**
- Idempotency + selective re-run (content-hash artifact reuse).
- Dedup clusters a known set of near-duplicates into one Work.
- Table not split mid-grid; headers repeated into row groups; cell anchor resolves.
- Re-parse produces a new generation with a correct old→new mapping (ADR-036).
- **No anchor ever resolves into contextual/generated text** (ADR-051 discipline).
- Rights-tag-before-exposure ordering test.

**Realises:** ADR-009/010/011/026/036/037/041/044/045/051. **Depends on:** M2 (schema/rights),
M3 (Temporal plane, observability, artifact discipline).
**Flags:** ⚠️ #3 (licensed channel unpopulated); #1 (taxonomy spine adopted per ADR-042; local
layer empty until #1 lands).

---

## M5 — Retrieval & ranking + filtered-recall measurement (B2 retrieval)  ⏳ **Machinery landed (2026-08-02); enforcing baseline deferred to eval wave-1**

> **Status:** The retrieval-and-ranking machinery is built as a new
> `apps/api/src/policy_api/retrieval/` package + two eval harnesses, replacing the M1 slice
> retrieval path (realization recorded in **ADR-055**), under the scope the user approved —
> *build the real machinery, defer the real baseline*. **Real and tested now:** the ADR-013
> **four-stage pipeline** (filtered hybrid BM25∥vector → **RRF** k=60 → **per-path cross-encoder
> rerank** → parent expansion to the ADR-035 closure) behind version-stamped
> `EmbeddingModel`/`Reranker`/`LexicalStore`/`FilteredVectorStore` Protocols with deterministic
> local defaults; **predicates-before-fusion made structural** and proven with the load-bearing
> property test (a foreign-tenant passage indexed in both arms *would* return with the predicate
> lifted, yet never reaches a hit list, fusion, the reranker, the closure, or a citation — and
> **parent expansion re-checks the predicate**, a correctness fix this test surfaced); the
> **ADR-050 filtered-recall slice** measuring recall@k per predicate profile incl. a ~1% harsh
> case (recall holds at 1.0); the **pgvector ≥0.8 iterative-scan + partial-index / index-selection
> path** (`retrieval/pgvector.py`), which **ran live on 2026-08-02 against real managed Postgres +
> pgvector ≥ 0.8** — the ≈0.5%-selectivity `ai_generate` predicate still recalled the relevant row,
> no non-derivable/foreign row leaked, and lifting the predicate surfaced the foreign row (proving
> index selection, not rank, excludes it; the live run caught a real `SET LOCAL`-can't-bind bug);
> the **ADR-014/019 bake-off harness** (`policy_eval.bakeoff`) with **contextual augmentation
> (ADR-051) as a bake-off arm**; and the **G3 Tier-1 gate binding** — a regressing retrieval change
> raises `GateBlocked` with no override (meta-tested). **Verified locally (2026-08-02):** full suite
> **130 passed** (108 → +22, incl. the 2 live pgvector tests), gate selection **46 passed**, `ruff`
> + `ruff format` + `mypy --strict` clean. **Deferred to eval-panel wave-1 (open #10) per ADR-055:**
> the *enforcing* G3 Tier-1 **baseline** (judgements are a synthetic anchor-only stand-in), the
> embedding/reranker/contextual **bake-off winner**, and multilingual validation — the gate wiring
> does not change when the 50 labelled queries land, only the numbers do. The hosted Voyage/Cohere
> and BGE self-host arms are version-stamped swaps; the CI embedder is a semantically-meaningful
> bag-of-words default.

**Goal:** the full four-stage retrieval stack, chosen by eval and measured **under
entitlement filters** — the true ceiling on the whole product. Enforcing G3 Tier-1 begins here.

**Tasks**
- **Four-stage ranking:** filtered hybrid (predicates applied **before** fusion) → RRF (k≈60)
  → **cross-encoder rerank** (per-path: on for AI, skippable for facet browse) → parent
  expansion (ADR-013).
- **Embedding + reranker bake-off** decided on the labelled policy query set, not asserted;
  Voyage-4-large-class + Cohere-Rerank-3.5-class as lead candidates, BGE-M3 + BGE-reranker as
  the residency arm (ADR-014). **Contextual retrieval** enters as a bake-off arm, read out on
  the entity/acronym slice (ADR-051).
- **Filtered recall made structural and measured** (ADR-050): pgvector **≥ 0.8 iterative
  index scans** with tuned `max_scan_tuples`; partial indexes / partitioning on `tenant_scope`
  + `visibility` so predicates select an index rather than post-filter; a mandatory Tier-1
  slice measuring **recall@k under each predicate profile** at realistic selectivity incl. a
  ~1–2% case; a **filtered-recall-below-baseline** Qdrant migration trigger, independent of
  vector count.

**Done when**
- Retrieval **beats baseline** on the Tier-1 eval gate (nDCG/MRR/recall@k) — no change ships
  otherwise.
- Filtered recall@k is measured and holds under every predicate profile, incl. the harsh
  selectivity case.
- Predicates provably apply before fusion; content the user can't see is never ranked.

**Tests that must pass**
- **G3 Tier-1 retrieval gate** (now enforcing).
- **Filtered-recall slice** per predicate profile, incl. ~1–2% selectivity (ADR-050).
- Predicates-before-fusion property test.

**Realises:** ADR-013/014/050/051(retrieval read-out). **Depends on:** M4 (indexed corpus),
M3 (eval harness). **Flags:** ⚠️ **#10 — BLOCKED on eval-set wave 1** (50 queries from the
domain panel). Without the labelled set the bake-off cannot run and the Tier-1 gate has no
baseline. This is the milestone the panel recruitment gates.

---

## M6 — Reader & search UI + accessibility (B2 read)  ✅ **Landed (2026-08-02)**

> **Status:** Built as a tested **React component library** in `apps/web` (realization recorded in
> **ADR-056**), replacing the M0 stub. The two conformant reading paths — `AnchorHighlightReader`
> (PDF.js coordinate overlay + **cell-level** highlight) and `AccessibleTextMode` (reflowed, semantic,
> anchors as programmatically navigable landmarks) — sit under one `Reader` and **resolve the same
> ADR-010 anchor id** to the same passage/cell via a single shared resolver (`resolveAnchor` /
> `cellAnchorId`), so neither is a degraded fallback (ADR-025/045/049). A framework-agnostic core
> (`anchor.ts` mirrors the Python `Anchor` byte-for-byte for cell citations; `document.ts`, `facets.ts`,
> `answer.ts`) backs the components. `AnswerPanel` renders verified claims with clickable inline
> citations, **surfaced confidence bands**, and **abstention as a first-class `role="status"` state**
> (ADR-047); `FacetedSearch` filters the two-level taxonomy spine + structural facets (ADR-042) with
> **provenance & rights rendered on every result** (F6); `ProvenanceRights` is the always-visible F6
> panel. **G4 is now enforcing (ADR-049/031):** `a11y.gate.test.tsx` runs **axe-core over the WCAG 2.2
> AA rule set** on all six surfaces in **both** reading paths as a non-bypassable step of the required
> `web` CI job (`pnpm --filter @policy/web test:a11y`). The **ACR/VPAT against WCAG 2.2 AA** is published
> against the shipped reader (`docs/compliance/accessibility-conformance-report.md`). **Verified locally
> (2026-08-02):** the six required-gate + anchor→highlight-both-paths + citation-click + facet/rights
> tests are green (**32 web tests**; Python **130** unaffected), `tsc`, `eslint` (with new
> react/jsx-a11y rules), and `prettier` all clean. **Deferred per ADR-056:** the **PDF.js coordinate
> canvas** raster render and the **Next.js server/app router** are seams (no browser/dev server here) —
> the overlay geometry and highlight state are real, the raster paint is a placeholder; geometry-dependent
> WCAG criteria (focus-not-obscured/target-size on the overlay) and colour contrast are confirmed in
> manual review / the external audit, so the ACR is an **internal working draft** until the canvas ships
> and an audit completes (toward M8). The taxonomy local layer stays empty until open #1.

**Goal:** the surface where the grounding chain becomes **visible and checkable** — and the
two conformant reading paths that make it buyable. Enforcing G4 begins here.

**Tasks**
- **Reader-centric web app** (Next.js): PDF.js coordinate-overlay **anchor-highlight**
  reader; click a citation → scroll-to-highlight the exact passage/cell (ADR-025/045).
- **Accessible text mode** shipped *with* the reader — reflowed, semantically structured,
  ADR-010 anchors exposed as programmatically navigable ARIA landmarks; both paths resolve
  the same anchors, neither is a degraded fallback (ADR-049).
- **Faceted search** over the taxonomy spine (two levels, ADR-042) + structural facets;
  **provenance & rights always visible** (F6).
- **Publish a VPAT/ACR against WCAG 2.2 AA**; automated a11y checks in CI (G4).

**Done when**
- A citation click scroll-highlights the exact passage/cell in **both** reading paths.
- Facets filter correctly; provenance/rights render on every document and result.
- Automated WCAG 2.2 AA checks pass in CI; the ACR is published against the shipped reader.

**Tests that must pass**
- **G4 accessibility gate** (now enforcing): automated WCAG 2.2 AA checks.
- Anchor→highlight resolution (visual overlay + accessible mode resolve the same anchor).
- Facet + rights-visibility UI tests.

**Realises:** ADR-025/042/045/049(B2). **Depends on:** M5 (retrieval to read against), M2
(rights to display). **Flags:** none blocking (taxonomy local layer still empty per #1).

---

## M7 — Grounded single-doc AI = MVP (B3)  ✅ **Landed (2026-08-02)**

> **Status:** Built as a new `apps/api/src/policy_api/generation/` package wiring the full AI serving
> path (realization recorded in **ADR-057**), under the ADR-055 precedent the user approved — *build the
> real machinery, make the gate enforcing, defer the labelled baseline*. **Real and tested now:** the
> **L1+L2/L3 grounding gate** (`verify.py`) — deterministic L1 anchor-validity against the ADR-035
> closure, **L2 entailment** behind a version-stamped `EntailmentJudge` (conservative launch threshold +
> **borderline-band Opus escalation**, ADR-043) and **L3 exact numeric reconciliation** re-reading
> digits·unit·period·basis from source (ADR-046), with regenerate-once-or-abstain; **F14 schema-directed
> extraction** (`extract.py`) — cited `CitedDatum` cells under per-cell L1+L3, abstained cells rendered
> explicitly empty, **unit/basis conflicts flagged not harmonised**, CSV export with a per-row provenance
> column; **claim-by-claim verify-then-emit streaming** (`stream.py`) — sources disclosed first, no
> unverified claim ever rendered or retracted, abstention a rendered state (ADR-047); the **ADR-039 SoR
> re-check** at the generation boundary (`boundary.py`) dropping rights-revoked passages and abstaining if
> that empties the set, + entitlement revalidation for streams/jobs; the **ADR-048 answer cache**
> (`cache.py`) keyed on the resolved predicate profile + billing tenant + version stamps, manifestation-
> tracked for revocation, **no cross-tenant semantic lookup**; map-reduce single-doc summary
> (`summarize.py`) with **structural citation propagation** (reduce may only re-emit carried anchors,
> ADR-017/035); and the **G3 Tier-2 gate binding** — a regressing generation change raises `GateBlocked`
> with no override (meta-tested). `pipeline.answer_query` threads it through the M5 retriever + M3 tracer,
> superseding the M1 `slice.answer_query` for the AI path. The **live Claude defaults** (Haiku L2 judge +
> Opus escalator + Opus extraction emitter, `claude.py`) are `@pytest.mark.live`; a key was present in the
> build environment, so they **ran green against real Claude** (the Haiku judge separated supported from
> unsupported claims; real extraction produced cited, reconcilable cells) — the M1 precedent for "real
> components, verified live when possible". **Verified locally (2026-08-02):** full suite **168 passed**
> (130 → +38, incl. the 3 live tests), gate selection **70 passed** (46 → +24: G3 Tier-2 enforcing + L3
> slice, cache leak cases into G1, SoR revocation into G1), `ruff` + `ruff format` + `mypy --strict`
> clean. **Deferred to eval-panel wave-2 (open #10) per ADR-057:** the *enforcing* G3 Tier-2 **baseline**
> (150 queries + 60 golden answers incl. ~15 no-answer — the CI judge is a lexical-overlap stand-in and
> the goldens synthetic; the gate wiring does not change when they land, only the numbers do) and the
> ADR-043 threshold calibration. **Seams (as M4/M6 scoped theirs):** the SSE/FastAPI transport, the async
> CSV/XLSX export job, the Redis cache backend, and the Temporal revalidation loop — the ordering
> guarantee, cache semantics and revalidation logic are real; the runtime that carries them lands with the
> deploy target. Cross-document synthesis + extraction matrices stay B5 (ADR-016/046).

**Goal:** the MVP boundary — cited summary + Q&A + numeric extraction under the **full**
grounding gate, streamed honestly, internal-tenant first. Enforcing G3 Tier-2 begins here.

**Tasks**
- **Grounded generation** under **L1 + L2** (ADR-015/035): structured claims → L1 anchor
  validity against the closure → **L2 entailment** on the **Haiku tier** default with
  borderline-band Opus escalation (ADR-043). Single-doc summary via hierarchical map-reduce
  with structural citation propagation (ADR-017/035). Query routing single-pass (ADR-016).
- **L3 numeric reconciliation + quantitative extraction (F14, ADR-046):** schema-directed
  (infer shape → confirm → extract); every value a cited datum `{value, unit, period, basis,
  anchor, confidence}`; L3 re-reads digits/unit/period from source and matches **exactly**;
  no silent unit coercion (flag conflicting/unstated basis); CSV/XLSX async export with a
  provenance column per row (ADR-024 jobs).
- **Claim-by-claim streaming after verification** over SSE (ADR-047): source set first
  (<1s), each verified claim as it clears L1+L2/L3 (first verified claim <3s), never shown
  then retracted; abstention is a rendered state.
- **Rights at the boundary** (ADR-039): SoR re-check of controlling fields immediately before
  context enters a prompt; revocation priority lane; entitlement revalidation for async
  jobs/streams that outlive the request token.
- **Answer cache** (ADR-048): keyed on `hash(query, billing_tenant_id, predicate_profile,
  index_version, parse_version, generation_model_version)`; anchor-tracked for revocation; no
  cross-tenant semantic matching.
- **Abstention** conservative at internal launch, two-sided SLI (ADR-043). **Internal
  WIT/LUMS first.**

**Done when**
- Cited answers pass the Tier-2 gate (citation validity, faithfulness, abstention
  correctness, never-retract) and numeric answers pass the exact-match numeric slice.
- Streaming discloses sources first and never renders an unverified claim.
- A rights revocation drops the passage at the generation boundary **and** invalidates any
  cached answer derived from it.

**Tests that must pass**
- **G3 Tier-2 generation gate** (now enforcing): citation-accuracy, faithfulness,
  citation-validity pass-rate, abstention correctness, **claim-never-rendered-before-pass**
  and **never-retract** (ADR-047).
- **L3 numeric exact-match slice** on value + unit + period (ADR-040/046).
- **Cache** cases: key-collision, cache-poisoning, revocation-invalidates-cache (ADR-048),
  wired into G1.
- SoR re-check drops a revoked passage and abstains if that empties the evidence set (ADR-039).

**Realises:** ADR-015/016/017/035/038(extract profile)/039/043/046/047/048.
**Depends on:** M5, M6, M3. **Flags:** ⚠️ **#10 — needs eval-set wave 2 (150 queries) + 60
golden answers incl. ~15 no-answer cases**; without the goldens the Tier-2 gate has no
ground truth. #12 abstention posture is resolved (ADR-043).

---

## M8 — SaaS hardening & first external tenants (B4)  ✅ **Landed (2026-08-02)**

> **Status:** Built as a new `apps/api/src/policy_api/saas/` package wiring the Chain D revenue/
> operability layer on real logic, managed vendors + runtime as seams (realization recorded in
> **ADR-058**). **Real and tested now:** idempotent **metering** (`metering.py`) de-duplicated on an
> idempotency key and **attributed on `billing_tenant_id`, never `tenant_scope`** (ADR-038) — the
> shared-corpus-AI mis-metering bug is a tested-against property; the **cost model + reconciliation**
> (`cost.py`) — routed per-answer cost from version-stamped Opus/Haiku/cache rates, `reconcile()`
> asserting metered price clears routed cost by a **margin multiple** (price-agnostic, #7/#13), and
> per-acting-tenant roll-up so a heavy-AI tenant sits on its own dashboard line; **quotas + rate limits**
> (`quota.py`) as one fail-closed mechanism at two time scales (ADR-023 margin lever + ADR-026 abuse/DoS
> lever) that alerts on breach; **tenant-private upload GA** (`uploads.py`, F8) as a rights-first admission
> step that stamps the upload into the uploader's scope *before* any Passage exists, so the **existing** M2
> mandatory-predicate + RLS layers isolate it (no second isolation path); **SCIM provisioning + tenant-admin**
> (`provisioning.py`) with seat enforcement and immediate idempotent de-provisioning over the ADR-021
> identity abstraction; **saved searches + alerts** (`alerts.py`, F7) matched **through the entitlement
> `search` profile** so a saved query is never a rights bypass; and **EU AI Act Article 50 disclosures**
> (`disclosure.py`) marking every AI answer — **including abstentions** — and CSV/XLSX exports. **Assurance
> (ADR-049 B4):** the SOC 2 Type II observation window is *opened* with evidence-collection wired, the
> external pen-test scope + findings register are stood up, and the mapping/subprocessor register updated
> (`docs/compliance/`). **Verified locally (2026-08-02):** the four required-test areas + F7/SCIM/Art-50 are
> green (**32 new tests**; full suite **200 passed**, gate selection **76 passed** — G1 gains upload
> isolation, G2 gains metering attribution), `ruff` + `ruff format` + `mypy --strict` clean. **Seams (as
> M4–M7 scoped theirs):** the Stripe/Metronome meter (`MeterSink`), the WorkOS SCIM endpoint, the Redis
> rate-limit store, the API gateway, alert delivery, the pen-test engagement and the SOC 2 observation
> clock — the attribution/idempotency/reconciliation/enforcement/provisioning/disclosure *logic* is real;
> the managed dependency is procurement or calendar time. **Deferred per ADR-058:** prices/quotas/seat
> limits stay structural (#7/#13); no hard-residency tenant is assumed (#2/#8 self-host tier + dedicated
> cell stay shape-only, M9); the licensed channel stays unpopulated (#3).

**Goal:** make the correct product *buyable and operable* — billing, SSO/SCIM at scale, full
security posture, and the assurance evidence that clears procurement. Chain D closes here.

**Tasks**
- **Billing metering + quotas** live (ADR-023): idempotent usage events keyed on
  `billing_tenant_id` (ADR-038); per-tenant cost dashboards reconciling spend to the meter
  (ADR-032/033); quotas double as abuse/DoS control at the gateway.
- **SSO/SCIM at scale** + tenant-admin surfaces (ADR-021); **tenant-private upload GA** (F8)
  behind the M2 isolation guarantees; **saved searches / alerts** (F7).
- **Full security posture** (ADR-026) + **first external penetration test**; OWASP-LLM/ASVS
  cadence.
- **Assurance (ADR-049 B4):** SOC 2 Type II observation window complete; EU AI Act Art. 50
  disclosures live (users told they interact with AI; generated artifacts marked).

**Done when**
- Metered price provably reconciles **above** routed per-answer cost with margin; a heavy-AI
  tenant is visible on its own dashboard, not subsidised.
- External tenant onboarded via SSO/SCIM; private upload GA passes isolation gates.
- Pen-test findings resolved; SOC 2 Type II window complete; Art. 50 disclosures live.

**Tests that must pass**
- Metering idempotency + **attribution-correctness** (acting-tenant, not `tenant_scope`).
- **Upload isolation**: private partition + cross-tenant leak suite over tenant uploads.
- Quota/rate-limit enforcement; alert-firing tests.

**Realises:** ADR-021/023/026/032/033/038/049(B4). **Depends on:** M7.
**Flags:** ⚠️ **#7/#13** (billing machinery is price-agnostic and buildable; the **price
sheet** is blocked on the user — the cost model gives the floor: ~$0.04–0.08/answer on Opus,
~$0.01 Haiku/cache, 2–3× markup as bundled credits); ⚠️ **#2/#8** (assumes no hard-residency
tenant — self-host tier and cell stay shape-only, deferred to M9); ⚠️ #3 (licensed content).

---

## M9 — Synthesis & scale — trigger-promoted (B5, POST-MVP)  ⏸️ **Held — no trigger fired (reviewed 2026-08-02)**

> **Status:** In its correct waiting state. Reviewed at MVP-landing (M8 done, 2026-08-02):
> **none of the six items' named triggers has fired** — the corpus is far below the
> ~50–100M-vector / filtered-recall-miss threshold (recall holds at 1.0), there is no facet-load
> or measured scaling/blast-radius signal, no external demand for auto-tagging/graph/self-serve/
> ReBAC, no regulated/hard-residency tenant (#2/#8/#15), and the internal single-doc quality bars
> that gate cross-doc synthesis are still eval-panel-deferred (open #10, ADR-055/057). Per ADR-034,
> the plan-faithful action is to build **nothing** here and keep every item explicitly deferred,
> not half-built. Promotion happens only when a trigger fires (or by a deliberate, ADR-recorded
> re-sequence) — at which point that single item is built behind its own G1–G4 gates.
>
> **Unblocking work done (2026-08-02) — eval-panel enablement (item 1's trigger path).** The
> one M9 unblocker that is engineering-enablement rather than a scale/market trigger is the
> **eval domain panel** (open #10): item 1's *"internal single-doc quality bars met"* trigger
> cannot fire until the labelled set replaces the synthetic G3 baseline. Engineering can't
> recruit the humans or author labels (ADR-040 forbids the latter), but the ingest path is now
> **turnkey**: a **query registry** (`eval/goldens/queries.json` — query text is the user's
> input, not passage text) + a one-command **submission validator** (`policy_eval.curation`,
> `policy-eval-validate`, `validate_wave`) checking referential integrity, the anchor grammar,
> parse-version pinning (ADR-036) and ADR-040 abstention consistency, with wave-completeness
> gates (wave 1 = 50 queries; wave 2 = 150 + 60 goldens incl. ≥15 no-answer). The full
> recruitment + labelling kit is [`docs/eval-panel/curation-protocol.md`](docs/eval-panel/curation-protocol.md).
> **Verified:** 20 new curation tests green (repo-wide **220 passed**), `ruff` + `ruff format`
> + `mypy --strict` clean, `policy-eval-validate` reports the placeholder set well-formed.
> **Remaining to fire item 1's trigger — human/business, not code:** recruit the panel and
> deliver wave 1 (M5 bake-off + Tier-1 baseline) then wave 2 (M7 Tier-2 baseline). **All other
> M9 triggers stay dormant** (scale/facet-load/blast-radius/hard-residency/market demand) — none
> is manufacturable and none has fired.

**Goal:** the deliberately-deferred, higher-risk or higher-scale capabilities. **Nothing here
is built speculatively — each item is promoted only when its named trigger fires** (ADR-034).

**Items, each behind its trigger**
- **Cross-document synthesis + source-conflict UI** (F9, ADR-016/017) and **cross-document
  extraction matrices** (F14 cross-doc, ADR-046) on the agentic path — *trigger:* internal
  single-doc quality bars met. Carries the strictest eval bar; same L1+L2/L3 gate.
- **Full auto-tagging** (F11, ADR-018); **citation/impact graph** (F10); **self-serve billing
  UI**; **ReBAC fine-grained sharing** (F12, ADR-021) — *trigger:* demand + quality bars.
- **Vectors → Qdrant** (ADR-008) — *trigger:* ~50–100M vectors **or** a filtered-recall miss
  (ADR-050), whichever fires first. A bulk load of persisted artifacts, not a re-embed (ADR-037).
- **Lexical → OpenSearch** (ADR-007) — *trigger:* facet load.
- **Monolith → services extraction** (ADR-030) — *trigger:* a measured scaling/ownership/
  blast-radius signal; ingestion and AI workers first; entitlements stays in-process.
- **Self-hosted embed/rerank + identity residency tier; dedicated cell provisioning**
  (ADR-014/020/021/027/028) — *trigger:* a regulated/large or hard-residency tenant.

**Done when:** each promoted item ships behind its own eval/isolation/accessibility gates,
with its trigger recorded; un-promoted items stay explicitly deferred, not half-built.

**Tests that must pass:** per promoted item — its relevant gate (G1–G4) plus a
migration-equivalence test where a store moves (e.g. Qdrant recall parity vs. pgvector
baseline).

**Realises:** ADR-007/008/016/017/018/020/027/028/030/037/046(cross-doc).
**Depends on:** M8. **Flags:** ⚠️ **#2/#8/#15** (residency tier + dedicated cell gated on a
real tenant); every item gated on its named trigger — do not pull forward without one.

---

## Cross-milestone dependency graph

```
M0 ── M1 (spike, parallel de-risk)
  └── M2 ── M3 ── M4 ── M5 ── M6 ── M7 ── M8 ── M9
                    │      │             │
  (eval panel ──────┼──────┴─────────────┘  gates M5 Tier-1 & M7 Tier-2)
   recruited        │
   during M0–M4)    └── M4 needs M2 (schema/rights) + M3 (Temporal/obs)
```

- **M1** runs in parallel off M0 as a spike; it does not block M2.
- **The eval domain panel** (ADR-040, #10) is the one human dependency on the critical path:
  start recruiting in M0, deliver wave 1 before M5, wave 2 + goldens before M7.
- **G3 needs the eval set; G4 needs the reader** — which is why M5 and M6/M7 are where those
  gates turn from scaffold to enforcing.

---

*Generated 2026-07-31 from ARCHITECTURE_PLAN.md (implementation-ready, 51 ADRs) and
plan/decisions/ADR.md. Milestone order is proposed for approval — see the walk-through.*
