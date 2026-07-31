# Phase 5 — Infrastructure, Deployment, Scalability, Stack, Cost, Roadmap & Risks

> **Purpose.** Select the concrete tech stack and design how we **deploy, scale, and
> operate** the platform — with a **cost model**, a **delivery roadmap**, and a **risk
> register**. This phase turns the shapes fixed in P2–P4 (Postgres SoR, hybrid retrieval,
> pluggable models, REST/SSE/jobs, managed identity/billing, RLS isolation, grounded AI)
> into buildable, operable infrastructure.
>
> **Method.** Research → self-interrogation (≥2 options per hard question) → decisions
> ([`decisions/ADR.md`](decisions/ADR.md), **ADR-027…034**) → this output. It builds on
> Phase 1 ([`01_requirements.md`](01_requirements.md), ADR-001…005), Phase 2
> ([`02_data.md`](02_data.md), ADR-006…012), Phase 3 ([`03_ai.md`](03_ai.md),
> ADR-013…019), and Phase 4 ([`04_application.md`](04_application.md), ADR-020…026).
>
> **Inputs honored (from the P4→P5 handoff):** deployment topology is decidable (modular
> monolith + extractable seams, pooled plane + dedicated cells, managed vs self-host
> identity); the cost model has all its inputs (`tenant_scope` metering, identity/billing
> fees, AI/embedding/rerank spend, sandbox+audit infra); SLOs are framed (isolation blast
> radius, noisy-neighbor quotas, P95<1s / <3s, async-job backbone); two access mechanisms
> to operate not redesign (Entitlements + RLS); cross-tenant-leak + entitlement + eval
> tests are **release gates**; security ops to resource; roadmap items to sequence.

---

## 1. Executive summary

Phase 5 makes the platform **buildable and operable** with eight decisions:

1. **Cloud & region strategy (ADR-027):** one **primary cloud (AWS-lead)** with strict
   **portability discipline** (containers, K8s, Terraform, S3-API, Postgres) so a
   **dedicated cell** for a residency-bound tenant is a *placement* decision, not a rewrite.
2. **Runtime platform (ADR-028):** the **modular monolith on managed Kubernetes** + a
   **durable async-worker plane** + a **scale-to-zero GPU tier** for the self-hosted AI
   residency path — one substrate, three runtime profiles.
3. **Concrete stack (ADR-029):** **Python/FastAPI** for the AI-and-data core, **Next.js/React**
   for the reader UX, **Postgres+pgvector / object store / OpenSearch / Redis** for data,
   **Temporal** for durable pipelines, **Terraform+Helm+GitHub Actions** for delivery, and
   **OpenTelemetry + an LLM-observability layer** for telemetry — each the ecosystem default
   that *implements* a prior ADR.
4. **Scalability, reliability & SLOs (ADR-030):** tiered SLO targets, workload-specific
   autoscaling, the ADR-007/008 store-migration triggers, and a **metrics-driven
   monolith→services extraction trigger** (ingestion + AI workers first).
5. **Environments, IaC & CI/CD (ADR-031):** three environments from one IaC codebase,
   **progressive delivery + blue/green cutover**, with the **cross-tenant-leak / entitlement
   / eval suites as hard, non-bypassable release gates**.
6. **Cost model & FinOps (ADR-032):** per-operation unit economics keyed on `tenant_scope`,
   with **AI generation as the dominant driver** controlled by model routing, prompt caching,
   batching, quantization, and scale-to-zero GPU.
7. **Observability, SRE & continuity (ADR-033):** unified OTel + a first-class **AI/RAG +
   cost observability layer**, tenant-aware audit as an ops surface, and **DR built on the
   rebuildable-store rule** (back up the SoR; rebuild derived stores).
8. **Delivery roadmap (ADR-034):** an **internal-first build sequence** (foundations →
   ingestion → search/read → grounded single-doc AI = MVP → SaaS hardening/external →
   synthesis & scale), with post-MVP items **promoted by explicit triggers**.

The through-line: **each choice implements an existing ADR at the ecosystem default, keeps
the MVP footprint minimal, and pre-commits the growth path as a trigger, not a surprise.**

---

## 2. Deployment topology (ADR-027 / 028 / 031)

