# 00 — Progress Tracker

> **Shared memory across sessions.** Read this first every session. It records
> the status of each phase and — critically — the **handoff notes** each phase
> leaves for the next. Status values: `Not started` · `In progress` · `Complete`.

Last updated: 2026-07-21 — **Phase 6 complete (coherency review → ADR-035…039), then an open-question
resolution pass (→ ADR-040…044), then a feature addition: quantitative extraction / F14 (→ ADR-045…046).
[`../ARCHITECTURE_PLAN.md`](../ARCHITECTURE_PLAN.md) is written and current — 46 ADRs, all Accepted, none superseded.
ALL PHASES COMPLETE — the planning workflow is finished; the next step is the build (ADR-034 phase B0), which is
user-triggered, not a further planning phase.** Remaining open questions are institutional/commercial facts only,
each with a working assumption — see ARCHITECTURE_PLAN §14.2.

**Feature addition, 2026-07-21 (supervisor request):** *"chat should be able to chunk out numbers from PDFs in the
format the user wants to extract."* Integrated as **F14 quantitative extraction** — **ADR-045** makes tables a
first-class Passage kind with cell-level anchors and preserved headers (never split, never flattened), and
**ADR-046** designs schema-directed extraction with an **L3 exact-reconciliation layer** that replaces entailment
for numerics, plus a no-silent-unit-coercion rule. Single-document extraction lands in **B3 (MVP)**;
cross-document matrices in **B5** with F9 synthesis. Also added risk **R13** (wrong number extracted) and an
`extract` predicate profile to ADR-038. **The non-obvious finding driving this:** L2 semantic entailment is
systematically too permissive for numbers — an NLI judge accepts 5.2 against a source saying 5.3, or "% of GDP"
against "% of revenue". Numerics need exact reconciliation, not entailment.

---

## Status board

| Phase | Topic | Output file | Depends on | Status |
|---|---|---|---|---|
| Scaffolding | Workflow setup | `00_*` + `decisions/ADR.md` | — | ✅ Complete |
| 1 | Requirements, users, constraints, landscape | `01_requirements.md` | — | ✅ Complete |
| 2 | Data architecture (ingestion, storage, model, embeddings) | `02_data.md` | P1 | ✅ Complete |
| 3 | AI/ML architecture (search, RAG, summarization, quality) | `03_ai.md` | P1, P2 | ✅ Complete |
| 4 | Application & platform (API, FE, tenancy, auth, billing, security) | `04_application.md` | P1–P3 | ✅ Complete |
| 5 | Infra, deployment, scalability, stack, cost, roadmap, risks | `05_infra_and_stack.md` | P1–P4 | ✅ Complete |
| 6 | Coherency review + consolidated final document | `../ARCHITECTURE_PLAN.md` | P1–P5 | ✅ Complete |

---

## Handoff notes

> Each phase appends what the next phase needs to know: key decisions, open
> questions, assumptions made, and anything that constrains later work.

### From: Scaffolding → To: Phase 1

- The workflow, method, and phase plan are on disk in `plan/`. Read
  [`00_PROJECT_BRIEF.md`](00_PROJECT_BRIEF.md),
  [`00_PLAN_OF_PHASES.md`](00_PLAN_OF_PHASES.md), and
  [`decisions/ADR.md`](decisions/ADR.md) before starting.
- Best-practices operating manual for this build lives at
  `C:\Users\26020383\CLAUDE_CODE_BEST_PRACTICES.md` (Anthropic-sourced). Apply
  its practices (self-interrogation, ADRs, verification gates, coherency).
- No architecture decisions have been made yet — ADR log is empty (template only).
- **Phase 1 must not skip research.** It sets the foundation all later phases
  reason against; be concrete about personas, corpus scale, and constraints.

### From: Phase 1 → To: Phase 2

Read [`01_requirements.md`](01_requirements.md) and ADR-001…005 in full before starting.
Key constraints Phase 2 (Data architecture) must honor:

- **Policy/grey-literature-first corpus (ADR-002).** Treat parsing, OCR, dedup, and the
  frequent absence of stable identifiers (no DOI) as *primary* design problems, not edge
  cases. Scholarly articles are a linked secondary corpus.
- **Three acquisition channels + per-document rights (ADR-003).** The schema must carry,
  per document: provenance/source, license, and entitlement — who may see it, full-text
  vs. abstract-only, and whether AI derivatives may be generated/served. Channels: open,
  licensed/partner, tenant-private uploads.
- **Tenancy is a schema dimension from day one (ADR-001).** Model the shared corpus and
  tenant-private collections together; isolation is first-class. (Isolation *mechanism*
  is P4, but the schema must not preclude it.)
- **Passage-level anchoring for grounding (ADR-004).** The data model must support citing
  a *specific passage* — so chunking/anchoring strategy is a P2 concern that feeds P3 RAG.
- **10× obligations (§3.3 of 01_requirements.md).** Explicitly address storage +
  embedding cost, index build time, and dedup at 10× corpus; per-tenant cost attribution.
- **MVP scope (ADR-005)** is search + read + grounded single-doc AI, internal-first — so
  P2 should make MVP data needs concrete first, then note what scales to synthesis (F9).

**Assumptions made in P1 that P2 should revisit if the user answers open questions:**
"WIT" identity/scale, data residency/compliance, existing licensed content, crawl-vs-
license appetite, and initial corpus breadth-vs-depth (see §8 open questions).

### From: Phase 2 → To: Phase 3

Read [`02_data.md`](02_data.md) and ADR-006…012 in full before starting.
Key data-architecture facts Phase 3 (AI/ML) must build on:

- **Retrieval contract (ADR-010/011).** Retrieval is **hybrid lexical (BM25) + vector**,
  both keyed to the same **passage anchor** `(manifestation_id, page, bbox, char span,
  section_path)`. Chunking is **hierarchical**: retrieve small child chunks, generate on
  the larger parent context. P3 designs fusion + reranking on top of this.
- **Grounding substrate is ready (ADR-004/010).** Immutable passage anchors + a
  **deterministic citation-validity check** (a cited span must resolve to a stored
  anchor) already exist. P3 designs the grounding/eval mechanism using them — this is the
  ADR-004 gate made concrete.
- **Retrieval is NEVER unfiltered (ADR-012).** Every retrieval call P3 designs must carry
  **mandatory tenant/rights predicates**: `tenant_scope`, `visibility`, and
  `may_generate_ai_derivative` are denormalized onto every passage/vector. AI derivatives
  may only be generated where `may_generate_ai_derivative = true`.
- **Model choices deferred to P3 (ADR-011).** P2 fixed only the *pluggable, version-
  stamped, hybrid* shape. P3 picks: the **embedding model** (Voyage-3-large / OpenAI
  3-large / Cohere embed-v4 / self-hosted BGE-M3), the **fusion method**, and the
  **reranker**. Generation model defaults to latest Claude (Opus 4.8 / Claude 5) per brief.
- **Eval-gated cutover exists (ADR-011).** A **blue/green re-embedding** path (rebuild new
  index version from stored text, eval-compare, atomic cutover) is the hook P3's evals
  plug into for any model change.
- **Vector store today = pgvector (ADR-008).** Behind a retrieval interface; a dedicated
  store (Qdrant/Milvus) is the escape hatch at ~50–100M vectors. P3 retrieval code must go
  through the interface, not pgvector-specific calls.