```mermaid
flowchart TB
    subgraph EDGE["Edge"]
        CDN[CDN + WAF] --> LB[Load balancer]
    end
    subgraph SHARED["Pooled shared plane — primary region (ADR-020)"]
        LB --> BFF[BFF / gateway<br/>Next.js + authN ADR-021<br/>token ADR-022 · rate-limit ADR-023]
        BFF --> MONO[Modular monolith · FastAPI ADR-024<br/>ingestion · retrieval · AI · entitlements · billing · admin]
        MONO --> PG[(PostgreSQL SoR<br/>pgvector + RLS ADR-007/008/020)]
        MONO --> OBJ[(Object store S3<br/>blobs + parse artifacts)]
        MONO --> LEX[(Lexical: FTS/ParadeDB → OpenSearch)]
        MONO --> RED[(Redis · cache + light queue)]
        MONO -->|enqueue jobs| TMP[Temporal · durable workers<br/>ADR-009 pipeline · summaries · re-embed]
        TMP --> PG
        TMP --> OBJ
        MONO -->|generate| CLAUDE[Claude API / Claude-on-AWS<br/>Opus 4.8 + Haiku fallback ADR-019]
        MONO -->|embed/rerank| HOSTAI[Hosted embed + rerank<br/>Voyage-4-large / Cohere ADR-013/014]
        MONO --> IDP[Managed identity WorkOS-class ADR-021]
        MONO --> BILL[Managed billing Stripe/Metronome ADR-023]
    end
    subgraph CELL["Dedicated cell — tenant's region (ADR-020/027)"]
        CBFF[Same interfaces] --> CMONO[Isolated monolith]
        CMONO --> CPG[(Isolated Postgres<br/>per-tenant KMS ADR-026)]
        CMONO --> GPU[GPU tier · self-host<br/>BGE-M3 + BGE-reranker + self-host IdP<br/>ADR-014/019/021/028]
    end
    OTEL[(OpenTelemetry + AI/RAG + cost obs ADR-033)]
    SHARED -.-> OTEL
    CELL -.-> OTEL
    style SHARED fill:#e3f2fd,stroke:#1565c0
    style CELL fill:#fff3e0,stroke:#e65100
    style OTEL fill:#e8f5e9,stroke:#2e7d32
```

- **Pooled shared plane** in one primary region serves all shared-corpus tenants; the
  differentiators (retrieval, generation, reader) live in the monolith; heavy/long work
  lives on Temporal workers; the shared corpus is one filtered index (ADR-008/012/020).
- **Dedicated cell** = the *same* container images + IaC parameterized for isolation, placed
  in the tenant's required region, running the self-hosted AI + identity tiers and per-tenant
  keys. **Residency = placement**, not a code fork (ADR-020/027).
- **Portability discipline (ADR-027):** OCI containers, Kubernetes, Terraform, S3-compatible
  storage, standard Postgres — so a cell can land in any region/cloud/on-prem.

---

## 3. The tech stack (ADR-029)

Each row is the **ecosystem default that implements a prior ADR** — not a re-litigation.

| Layer | Choice | Why (which ADR it realizes) |
|---|---|---|
| **AI / data / ingestion core** | **Python 3.12 + FastAPI** | The language of embeddings/RAG/parsers/eval (Anthropic/Voyage/Cohere SDKs, Docling/Marker, RAGAS-class); OpenAPI-native (ADR-024) |
| **Frontend + BFF** | **TypeScript + Next.js/React**, **PDF.js** reader w/ coordinate overlay, **SSE** client | Reader-centric anchor-highlight UX + streamed answers (ADR-025/024/010) |
| **System of record** | **Managed PostgreSQL** (Aurora/Cloud-SQL-class) + **pgvector/pgvectorscale** + **RLS** | Transactional rights/tenancy SoR + filtered vector join + DB backstop (ADR-007/008/020) |
| **Vector escape hatch** | **Qdrant** (pre-selected) | Shared-index migration at ~50–100M vectors (ADR-008) |
| **Object store** | **S3-compatible** | Immutable blobs + parse artifacts, content-hash keyed (ADR-007/009) |
| **Lexical / facets** | **Postgres FTS / ParadeDB → OpenSearch** | Keyword + facets at MVP, migrate by trigger (ADR-007/013) |
| **Cache + light queue** | **Redis** | Entitlement/token cache, rate-limit counters, transient work (ADR-022/023) |
| **Durable pipeline + jobs** | **Temporal** | Idempotent, resumable ADR-009 staged pipeline + re-embed + long jobs (ADR-011/024) |
| **Generation model** | **Claude Opus 4.8 (lead) + Haiku 4.5 (fallback tier)** via Anthropic API / Claude-on-AWS | Latest Claude default + tiered routing (ADR-019) |
| **Embedding + rerank** | **Voyage-4-large-class + Cohere Rerank 3.5-class** (hosted) · **BGE-M3 + BGE-reranker** (self-host) | Bake-off winner + residency path (ADR-013/014) |
| **Identity** | **Managed B2B (WorkOS-class)** + **Keycloak/Ory** self-host | Buy SSO/SCIM/MFA, own authZ; residency fallback (ADR-021) |
| **Billing** | **Managed (Stripe Billing / Metronome-class)**, meters on `tenant_scope` | Hybrid subscription + metered AI (ADR-023) |
| **IaC + delivery** | **Terraform/OpenTofu + Helm + GitHub Actions** | One codebase, pooled plane + cells; enforced gates (ADR-027/031) |
| **Telemetry** | **OpenTelemetry → Prometheus/Grafana/Loki/Tempo** + **LLM-obs (Langfuse/Phoenix-class)** | Infra + AI-quality + cost signals (ADR-030/032/033) |
| **Sandboxed ingestion** | **gVisor/Firecracker microVM or network-isolated namespace** | Untrusted-file trust boundary (ADR-026) |
| **Secrets / KMS** | **Cloud KMS + secrets manager**, per-tenant keys for cells | Least-privilege, per-tenant crypto (ADR-026) |