**Assumption P3 should revisit if the user answers open questions:** strict data residency
(open Q#1) flips ADR-011's default embedding model from hosted to **self-hosted BGE-M3**
for affected tenants — a P3 model-selection decision, not a schema change.

### From: Phase 3 → To: Phase 4

Read [`03_ai.md`](03_ai.md) and ADR-013…019 in full before starting.
Key AI-architecture facts Phase 4 (Application & platform) must build on:

- **Retrieval always carries ADR-012 predicates** resolved from `(user tenant +
  subscription entitlements) ∩ (document rights)`. P4 owns the **entitlement→plan mapping**
  and the **isolation enforcement mechanism** (Postgres RLS / separate schemas / per-tenant
  keys) that make those predicate values correct and unspoofable. P3 assumes they are
  correct; P4 must guarantee it.
- **AI outputs are structured, not prose** (ADR-015): claims + passage anchors + a
  confidence signal, and an **abstention state** ("insufficient evidence"). P4's
  reader/answer UX must render **citation highlights** (via ADR-010 anchors), the
  **abstention** state, and **surfaced confidence / source-conflict** (ADR-017). These are
  first-class product surfaces.
- **Ranking pipeline is fixed** (ADR-013): filtered hybrid → **RRF** → **cross-encoder
  rerank** → parent expansion. Reranking is **per-path** (on for AI answers, skippable for
  facet browsing) — relevant to P4's API shape + latency budgets (search P95<1s,
  first-token <3s).
- **Model choices made** (ADR-014): embedding = hosted top-tier multilingual default
  (Voyage-3-large lead) chosen by eval bake-off, **BGE-M3 self-host** as residency path;
  generation = **latest Claude (Opus 4.8/Claude 5)** with a **Haiku fallback tier** for
  high-volume tasks (ADR-019). Both pluggable + version-stamped.
- **Prompt-injection is a SHARED surface** (ADR-019). P3 owns the generation-time
  mitigation (ingested text = untrusted data, never instructions). **P4 owns the
  platform-security view**: untrusted uploads, tenant-supplied content, output handling,
  and the broader injection/abuse surface — do not treat it as solved by P3 alone.
- **HITL tooling needs an admin surface** (P4): the ADR-018 tag-review queue and the
  ADR-009 ambiguous-dedup review path both need admin UI/roles.
- **MVP is single-pass, single-doc** (ADR-016/017): the agentic query path and cross-doc
  synthesis (F9) are post-MVP; P4's API/UX should not assume they exist yet but should not
  preclude them.