> **Candidate refresh (not a new decision):** ADR-014's lead embedding candidate updates
> **Voyage-3-large → Voyage-4-large** (released Jan 2026; strictly better and cheaper —
> $0.12/M vs $0.18/M). This is a *candidate change inside ADR-014's eval bake-off criterion*,
> which already made the model pluggable and evidence-selected. No ADR is superseded.

**Two languages, on purpose:** the differentiating ML work lives in Python's ecosystem; the
differentiating reader UX lives in React's. The split follows the two ecosystems the product
actually lives in (ADR-029), not incidental preference.

---

## 4. Scalability, reliability & SLOs (ADR-030)

### 4.1 SLO targets and the means to hold them

| Signal | Target | How it's held |
|---|---|---|
| **Interactive search P95** | **< 1s** | Per-path rerank (skip for facet browsing, ADR-013); Redis-cached hot answers/entitlements; pgvector filtered join |
| **AI answer first-token** | **< 3s** | SSE streaming (ADR-024); single-pass MVP path (ADR-016); prompt-cached doc context |
| **Read/search availability** | **99.9%** | Stateless pods autoscaled + multi-AZ; graceful AI degradation |
| **AI feature failure** | **degrade, don't error** | Fall back to extractive/abstain (ADR-015/017); provider-degradation fallback (ADR-019) |
| **Retrieval quality** | **no regression** | nDCG/MRR gate pre-release (ADR-019) + monitored in prod (ADR-033) |
| **Cross-tenant isolation** | **zero leaks** | Predicates + RLS (ADR-012/020); leak suite as gate + canary (ADR-031/033) |

### 4.2 Scaling levers and pre-committed triggers

```mermaid
flowchart LR
    A[Stateless request pods] -->|autoscale on RPS/latency| A
    W[Async workers] -->|autoscale on queue depth| W
    V[Vector: pgvector/pgvectorscale] -->|~50–100M vectors| Q[→ Qdrant shared index ADR-008]
    L[Lexical: Postgres FTS/ParadeDB] -->|facet load at volume| O[→ OpenSearch ADR-007]
    M[Modular monolith] -->|independent scaling / ownership /<br/>blast-radius signal fires| S[→ extract service ADR-030<br/>ingestion + AI workers first]
    N[Noisy neighbor] -->|quotas + rate limits ADR-022/023| N
    N -->|largest/regulated| D[→ dedicated cell ADR-020]
    style Q fill:#fff3e0,stroke:#e65100
    style O fill:#fff3e0,stroke:#e65100
    style S fill:#fff3e0,stroke:#e65100
    style D fill:#fff3e0,stroke:#e65100
```

**Monolith→services extraction (ADR-024's deferral, now concrete):** extract a module
**only when a measured signal fires** — independent scaling need, team/deploy-cadence
conflict, or blast-radius requirement. **Ingestion and the AI/generation workers are the
first candidates**; entitlements stays in-process for correctness latency (ADR-022) until
proven otherwise. Scaling is a *planned trigger*, not a surprise.

---

## 5. Environments, IaC & CI/CD (ADR-031)

```mermaid
flowchart LR
    DEV[dev] --> STG[staging] --> PROD[production / cells]
    subgraph PIPE["CI/CD · GitHub Actions — build once, promote"]
        BUILD[Build + unit tests] --> GATES{Mandatory gates<br/>non-bypassable}
        GATES -->|cross-tenant leak ADR-020| G1
        GATES -->|entitlement correctness ADR-022| G2
        GATES -->|retrieval + generation evals ADR-019| G3
        G1 & G2 & G3 --> DEPLOY[Progressive/canary deploy<br/>Argo Rollouts + SLO rollback]
    end
    BLUEGREEN[Blue/green index + model cutover<br/>ADR-011 · eval-gated ADR-019] -.-> PROD
    style GATES fill:#fff3e0,stroke:#e65100
    style DEPLOY fill:#e8f5e9,stroke:#2e7d32
```

- **One IaC codebase** (Terraform/OpenTofu + Helm) provisions dev/staging/prod **and every
  dedicated cell** as a parameter set — ADR-027 portability made operational.
- **Progressive/canary delivery** rolls back the app on SLO/error signals (ADR-030); **blue/green**
  is exactly ADR-011's eval-gated re-embedding/model cutover.
- **The three release gates are pipeline-enforced, not checklists.** Isolation and eval gates
  have **no manual override** — a red gate blocks the deploy. This is "tenant isolation and AI
  correctness are the product" made operational (ADR-019/020/022).

---

## 6. Cost model & unit economics (ADR-032)

### 6.1 The shape: generation dominates; everything else is small and mostly fixed

```mermaid
flowchart TB
    subgraph DRIVER["Dominant, variable — attacked by levers"]
        GEN[AI generation · Opus/Haiku<br/>per answer/summary/synthesis]
    end
    subgraph SMALL["Small / mostly fixed"]
        EMB[Embedding · per-doc, one-time per model version]
        VEC[Vector storage · quantized]
        RET[Retrieval · rerank $0.001/search]
        INFRA[K8s + Postgres + object store + obs]
        VEND[Identity per-connection + billing fees]
    end
    LEV[Levers: model routing · prompt caching · Batch API ·<br/>Matryoshka+int8 quantization · scale-to-zero GPU · tiered storage]
    LEV --> GEN
    GEN & EMB & VEC & RET & INFRA & VEND -->|metered on tenant_scope ADR-023| ATTR[Per-tenant unit economics]
    style GEN fill:#ffebee,stroke:#c62828
    style LEV fill:#fff3e0,stroke:#e65100
    style ATTR fill:#e8f5e9,stroke:#2e7d32
```

### 6.2 Representative per-operation costs

*2026 list prices — **re-verify before relying; this space moves fast.** Illustrative
assumptions, not commitments.*

| Operation | Rough unit cost | Basis |
|---|---|---|
| **Grounded single-doc AI answer (Opus 4.8)** | **~$0.04–0.08** | ~few-k input incl. L2 verification + ~sub-k output @ $5/$25 per MTok; rerank ~$0.001; query embed negligible |
| **Same answer, Haiku-routed or cache-hit** | **~$0.01** | Haiku @ $1/$5 per MTok; prompt-cached doc context ≈ 0.1× on the large block |
| **Snippet / first-pass tag (Haiku, high volume)** | **≪ $0.01** | Extractive-first + Haiku routing (ADR-017/019) |
| **Full corpus (re)embed** | **~$120 / 100k docs · ~$1.2k / 1M docs** | Voyage-4-large-class $0.12/M, ~10k tok/doc; one-time **per model version**, not per query; Batch API −33% |
| **Vector storage at 10× (~100M vectors)** | **hundreds of GB** | int8/Matryoshka 1024-dim; the **trigger** to move shared index to Qdrant (ADR-008), not a runaway cost |
| **Reranker call** | **~$0.001/search** | Cohere Rerank 3.5-class $2/1k searches; self-host tier removes per-call fee |
| **Managed identity** | **~$100–125/enterprise connection/mo** (laddering down w/ volume) | WorkOS-class per-connection SSO/SCIM (ADR-021) |

### 6.3 1× vs 10× and the pricing implication

- **1× (internal MVP):** cost is dominated by the fixed plane (K8s + Postgres + obs +
  identity) plus modest internal AI usage; embedding is a one-time ~$100s.
- **10× (20+ tenants, millions of docs, 10× QPS):** **AI generation scales super-linearly with
  usage** — the only line that can break margin — while storage/embedding/infra scale sub-linearly.
  The levers (routing, caching, batching, quantization, scale-to-zero) attack the generation
  line **without touching the ADR-004/015 correctness floor** (Opus stays on the answers that
  need it).
- **Pricing rule (feeds open Q#13):** the **metered-AI unit price must sit above the routed
  per-answer cost with margin**; the institutional subscription covers the fixed plane
  (ADR-023). Per-tenant cost dashboards (ADR-033) reconcile spend to the meter, so a heavy-AI
  tenant is visible and priced, not silently subsidized.

> **Exact tiers/prices remain open Q#7/#13** — the cost *structure and levers* are fixed here;
> the user's answers set the real numbers.

---

## 7. Observability, SRE & continuity (ADR-033)

| Concern | Mechanism |
|---|---|
| **Infra health** | OpenTelemetry → Prometheus/Grafana/Loki/Tempo; SLO dashboards + error-budget alerts (ADR-030) |
| **AI/RAG quality in prod** | LLM-observability layer traces retrieval set → reranked passages → structured claims → L1/L2 outcome → abstention → model/token usage; feeds ADR-019 evals **and** ADR-032 cost. Grounding quality is a *monitored production signal*, not only a gate |
| **Per-tenant cost** | Token/usage telemetry attributed on `tenant_scope`; per-tenant cost dashboards reconcile to the ADR-023 meter |
| **Audit** | Tenant-aware audit log (access, AI ops, admin, entitlement changes) as an operational + forensic surface (ADR-026) |
| **Backup / DR** | **SoR (Postgres + object store): PITR, RPO ≤ 15 min.** **Derived stores (lexical, vector): DR by rebuild, not backup** — ADR-007's rebuildable rule *is* the DR plan. **RTO ≤ a few hours** (rebuild dominates → keep it fast/tested). Cross-AZ default; cross-region restore for primary; cells DR in-region |
| **Incident & security ops** | On-call + runbooks; the ADR-031 leak/entitlement suites double as **production canaries**; scheduled pen-test + OWASP-LLM/ASVS review cadence (ADR-026) |

**Key insight:** the product's real health signals are **grounding quality, tenant
isolation, and per-tenant cost** — all first-class in production, not just CPU/latency. And
DR *reduces to protecting the SoR and keeping rebuild fast*, because derived data is
reconstructible by construction (ADR-007).

---

## 8. Delivery roadmap (ADR-034)

Dependency-ordered, internal-first, **relative** (exact duration depends on team/budget —
open Q#5). Post-MVP items are **promoted by explicit triggers**, not built speculatively.

```mermaid
flowchart LR
    B0[B0 Foundations<br/>infra · IaC+gates · schema+RLS ·<br/>entitlements+identity · obs+eval scaffold] --> B1
    B1[B1 Ingestion & corpus<br/>Temporal pipeline · parse/OCR/dedup ·<br/>chunk/anchor · embed/index<br/>open + tenant-private] --> B2
    B2[B2 Search & read<br/>hybrid→RRF→rerank→parent ·<br/>facets · anchor-highlight reader ·<br/>provenance/rights] --> B3
    B3[B3 Grounded single-doc AI = MVP<br/>cited summary + Q&A · L1+L2 gate ·<br/>abstention/confidence · Haiku routing<br/>INTERNAL-FIRST] --> B4
    B4[B4 SaaS hardening + external<br/>billing meter+quotas · SSO/SCIM scale ·<br/>full security + pen-test ·<br/>saved searches/alerts · private-upload GA] --> B5
    B5[B5 Synthesis & scale · POST-MVP<br/>F9 synthesis+conflict UI · F11 auto-tag ·<br/>self-serve billing · F12 ReBAC ·<br/>dedicated cell · service extraction · F10 graph]
    style B3 fill:#e8f5e9,stroke:#2e7d32
    style B5 fill:#fff3e0,stroke:#e65100
```

| Phase | Delivers | Realizes / gated by |
|---|---|---|
| **B0 Foundations** | Infra + IaC with mandatory gates; schema+RLS; Entitlements+identity; obs + eval scaffold | ADR-006/019/020/021/022/027/028/031/033 — *nothing user-facing ships until the gates exist* |
| **B1 Ingestion** | Pipeline (parse/OCR/VLM, dedup, chunk/anchor, embed/index) for open + tenant-private | ADR-009/010/011/014 |
| **B2 Search & read** | Hybrid retrieval + rerank + facets; anchor-highlight reader + rights (F1–F3/F6) | ADR-013/018/025 |
| **B3 Grounded single-doc AI = MVP** | Cited summary + Q&A under L1+L2 gate; abstention/confidence; extractive snippets. **Internal WIT/LUMS-first** | ADR-005/015/017/019 |
| **B4 SaaS hardening + first external** | Billing metering + quotas; SSO/SCIM at scale; full ADR-026 security + external pen-test; F7 alerts; F8 upload GA | ADR-021/023/026 |
| **B5 Synthesis & scale (post-MVP, trigger-promoted)** | F9 synthesis + conflict UI; F11 auto-tag; self-serve billing; F12 ReBAC; dedicated cell; service extraction; F10 graph | ADR-016/017/020/021/030 — each on a named trigger (open Q#15, metric fires) |

---

## 9. Risk register

Top risks across data, AI, security, cost, delivery, and vendor. **L** = likelihood, **I** =
impact (H/M/L). Each mitigation ties to an ADR already in place.

| # | Risk | L | I | Mitigation (ADR) |
|---|---|---|---|---|
| R1 | **Cross-tenant / cross-rights leak** — one tenant sees another's private/licensed content or an unpermitted AI derivative | L | **H** | Denormalized predicates + RLS defense-in-depth (ADR-012/020); leak tests as **hard gate + prod canary** (ADR-031/033); private data partitioned; cells for regulated (ADR-020) |
| R2 | **Wrong-citation / hallucination** ships and breaks research trust | M | **H** | L1+L2 grounding gate + regenerate-then-abstain (ADR-015); two-tier eval gate (ADR-019); grounding quality **monitored in prod** (ADR-033) |
| R3 | **AI cost blow-up at 10×** — variable inference destroys margin | M | **H** | Model routing + prompt caching + Batch API (ADR-019/032); metered pricing above cost (ADR-023); per-tenant cost dashboards (ADR-033) |
| R4 | **Parsing failure cascade** — bad layout→OCR→chunks corrupts retrieval/citations | M | M | Tiered layout-first parse + OCR/VLM fallback; staged idempotent artifacts (ADR-009); parse quality is an eval target |
| R5 | **Prompt injection / RAG poisoning / malware** via untrusted uploads | M | **H** | Sandboxed network-isolated ingestion + AV; untrusted-text guardrail; encoded output + CSP; OWASP-LLM/ASVS cadence (ADR-009/019/026) |
| R6 | **Vector-scale wall** — pgvector degrades past ~50–100M vectors | M | M | Retrieval interface + pre-committed Qdrant escape hatch + trigger metric (ADR-008/030) |
| R7 | **Vendor dependency / price shift** (Claude, Voyage, Cohere, WorkOS, Stripe) | M | M | Everything **pluggable + version-stamped** (ADR-011/014/019/021/023); self-host tiers for AI + identity; portable substrate (ADR-027) |
| R8 | **Data-residency mandate** blocks a tenant from hosted AI/identity | M (open Q#2/#8) | M | Dedicated cell + self-host AI + self-host identity, placed in-region — a *deployment* change (ADR-020/027); residency is architectural, values pending |
| R9 | **Delivery over-reach** — building synthesis/billing before quality/PMF | M | M | Internal-first, dependency-ordered roadmap; post-MVP items trigger-promoted (ADR-005/034) |
| R10 | **Eval-set rot** — corpus/model drift stales the gates | M | M | Versioned golden files + periodic human re-audit (ADR-019); LLM-judge calibrated to human-audited set |
| R11 | **Entitlement drift** — wrong `(identity×plan)∩rights` intersection = leak | L | **H** | Single central Entitlements authority, computed once (ADR-022); entitlement-correctness tests as gate (ADR-031) |
| R12 | **DR gap** — losing derived indexes or slow rebuild breaches RTO | L | M | SoR PITR (RPO≤15m); derived-store rebuild is the DR plan, kept fast/tested (RTO≤hours) (ADR-007/033) |

**Top-3 by exposure:** R1 (leak), R2 (wrong citation), R5 (content-borne attack) — all
have **defense-in-depth + a release gate**, reflecting that trust and isolation are the moat.

---

## 10. The 10× stress test (P5's synthesis of P1 §3.3)

| Dimension | What breaks at 10× | P5's answer |
|---|---|---|
| **Corpus / vectors** | Tens of millions of vectors; index build/recall | pgvector→Qdrant trigger; quantization; rebuildable derived stores (ADR-008/032) |
| **Tenants** | Isolation blast radius; noisy neighbor; per-tenant cost | RLS + partition + cells; quotas/rate limits; `tenant_scope` attribution (ADR-020/022/023/032) |
| **QPS** | Vector + LLM latency/cost | Autoscale + per-path rerank + caching; SLO-gated canary (ADR-030) |
| **AI usage** | Token cost explosion (synthesis) | Model routing + caching + batching; metered pricing; synthesis is trigger-promoted (ADR-019/032/034) |
| **Ops surface** | More cells, more attack surface, more to observe | One IaC codebase for cells; layered ADR-026 security; unified + AI/cost observability (ADR-031/033) |

---

## 11. Self-interrogation (hard questions, argued)

Full argumentation is in the ADRs; summarized with the winning reasoning.

1. **Which cloud, and how do we honor residency without a rewrite?** → **Single primary cloud
   (AWS-lead) + portability discipline; residency = in-region cell placement (ADR-027).**
   Multi-cloud-from-day-one is premature ops tax; single-cloud-with-lock-in forecloses the
   ADR-020 cell path. Portable primitives make residency a *deployment* decision.
2. **What runtime hosts three very different workload profiles?** → **Managed Kubernetes +
   durable async-worker plane + scale-to-zero GPU tier (ADR-028).** All-serverless breaks the
   <3s/SSE path and GPU inference; VMs reinvent orchestration. K8s hosts all three with
   independent autoscaling, GPU at zero cost until earned.
3. **What is the concrete stack?** → **Python/FastAPI core + Next.js/React UX +
   Postgres-centric data + Temporal + portable delivery (ADR-029).** Single-language fights the
   ML ecosystem; a heavy data stack from day one contradicts ADR-005/007/008. Each layer is the
   ecosystem default that *implements* an existing ADR; data footprint starts minimal and grows
   by trigger.
4. **When do we scale stores / go to services, and what are the SLOs?** → **Tiered SLOs +
   workload-specific autoscaling + metrics-triggered extraction (ingestion + AI first)
   (ADR-030).** Early microservices pay the distributed tax before it's justified; never-extract
   couples divergent workloads. Extract on a *measured* signal.
5. **How do we make the three declared release gates actually enforced?** → **3 envs from one
   IaC codebase + progressive delivery + blue/green, with leak/entitlement/eval suites as
   non-bypassable pipeline gates (ADR-031).** Checklist gates get skipped under pressure; the
   value is un-bypassable enforcement, which doesn't need full GitOps.
6. **How do unit economics stay sane at 10×?** → **Per-op cost keyed on `tenant_scope`;
   generation is the dominant driver, attacked by routing/caching/batching/quantization/
   scale-to-zero without touching the correctness floor (ADR-032).** Flat budgeting is blind to
   the one super-linear cost; quality-minimizing breaks ADR-004.
7. **What does operating a trust-critical multi-tenant AI product actually require?** →
   **Unified OTel + first-class AI/RAG + cost observability; audit as ops surface; DR = back up
   SoR + rebuild derived stores (ADR-033).** Infra-only monitoring is blind to grounding
   quality, isolation, and cost; backing up derived indexes fights ADR-007's rebuildable rule.
8. **In what order do we build it?** → **Internal-first: foundations → ingestion → search/read →
   grounded single-doc AI (MVP) → SaaS hardening/external → synthesis & scale, post-MVP
   trigger-promoted (ADR-034).** Feature-parallel and big-bang both violate dependency order
   and ADR-005's internal-first risk sequencing; each deferred item is a promotion on a named
   trigger.

---

## 12. Consistency check against earlier phases

Per the method, I checked whether P5 forces any earlier ADR to be superseded. **None do.**

- **ADR-005 (lean, internal-first MVP)** is *sequenced* by ADR-034 (B3 = MVP boundary,
  synthesis/billing/ReBAC/cells post-MVP) — fulfillment, not conflict.
- **ADR-007/008 (rebuildable derived stores; pgvector→dedicated trigger)** are *operationalized*
  by ADR-029 (Postgres-centric stack), ADR-030 (trigger metrics), and ADR-033 (rebuild = DR).
  Consistent.
- **ADR-011 (blue/green re-embedding)** is realized by ADR-031's blue/green cutover on Temporal
  (ADR-029) and gated by ADR-019 evals. Consistent.
- **ADR-019/020/022 (three release gates)** get their *enforcement mechanism* in ADR-031
  (non-bypassable pipeline gates + prod canaries in ADR-033). Consistent — the exact P4/P3
  deferral, now resolved.
- **ADR-020/021 (dedicated cell + managed-vs-self-host identity)** are *placed* by ADR-027 and
  *provisioned* by ADR-028/031's one IaC codebase. Consistent.
- **ADR-023 (`tenant_scope` metering)** is the attribution key for ADR-032's unit economics and
  ADR-033's per-tenant cost dashboards. Consistent.
- **ADR-024 (modular monolith, extraction deferred to P5)** is resolved by ADR-030's
  metrics-triggered extraction. Consistent.
- **Candidate refresh, not a supersede:** ADR-014's lead embedding candidate moves Voyage-3-large
  → **Voyage-4-large** (2026 release; better + cheaper). This is a *candidate change inside*
  ADR-014's eval-bake-off criterion, which was designed for exactly this. **No ADR superseded.**
- **Open questions #2/#7/#8/#13/#15** are *architecturally answered* (residency → in-region
  cell; business model → hybrid + metered; cell provisioning → trigger-promoted) but their
  **specific values** (regions, tiers, prices, which tenant) remain user inputs that set the
  real numbers/placements. No ADR blocked.

---

## 13. What Phase 6 inherits (handoff preview)

Phase 6 is the **coherency review + consolidated `ARCHITECTURE_PLAN.md`**. It inherits a
complete, internally-consistent architecture across all layers:

- **All 34 ADRs are consistent and none superseded** (§12). The one update — the Voyage-4-large
  candidate — sits *inside* ADR-014's existing pluggable/eval-gated mechanism; P6 should record
  it as a candidate note, not a decision change.
- **The plan is implementation-ready:** a team could start **B0 (Foundations)** — stand up
  ADR-027/028 infra via ADR-031 IaC with the mandatory gates, the ADR-006 schema + RLS, the
  ADR-021/022 identity/entitlements, and the ADR-019/033 eval + observability scaffold — and
  proceed through the ADR-034 sequence.
- **P6 should verify the four cross-cutting chains end-to-end:** (a) **access correctness**
  (identity → entitlements → predicates → RLS → retrieval, ADR-021/022/012/020); (b)
  **grounding** (anchors → retrieval → structured claims → L1/L2 gate → reader highlight,
  ADR-010/013/015/025); (c) **evolvability** (rebuildable derived stores → blue/green cutover →
  eval gate → trigger-promoted scaling, ADR-007/011/019/008/030); (d) **economics** (`tenant_scope`
  meter → routing/caching levers → per-tenant dashboards → metered pricing, ADR-023/032/033).
- **Open questions for the user remain the same set** (§ Open questions in
  [`00_PROGRESS.md`](00_PROGRESS.md)): #1 WIT identity, #2/#8 residency, #3 licensed content,
  #4 crawl-vs-license, #5 budget/team/timeline, #6 corpus scope, #7/#13 plan tiers & pricing,
  #9 parse budget, #10 labeled eval set, #11 taxonomy, #12 AI cost/abstention posture, #14
  identity provider choice, #15 which tenants need a cell at launch. **None block P6's coherency
  review**; they set concrete values (regions, prices, corpus, eval labels) the build phase
  consumes.

---

## Sources

Infra/stack/cost research grounding this phase (**re-verify before relying — prices and
tooling move fast**):

- **Claude model pricing (2026):** Opus 4.8 $5/$25 per MTok · Haiku 4.5 $1/$5 per MTok
  (Anthropic model catalog / `claude-api` skill reference, cached 2026-06-24).
- **Embedding pricing (2026):**
  [Voyage AI embedding pricing — voyage-4 / 4-large / 4-lite (EmbeddingCost)](https://embeddingcost.com/voyage) ·
  [Voyage 3.5 vs OpenAI vs Cohere (2026)](https://www.buildmvpfast.com/blog/best-embedding-model-comparison-voyage-openai-cohere-2026) ·
  [Text embedding models 2026 (TokenMix)](https://tokenmix.ai/blog/text-embedding-models-comparison)
- **Reranker pricing (2026):**
  [Cohere Rerank v3.5 pricing (aipricing.guru)](https://www.aipricing.guru/cohere-pricing/) ·
  [Cohere pricing 2026 (pecollective)](https://pecollective.com/tools/cohere-pricing/) ·
  [Rerank v3.5 (OpenRouter)](https://openrouter.ai/cohere/rerank-v3.5)
- **Managed identity pricing (2026):**
  [WorkOS pricing (per-connection SSO/SCIM)](https://workos.com/pricing) ·
  [Per-connection vs per-MAU SSO cost (Clerk)](https://clerk.com/articles/the-real-cost-of-enterprise-sso-per-connection-vs-per-mau-p)
- **Prior-phase source bases** carry forward: vector-store scale, embeddings, PDF parsing,
  chunking, dedup (P2); hybrid search, rerankers, RAG eval, agentic RAG (P3); multi-tenant RLS,
  B2B identity, usage-based billing, API design, OWASP-LLM (P4).

*Phase 5 completed 2026-07-21. Decisions ADR-027…034. Builds on ADR-001…026. Next: Phase 6 —
coherency review + consolidated `ARCHITECTURE_PLAN.md`.*