**Assumption P4 should revisit if the user answers open questions:** a strict data-residency
answer (open Q#8) shifts embedding **and** reranker to the self-hosted tier for affected
tenants — a selection/deployment change (feeds P5 infra/cost), not an architecture change.

### From: Phase 4 → To: Phase 5

Read [`04_application.md`](04_application.md) and ADR-020…026 in full before starting.
Key application/platform facts Phase 5 (Infra, deployment, scalability, stack, cost,
roadmap, risks) must build on:

- **Deployment topology is now decidable (ADR-020/021/024).** P5 places concrete units into
  environments/regions/IaC: a **modular monolith with pre-drawn, extractable service seams**
  (ingestion, retrieval, AI, entitlements, billing, admin); a **pooled shared plane** plus a
  **dedicated-cell promotion path** for the largest/regulated tenants; **managed identity**
  (WorkOS-class) with **self-hosted Keycloak/Ory** as the residency fallback. P5 decides the
  **monolith→services extraction trigger** and the region/residency layout.
- **The cost model has all its inputs (ADR-021/023/026 + P3).** Line items for P5 unit
  economics at 1× and 10×: per-tenant **usage metered on `tenant_scope`** (ADR-023), managed-
  identity per-MAU/enterprise-connection fees (ADR-021), billing-platform fees, AI/reranker/
  embedding spend (P3/ADR-013/014/019), and **sandboxed-ingestion + audit-log** infra (ADR-026).
- **SLOs are framed (ADR-022/023/024 + P1 NFRs).** Isolation blast radius, **noisy-neighbor
  quotas/rate limits**, **P95<1s search / <3s first-token**, and the **async-job backbone**
  define P5's reliability targets and scaling plan.
- **Access correctness is enforced by two mechanisms P5 must operate, not redesign:** the
  **Entitlements service** (ADR-022, computed once) and **Postgres RLS + private partitioning**
  (ADR-020). **Cross-tenant leak tests + entitlement-correctness tests are release gates** — P5's
  CI/CD must run them.
- **Security operations are P5's to resource + schedule (ADR-026):** pen-testing, **OWASP-LLM /
  ASVS** review cadence, **per-tenant KMS** for dedicated cells, and dedicated-cell provisioning.
- **Roadmap items P5 must sequence (per ADR-005 shape-only list):** self-serve billing UI,
  **ReBAC** fine-grained sharing (F12), source-conflict UI (ships with F9 synthesis), the
  agentic/synthesis tiers (F9, from P3), full auto-tagging (F11), and service extraction.

**Assumption P5 should revisit if the user answers open questions:** exact **plan tiers/pricing**
(open Q#7) set the real numbers in the cost model; the **specific regulatory regimes** (open Q#2)
set the region/residency layout — but the *shapes* (hybrid subscription + metered AI; dedicated
cell + self-hosted AI/identity for residency) are already fixed in P4. Not an architecture change.

### From: Phase 5 → To: Phase 6

Read [`05_infra_and_stack.md`](05_infra_and_stack.md) and ADR-027…034 in full before starting.
Phase 6 is the **coherency review + consolidated `../ARCHITECTURE_PLAN.md`**. What P6 inherits:

- **All 34 ADRs are consistent; none superseded.** P5's only update is a **candidate refresh**,
  not a decision change: ADR-014's lead embedding candidate moves **Voyage-3-large → Voyage-4-large**
  (2026 release; strictly better + cheaper). It sits *inside* ADR-014's existing pluggable/eval-gated
  criterion — P6 should record it as a candidate note, not re-open the decision.
- **The plan is implementation-ready.** A team could start **B0 (Foundations)** — ADR-027/028 infra
  via ADR-031 IaC with the mandatory gates, ADR-006 schema + RLS, ADR-021/022 identity/entitlements,
  ADR-019/033 eval + observability scaffold — then proceed through the ADR-034 build sequence
  (B0→B1 ingestion→B2 search/read→B3 grounded single-doc AI = MVP→B4 SaaS/external→B5 synthesis & scale).
- **P6 should verify the four cross-cutting chains end-to-end** (this is the coherency check):
  (a) **access correctness:** identity → entitlements → predicates → RLS → retrieval (ADR-021/022/012/020);
  (b) **grounding:** anchors → retrieval → structured claims → L1/L2 gate → reader highlight
  (ADR-010/013/015/025); (c) **evolvability:** rebuildable derived stores → blue/green cutover → eval
  gate → trigger-promoted scaling (ADR-007/011/019/008/030); (d) **economics:** `tenant_scope` meter →
  routing/caching levers → per-tenant dashboards → metered pricing (ADR-023/032/033).
- **The three mandatory release gates** (cross-tenant leak, entitlement correctness, retrieval+generation
  evals) are now *pipeline-enforced and non-bypassable* (ADR-031) and double as prod canaries (ADR-033) —
  P6 should confirm the consolidated plan presents these as the operational spine, not optional tooling.
- **Deployment/residency is placement, not code:** dedicated cells are the same images + IaC parameterized
  and placed in-region (ADR-020/027) — P6 should confirm no phase assumes a per-cell code fork.

**Assumption P6 should carry (unchanged from P5):** exact plan tiers/pricing (open Q#7/#13), regulatory
regimes/regions (open Q#2/#8), which tenant needs a cell at launch (open Q#15), team/budget/timeline
(open Q#5), corpus scope (open Q#6), the labeled eval set (open Q#10), and taxonomy source (open Q#11)
remain **user inputs that set concrete values/placements** — none block the coherency review; they are
consumed by the build phase.

### From: Phase 6 → To: the build (ADR-034 phase B0)

**The planning workflow is complete.** The deliverable is
[`../ARCHITECTURE_PLAN.md`](../ARCHITECTURE_PLAN.md) — read that first; it is self-contained and
points into the phase documents for detail. What P6 did and what the build inherits:

- **The four cross-cutting chains were traced link by link and all four close end-to-end.**
  (a) access correctness, (b) grounding, (c) evolvability, (d) economics. See ARCHITECTURE_PLAN §4
  for the chains and §13.2 for the verification matrix.
- **ADR-001…034 confirmed internally consistent; none superseded, deprecated, or in conflict.** Each
  phase *implemented* the previous phase's deferrals rather than revising them. The Voyage-3-large →
  Voyage-4-large candidate refresh is recorded as a candidate note inside ADR-014's existing
  eval-bake-off criterion, not as a decision change — exactly as P5 handed it over.
- **Five unowned seams found and closed as ADR-035…039.** Each was a place where two ADRs each
  assumed the other owned a rule — none contradicted a prior decision, but each left a chain open.
  Ordered by severity:
  1. **ADR-035** — L1's "retrieved set" was undefined where retrieval returns *child* chunks but
     generation runs on *parent* chunks. **Implementation-blocking**: read one way the system
     abstains on every answer; read the other, citations degrade to whole sections. Resolved as the
     *supplied-context closure* + finest-contained-anchor rule, plus structural citation propagation
     through the ADR-017 map-reduce reduce step.
  2. **ADR-039** — rights-change staleness had no bound and no owner, and worker-plane execution
     (Temporal jobs, open SSE streams) had no session-context rule. Priority propagation lane with a
     monitored SLO + authoritative SoR re-check at the generation boundary + entitlement
     revalidation at each durable step.
  3. **ADR-038** — `tenant_scope` was doing two incompatible jobs: document visibility *and* cost
     attribution. Shared-corpus AI spend would have attributed to nobody. Split out
     `billing_tenant_id` (the acting tenant) and made predicates a named per-path profile.
  4. **ADR-036** — anchors were called immutable while re-parsing is planned and encouraged.
     Anchors are now immutable *per parse generation*, with prior generations retained and mapped so
     exported citations never dangle or silently resolve to different text.
  5. **ADR-037** — "rebuild, don't back up" was safe only *before* the ADR-008 Qdrant migration.
     Vectors are now persisted as durable artifacts, so an index rebuild is a bulk load rather than a
     full re-embed — which is what keeps ADR-033's RTO bounded by I/O we control.
- **Two implementation notes, deliberately not ADRs:** eval corpora must be shared-corpus or
  synthetic and never tenant-private (constrains open Q#10's answer); and prompt caching's
  4,096-token minimum prefix on Opus 4.8 bounds where that cost lever applies. Both in
  ARCHITECTURE_PLAN §10.3 and §13.5.
- **Volatile facts re-verified 2026-07-21** against the current Anthropic model catalogue: Opus 4.8
  (`claude-opus-4-8`, $5/$25 per MTok, 1M context) and Haiku 4.5 (`claude-haiku-4-5`, $1/$5 per MTok)
  confirmed, along with cache-read ~0.1× / cache-write 1.25× and Batch API ~50%. ADR-032's cost model
  holds. **Re-verify again before committing to a price sheet** — these move on a scale of weeks.
- **Start at B0.** Nothing user-facing ships until the three gates exist. The only open question on
  the critical path is **#10 (who curates the labelled eval set)** — it gates both the ADR-014
  embedding bake-off and the ADR-019 retrieval gate, and it needs domain input engineering cannot
  supply. Everything else can be answered while B0 is being built.

---

## Open questions for the user

> **STATUS as of 2026-07-21 — open-question resolution pass complete.**
> The authoritative, current view is **[`../ARCHITECTURE_PLAN.md`](../ARCHITECTURE_PLAN.md) §14**.
> The historical list below is retained for provenance — read §14 first.
>
> - **Resolved as ADR-040…044** (technical questions whose constraints were already on disk):
>   **#10** labelled eval set · **#9** parse tier · **#11** taxonomy · **#12** abstention posture and
>   L2 judge tier · **#4 + #6** corpus breadth and crawl-vs-licence. Each has a revisit trigger, so a
>   later user answer refines rather than reverses.
> - **Deliberately still open** — institutional and commercial facts that cannot be derived and must
>   not be invented: **#1** WIT identity · **#2 / #8** residency regimes · **#3** existing licensed
>   content · **#5** budget/team/timeline · **#7 / #13** price points · **#14** identity vendor ·
>   **#15** which tenant needs a cell. **Each now carries a working assumption** in §14.2 so B0
>   proceeds, plus the consequence if the assumption is wrong.
> - **Nothing remains on the critical path.** #10 was the only one, and it is answered. What it now
>   needs is **people, not a decision**: 2–3 policy researchers plus a librarian, ~6 hours each.
>   Recruiting them runs in parallel with B0 and gates the wave-1 bake-off at the end of B1.

_Added in Phase 1 (full detail in [`01_requirements.md`](01_requirements.md) §8):_

1. **"WIT" identity & scale** — which institution, size, discipline focus? *(needed by P2)*
2. **Data residency / compliance** — LUMS is in Pakistan; will external tenants impose
   region/regulatory requirements (GDPR, gov rules)? *(P4/P5)*
3. **Existing licensed content** — what subscriptions/agreements do WIT/LUMS already hold? *(P2/P3)*
4. **Partnerships vs. self-crawl** — license Overton/Policy Commons-style feeds, or build
   our own crawl of public sources? *(P2)*
5. **Budget, team size, target timeline** — shapes MVP sequencing + roadmap. *(P5)*
6. **Initial corpus scope** — broad crawl vs. curated-deep focused set? *(P2)*
7. **Business model specifics** — plan tiers, per-seat vs. per-institution, metered AI? *(P4/P5)*

_Added in Phase 2 (full detail in [`02_data.md`](02_data.md) §13):_

8. **Data residency hard limit** — is there a tenant class that legally *cannot* send text
   to a third-party embedding/LLM API? A "yes" flips the default embedding model to
   self-hosted BGE-M3 for those tenants. *(needed by P3)*
9. **Parse quality bar / budget** — local open parsers (Docling/Marker) vs. cloud
   (Textract/Document AI/LlamaParse): a cost-vs-accuracy-vs-residency trade the budget
   answer settles. *(P5)*

_Added in Phase 3 (full detail in [`03_ai.md`](03_ai.md) §12–13):_

10. **Labeled eval set — who provides the ground truth?** ADR-014's embedding bake-off and
    ADR-019's retrieval gate both need a **labeled policy query→relevant-passage set**. This
    needs domain input (which policy questions/topics matter to WIT/LUMS). Who curates it,
    and how many queries for MVP? *(blocks MVP AI quality gate)*
11. **Policy taxonomy source** — adopt an existing scheme (OECD/IGO policy areas) vs. curate
    an internal one for auto-tagging/facets (ADR-018)? Depends on discipline focus (open
    Q#1, "WIT" identity). *(P4 facets/admin)*
12. **AI cost tolerance / abstention posture** — how conservative should the ADR-015 grounding
    gate be (higher abstention = safer but fewer answers), and what per-answer AI spend is
    acceptable? Shapes model-routing (ADR-019) and the P5 cost model. *(P5)*

_Added in Phase 4 (full detail in [`04_application.md`](04_application.md) §13):_

13. **Plan tiers & pricing specifics** — sharpens open Q#7. P4 fixed the *shape* (hybrid
    institutional subscription + metered AI + quotas, ADR-023); P5's cost model needs the
    concrete tiers, per-seat vs. site-license split, metered-AI unit price, and quota bundles.
    *(P5 cost model)*
14. **Managed identity provider choice + budget** — buy a WorkOS-class provider vs. self-host
    Keycloak/Ory (ADR-021). Per-MAU/enterprise-connection cost is a P5 line item; the choice
    also interacts with the residency answer (self-host for regulated tenants). *(P5)*
15. **Which tenants (if any) need a dedicated cell at launch?** — the ADR-020 promotion path is
    architecturally ready, but whether any MVP/early tenant is regulated/large enough to require
    it (vs. staying pooled) is a user/business input that sizes P5 infra. *(P5, ties to open Q#2)*
