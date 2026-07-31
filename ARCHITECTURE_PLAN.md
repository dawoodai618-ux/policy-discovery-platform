# Architecture Plan — AI-Powered Policy Paper Discovery Platform

> **Status:** Implementation-ready. Produced by a six-phase, research-driven planning workflow
> (`plan/`), consolidated and coherency-reviewed on **2026-07-21**, then benchmarked against external
> 2025–26 practice in a seventh pass ([`GAP_ANALYSIS.md`](GAP_ANALYSIS.md)).
> **Decisions of record:** 51 ADRs in [`plan/decisions/ADR.md`](plan/decisions/ADR.md) — all Accepted,
> none superseded.
> **Audience:** the engineering team that will build this, and the stakeholders funding it.

---

## Table of contents

1. [Executive summary](#1-executive-summary)
2. [What we are building, and for whom](#2-what-we-are-building-and-for-whom)
3. [The architecture at a glance](#3-the-architecture-at-a-glance)
4. [The five load-bearing chains](#4-the-five-load-bearing-chains)
5. [Data architecture](#5-data-architecture)
6. [AI/ML architecture](#6-aiml-architecture)
7. [Application & platform](#7-application--platform)
8. [Infrastructure, stack & operations](#8-infrastructure-stack--operations)
9. [The four release gates — the operational spine](#9-the-four-release-gates--the-operational-spine)
10. [Cost model & unit economics](#10-cost-model--unit-economics)
11. [Delivery roadmap](#11-delivery-roadmap)
12. [Risk register](#12-risk-register)
13. [Coherency review — method, findings, verdict](#13-coherency-review--method-findings-verdict)
14. [Open questions for the user](#14-open-questions-for-the-user)
15. [ADR index](#15-adr-index)
16. [Document map & sources](#16-document-map--sources)

---

## 1. Executive summary

We are building a **multi-tenant, AI-native discovery platform for policy papers and grey
literature**, serving internal **WIT/LUMS** researchers and paying external institutions from **one
platform** (ADR-001).

**The thesis in one line:** incumbents own one of two factors each — Overton and Policy Commons own
the *policy/grey-literature corpus*; Elicit and Consensus own *AI-native read-and-synthesise UX*. We
win by owning their **intersection**, delivered as multi-tenant SaaS with tenant-private corpora,
which none of them offer institutions (ADR-002).

Four commitments make that thesis survivable, and everything else in this plan follows from them:

| Commitment | Why it is non-negotiable | Where it lives |
|---|---|---|
| **AI correctness is a machine-checked property, not a hope** | A research audience abandons a tool over one wrong citation. So a citation is *verified*, not requested: structured claims bound to passage anchors, a deterministic anchor-validity check, an entailment check, an **exact reconciliation check for every number**, then regenerate-once-and-abstain. | ADR-004 → ADR-015/019/035/046 |
| **Access correctness is computed once and enforced everywhere** | Two audiences, three acquisition channels, per-document rights. The worst failure in the system is serving one tenant's private content — or a licensed derivative — to the wrong party. One authority computes it; two independent layers enforce it. | ADR-012/020/021/022/038/039 |
| **Every expensive derived artifact is rebuildable and durable** | Embedding models, parsers, chunking, and search engines all churn. Nothing that costs money to compute may be trapped inside an index we cannot rebuild cheaply. | ADR-007/009/011/036/037 |
| **Unit economics stay sane at 10×** | AI generation is the one cost that scales super-linearly with usage. It is attacked with routing, caching, batching and quantisation — never by lowering the correctness floor. | ADR-023/032/038 |
| **The platform is buyable, not just correct** | Our market is universities and government agencies. They do not evaluate architecture; they evaluate assurance. SOC 2 evidence, a published accessibility conformance report, a subprocessor register and a data-protection posture are engineered from B0 — because two of them (an accessible reading path, audit evidence) are design constraints that cost 10× if retrofitted. | ADR-049 |

**The MVP** is search + read + grounded single-document AI — including **quantitative extraction**:
pulling numbers and tables out of a document into whatever shape the researcher asks for, every value
carrying a cell-level citation (F14, ADR-045/046) — **internal-tenant first** (ADR-005). Cross-document
synthesis and cross-document extraction matrices, self-serve billing, ReBAC sharing and dedicated cells
are deliberately later, each promoted by a named trigger (ADR-034).

**A team can start Monday.** Build phase **B0 — Foundations** is fully specified: infrastructure and
IaC with the four mandatory gates wired, the four-level schema with row-level security, the identity
and entitlements services, and the eval + observability scaffold. Nothing user-facing ships until the
gates exist.

---

## 2. What we are building, and for whom

### 2.1 The job to be done

```mermaid
flowchart LR
    A[Researcher has a<br/>policy question] --> B[DISCOVER<br/>find relevant policy docs]
    B --> C[READ<br/>skim and navigate long PDFs]
    C --> D[EXTRACT<br/>claims plus evidence, cited]
    D --> E[SYNTHESIZE<br/>across documents]
    E --> F[CITE and EXPORT<br/>into their own work]
    style B fill:#e3f2fd,stroke:#1565c0
    style C fill:#e3f2fd,stroke:#1565c0
    style D fill:#e3f2fd,stroke:#1565c0
    style E fill:#fff3e0,stroke:#e65100
    style F fill:#e8f5e9,stroke:#2e7d32
```

MVP owns **DISCOVER → READ → EXTRACT** for a single document. **SYNTHESIZE** across documents is
post-MVP — not because it is hard to build, but because it multiplies hallucination risk against
ADR-004 and needs the strictest eval bar before it earns a user's trust.

### 2.2 Personas

| Persona | Core job | What the architecture owes them |
|---|---|---|
| **Policy researcher** *(core)* | Find, read, and extract cited claims fast | Hybrid search, anchor-highlight reader, verifiable citations |
| **Analyst / think-tank staff** *(external tenant)* | Monitor a policy area; assemble cited evidence | Freshness, provenance, export, saved searches |
| **Librarian / research support** | Curate collections; manage entitlements; ensure licence compliance | HITL review queues, collection curation, rights visibility |
| **Tenant administrator** | Provision users via SSO; manage seats and plan | SCIM/SSO self-service, usage view, guaranteed isolation |
| **Platform administrator** *(WIT/LUMS)* | Operate ingestion; watch quality and cost | Ingestion ops, quality dashboards, per-tenant cost |
| **Student / occasional reader** | Discover credible policy material | Google-simple search over a curated corpus |

### 2.3 Requirements that bind the design

**Functional** — M = MVP, F = fast-follow, L = later:
F1 hybrid search **M** · F2 faceted filtering **M** · F3 in-app reader **M** · F4 grounded single-doc
summary **M** · F5 grounded single-doc Q&A **M** · F6 provenance & rights display **M** · F7 saved
searches + alerts **F** · F8 tenant-private upload **F** · F9 cross-document synthesis **L** ·
F10 citation/impact graph **L** · F11 auto-tagging **F** · F12 collaboration/sharing **L** ·
F13 subscription & entitlement management **F/L** · **F14 quantitative extraction — pull numbers and
tables out of documents into a user-specified output shape, every value cited: single-document **M**,
cross-document matrix **L***.

**Non-functional targets:** every AI output grounded and cited, eval-gated before release · **browse/facet
search P95 < 1s · search-with-rerank P95 < 1.5s** · **AI: first-source < 1s, first-verified-claim < 3s,
answer-complete P95 tracked separately** (ADR-047 — a claim is never rendered before it passes the gate,
so "first token" was never the honest measurement) · read/search availability 99.9% with AI degrading
gracefully · zero cross-tenant leaks, tested — **including the answer cache** (ADR-048) · **retrieval
recall@k measured *under each entitlement predicate profile*, not only unfiltered** (ADR-050) · weekly
corpus freshness · per-document licence enforcement · sane cost per tenant/query/document at 10× ·
**WCAG 2.2 AA with a published VPAT/ACR, and an accessible reading path shipped with the reader**
(ADR-049) · AI outputs traceable to source passages.

### 2.4 The corpus, and why it is the hard part

Policy grey literature is: tens of thousands of publishing organisations, mostly long PDFs (some
scanned), **frequently no DOI or any stable identifier**, a licensing patchwork, continuous churn with
dead links, duplicates across sources, OCR noise and missing metadata.

Three consequences run through the entire design: **identity must be inferred** (no IDs → Work-level
clustering), **rights are per-document** (patchwork → a rights descriptor on every Document), and
**citations must be anchored to a location** (no page-stable identifiers → immutable passage anchors).

---

## 3. The architecture at a glance

```mermaid
flowchart TB
    subgraph CLIENT["Clients"]
        WEB[Reader-centric web app<br/>Next.js · PDF.js anchor overlay]
        API[API tenants · agents]
    end
    subgraph EDGE["Edge and access"]
        GW[BFF / gateway<br/>authN · request token · rate limits]
        IDP[Managed B2B identity<br/>SSO · SCIM · MFA]
        ENT[[Entitlements service<br/>identity x plan ∩ document rights]]
    end
    subgraph APP["Modular monolith · FastAPI"]
        SEARCH[Retrieval<br/>hybrid → RRF → rerank → parent expand]
        AI[Generation<br/>structured claims → L1 → L2 → abstain]
        ADMIN[Admin · HITL · billing]
    end
    subgraph JOBS["Durable worker plane · Temporal"]
        ING[Ingestion pipeline<br/>parse · OCR · dedup · chunk · embed · index]
        LONG[Summaries · re-embed · exports]
    end
    subgraph DATA["Data"]
        PG[(PostgreSQL · system of record<br/>model · rights · tenancy · anchors · RLS)]
        OBJ[(Object store<br/>blobs · parse artifacts · vectors<br/>contextual chunk artifacts)]
        LEX[(Lexical index · BM25 + facets<br/>contextually augmented)]
        VEC[(Vector index · pgvector → Qdrant<br/>contextually augmented)]
        CACHE[(Answer + entitlement cache<br/>keyed on predicate profile ADR-048)]
    end
    subgraph MODELS["AI providers"]
        CLAUDE[Claude · Opus 4.8 + Haiku 4.5 tier]
        EMB[Hosted embed + rerank<br/>self-host tier for residency]
    end
    OTEL[(OpenTelemetry + AI/RAG + cost observability)]

    WEB --> GW
    API --> GW
    GW --> IDP
    GW --> ENT
    GW --> SEARCH
    GW --> AI
    GW --> ADMIN
    ENT -.predicates · features · quotas.-> SEARCH
    ENT -.-> AI
    ENT -.-> PG
    ENT -.profile is cache key material.-> CACHE
    SEARCH --> LEX
    SEARCH --> VEC
    SEARCH --> PG
    AI <--> CACHE
    AI --> CLAUDE
    SEARCH --> EMB
    ADMIN --> JOBS
    ING --> PG
    ING --> OBJ
    ING --> LEX
    ING --> VEC
    PG -.rebuild.-> LEX
    OBJ -.bulk load.-> VEC
    APP -.-> OTEL
    JOBS -.-> OTEL
    style ENT fill:#fff3e0,stroke:#e65100
    style AI fill:#e8f5e9,stroke:#2e7d32
    style PG fill:#e3f2fd,stroke:#1565c0
    style CACHE fill:#fff3e0,stroke:#e65100
```

**How to read this diagram.** Four things are doing the load-bearing work. The **Entitlements
service** is the only place access is computed, and its output is consumed verbatim by retrieval, the
database session, billing, the UI — **and the cache key** (ADR-048). The **generation path is gated** —
nothing reaches a user without passing L1 and L2, and it now streams **claim-by-claim after
verification** rather than token-by-token (ADR-047). The **cache is a retrieval store like any other**,
which is why it carries the predicate profile in its key rather than sitting beside the guarantee. And the
**arrows from Postgres and the object store back into the derived stores** are the evolvability guarantee:
every index below the system of record can be dropped and rebuilt.

---

## 4. The five load-bearing chains

Layer diagrams show *where components sit*. These five chains show *how the guarantees actually
close* — each is a promise that only holds if every link holds. Verifying A–D end-to-end was the core work
of the coherency review (§13). **Chain E was added afterwards**, when benchmarking against external
practice revealed the review's one structural blind spot: it traced chains and ADR hand-offs, so it could
not detect a component that sits in the plan and in *no* chain. Two did — the answer cache and the
AI-observability layer, both of which handle controlled content.

### 4.1 Chain A — Access correctness

**Promise:** no user ever sees content they are not entitled to, and no AI derivative is generated
from content whose licence forbids it.

```mermaid
flowchart LR
    U[User at an institution] --> IDP[Identity ADR-021<br/>SSO SAML/OIDC · SCIM · MFA]
    IDP --> RBAC[Tenant-scoped RBAC ADR-021<br/>reader · researcher · librarian<br/>tenant-admin · platform-admin]
    PLAN[Plan · quotas ADR-023] --> ENT
    RIGHTS[Per-document rights ADR-003/012] --> ENT
    RBAC --> ENT{{Entitlements service ADR-022<br/>computed ONCE}}
    ENT --> PROF[Per-path predicate profile ADR-038<br/>search · read · ai_generate]
    ENT --> BILL[billing_tenant_id ADR-038]
    ENT --> QUOTA[Feature grants · quotas]
    PROF --> RET[Retrieval ADR-012/013<br/>predicates applied BEFORE fusion<br/>recall MEASURED under filter ADR-050]
    PROF --> SESS[DB session context ADR-020<br/>RLS backstop]
    PROF --> CK[Cache key material ADR-048<br/>profile · not query · not tenant alone]
    RET --> STORES[(Filtered lexical + vector<br/>shared pooled · private partitioned ADR-008)]
    SESS --> PG[(Postgres · RLS refuses foreign rows)]
    CK --> CACHE[(Answer cache · anchor-tracked<br/>no cross-tenant semantic match)]
    RET --> RECHECK{SoR re-check ADR-039<br/>at generation boundary}
    CACHE --> RECHECK
    RECHECK --> GEN[Generation]
    style ENT fill:#fff3e0,stroke:#e65100
    style RECHECK fill:#fff3e0,stroke:#e65100
    style CK fill:#fff3e0,stroke:#e65100
    style PG fill:#e8f5e9,stroke:#2e7d32
```

**Why it holds.** Five independent properties, not one:

1. **Computed once.** `(identity × plan) ∩ document rights` is calculated in exactly one service
   (ADR-022). No caller re-derives it, so no caller can diverge.
2. **Structurally filtered — and the filtering is measured.** The controlling fields travel *with the
   data* into the lexical and vector stores (ADR-012), so those stores cannot return forbidden passages
   even if application code forgets a filter — and predicates apply **before** fusion, so we never rank
   content the user cannot see (ADR-013). ADR-050 adds the part that was previously assumed: filtering a
   vector index is not free, so **recall@k is measured under each predicate profile at realistic
   selectivity**, and the control fields drive index *selection* (partial indexes, partitioning) rather
   than post-filtering a candidate set.
3. **Backstopped at the database.** Postgres RLS refuses cross-tenant rows regardless of application
   code (ADR-020); tenant-private data is additionally physically partitioned, making isolation and
   per-tenant hard-deletion structural rather than policy-dependent.
4. **Bounded in time.** Rights changes ride a priority propagation lane with a monitored SLO, and the
   authoritative store is re-checked at the generation boundary — the point where the consequence of
   being wrong is gravest (ADR-039). Long-running jobs and streams revalidate rather than trusting a
   token captured at submit time.
5. **No store sits outside the rule — including the cache.** The answer/entitlement cache is a
   retrieval store like any other, so the resolved predicate profile is **key material**, not a check
   performed around it (ADR-048). Entries are anchor-tracked so ADR-039's revocation lane invalidates the
   *answers* already computed from a passage, not merely the indexes containing it. Semantic
   (similarity-matched) cache lookup is forbidden across a tenant boundary, because approximate matching is
   precisely what defeats key-based isolation.

**Enforced by:** the cross-tenant-leak suite and the entitlement-correctness suite, both
non-bypassable release gates that double as production canaries (ADR-031/033) — extended by ADR-048 with
cache-key-collision, cache-poisoning and revocation-invalidates-cache cases, and by ADR-050 with a
filtered-recall case.

### 4.2 Chain B — Grounding

**Promise:** every user-facing claim points at real retrieved evidence, that evidence actually
supports the claim, and the researcher can see the exact passage in one click.

```mermaid
flowchart TB
    ANCH[Immutable passage anchors ADR-010/036<br/>manifestation · parse_version · page · bbox · char span] --> RET
    RET[Filtered hybrid retrieval ADR-013<br/>BM25 + vector → RRF → cross-encoder rerank] --> EXP[Expand child to parent<br/>small-to-big]
    EXP --> CTX[Supplied-context closure ADR-035]
    CTX --> GEN[Structured generation ADR-015<br/>claims bound to anchors via tool schema<br/>Claude Opus 4.8]
    GEN --> L1{L1 · deterministic<br/>anchor resolves inside the closure?}
    L1 -- fail --> RGN[Regenerate once]
    L1 -- pass --> KIND{Claim carries<br/>a numeric value?}
    KIND -- prose --> L2{L2 · entailment<br/>claim supported by cited passage?}
    KIND -- numeric --> L3{L3 · exact reconciliation ADR-046<br/>value · unit · period · basis<br/>re-read from source span}
    L2 -- fail --> RGN
    L3 -- fail --> RGN
    RGN -- still fails --> AB["Abstain: insufficient evidence<br/>in the available sources"]
    L2 -- pass --> OUT[Verified claim + citations + confidence]
    L3 -- pass --> OUT
    OUT --> EMIT[["Emit ADR-047 · claim-by-claim<br/>verification pipelined against generation<br/>NEVER shown then retracted"]]
    EMIT --> UI[Reader ADR-025<br/>click claim → scroll-to-highlight exact passage or cell]
    AB --> UI
    RET -.sources disclosed first, under 1s.-> UI
    style L1 fill:#fff3e0,stroke:#e65100
    style L2 fill:#fff3e0,stroke:#e65100
    style L3 fill:#fff3e0,stroke:#e65100
    style EMIT fill:#fff3e0,stroke:#e65100
    style OUT fill:#e8f5e9,stroke:#2e7d32
    style AB fill:#ffebee,stroke:#c62828
```

**Why it holds.** The layers are complementary and none is sufficient alone. **L1 proves the citation
points at real evidence the model was actually shown** — cheap, deterministic, absolute. **L2 proves
that evidence supports the claim** — catching the "cited, but the passage doesn't say that" failure
that defeats every prompt-only approach. **L3 proves a number is exactly the number in the source** —
because semantic entailment is systematically too permissive for numerics: an NLI judge will accept
5.2 against a source saying 5.3, or "% of GDP" against "% of revenue", differences that are
semantically negligible and factually fatal (ADR-046). The failure path is always *abstention*, never
a lowered bar. And the chain terminates in the UI: the reader renders the anchor as a highlight —
a span for prose, a **cell** for a figure — so the guarantee is not merely internal. The researcher
can check it.

**The closure rule (ADR-035) is what makes this work in practice.** We retrieve small child chunks
for precision but generate on larger parent chunks for context. L1 therefore validates against the
*supplied-context closure* — the selected children, their parents, and every descendant contained in
those parents — and the model cites the finest anchor within the context it was given. Without this
rule the two halves of the design contradict each other and the system abstains on everything.

**The emission rule (ADR-047) is what makes the guarantee true for the *user* rather than for the log.**
A gate that runs after the text is already on screen protects nothing: a wrong citation that is later
retracted has still been read, and the retraction merely confirms the system produced it. So the answer is
streamed **claim-by-claim, after verification** — each completed claim enters L1 → L2/L3 while the model
generates the next, so verification is *pipelined against* generation rather than serialised after it, and
the reader renders only what has passed. The window before the first verified claim is filled with the
**resolved retrieval set** — sources, provenance and rights — which is real, checkable information rather
than a spinner. This is why the latency target is stated as **first-source < 1s and first-verified-claim
< 3s** rather than "first token": the claim bound to an anchor was always this architecture's atomic unit,
and streaming at the same granularity everything else reasons in is what makes the gate and the transport
agree instead of contradict.

**Enforced by:** Tier-2 generation evals — citation-accuracy, faithfulness, citation-validity
pass-rate and abstention correctness — as a hard release gate, and grounding quality as a *monitored
production signal*, not only a pre-release check (ADR-019/033). ADR-047 adds streaming-order and
never-retract cases to the same gate.

### 4.3 Chain C — Evolvability

**Promise:** we can change the embedding model, the parser, the chunking strategy or the search
engine without data loss, without a destructive migration, and without a silent quality regression.

```mermaid
flowchart LR
    SOR[(System of record ADR-007<br/>Postgres + object store)] --> REB[Every derived store<br/>is rebuildable]
    VEC[Vectors persisted as durable artifacts ADR-037] --> REB
    REB --> BG[Blue/green rebuild ADR-011<br/>new index version from stored text]
    BG --> EVAL{Eval gate ADR-019<br/>beats baseline?}
    EVAL -- yes --> CUT[Atomic cutover ADR-031]
    EVAL -- no --> DROP[Discard candidate]
    TRIG[Pre-committed triggers] --> T1[~50–100M vectors → Qdrant ADR-008]
    TRIG --> T2[facet load → OpenSearch ADR-007]
    TRIG --> T3[measured scaling signal → extract service ADR-030]
    style EVAL fill:#fff3e0,stroke:#e65100
    style CUT fill:#e8f5e9,stroke:#2e7d32
```

**Why it holds.** Staged, content-hash-keyed artifacts (ADR-009) mean a chunking change re-runs
`chunk → embed → index` only, and an embedding change re-runs `embed → index` only — the parse cost
is paid once. Persisting vectors as durable artifacts (ADR-037) means an index rebuild is a **bulk
load, not a re-inference pass**, which is what keeps the disaster-recovery RTO bounded by I/O we
control rather than by a third-party inference API's throughput. Generational anchors (ADR-036) mean
improving the parser never silently invalidates a citation a researcher already exported. And every
scaling step is a **pre-committed trigger** rather than a surprise.

### 4.4 Chain D — Economics

**Promise:** we can see what each tenant costs, the metered price sits above that cost, and the
levers that control spend never touch the correctness floor.

```mermaid
flowchart LR
    OP[Every AI operation] -->|usage event keyed on<br/>billing_tenant_id ADR-038| METER[(Managed meter ADR-023)]
    OP --> TRACE[AI/RAG observability ADR-033<br/>retrieval → claims → gate → tokens]
    TRACE --> DASH[Per-tenant cost dashboards]
    METER --> DASH
    METER --> INV[Invoice · quotas · rate limits]
    LEVERS[Levers ADR-032<br/>model routing · prompt caching · Batch API<br/>quantization · scale-to-zero GPU · tiered storage] --> OP
    DASH --> PRICE[Metered price must exceed<br/>routed per-answer cost with margin]
    style METER fill:#e3f2fd,stroke:#1565c0
    style LEVERS fill:#fff3e0,stroke:#e65100
    style PRICE fill:#e8f5e9,stroke:#2e7d32
```

**Why it holds.** Attribution keys on the **acting tenant**, not the document's visibility scope
(ADR-038) — the fix that makes shared-corpus AI usage attributable at all, since every shared passage
carries the same `tenant_scope`. Generation is correctly identified as the dominant, variable driver,
and each lever attacks it *without* lowering quality: Haiku-tier handles high-volume low-risk work
while Opus stays on the answers that need it; prompt caching makes repeated Q&A over the same
document pay cache-read rates; the Batch API halves non-interactive work; scale-to-zero keeps GPU
cost at zero until a residency tenant exists.

### 4.5 Chain E — Content residency

**Promise:** we can enumerate every place a licensed passage or a tenant's private text physically comes
to rest, and each of those places is governed.

**Why this chain exists.** Chains A–D each trace a *guarantee* and verify that the ADRs hand off to one
another correctly. That method has one blind spot, and it is structural rather than a matter of diligence:
it cannot detect a component that exists in the plan and appears in **no chain at all**. Two did. The
answer cache stores generated text derived from controlled passages and appeared in no isolation diagram
(closed by ADR-048). The AI-observability layer forwards retrieved passages and structured claims to a
telemetry backend and appeared in no rights diagram (open — see below). Both handle exactly the content
ADR-003's rights model exists to control.

So this chain asks a different question from the others — not *"does the guarantee close?"* but
**"where does controlled content actually travel?"** — and it is answered by enumeration, not by tracing.

| Resting place | Governed by | Status |
|---|---|---|
| Postgres system of record | RLS + tenant partitioning (ADR-020) | ✅ |
| Object store — blobs, parse artifacts, vectors, **contextual artifacts** (ADR-051) | Content-hash keyed, rights on the parent Document (ADR-009/012/037) | ✅ |
| Lexical + vector indexes | Denormalised control fields + mandatory predicates (ADR-012), recall measured under filter (ADR-050) | ✅ |
| **Answer / entitlement cache** | Predicate profile as key material, anchor-tracked invalidation (ADR-048) | ✅ *closed by Phase 7* |
| Generation provider prompts | `ai_generate` profile + SoR re-check at the boundary (ADR-038/039) | ✅ |
| Labelled eval corpus | Shared corpus only; **anchors, never passage text** (ADR-040) | ✅ |
| Exported artifacts (CSV/XLSX + provenance) | `extract` profile, consults `redistribution_allowed` (ADR-046) | ✅ |
| Audit log | Tenant-aware, retained per policy (ADR-026/033) | ✅ |
| **AI-observability traces** — retrieval sets, reranked passages, claims | ADR-033 — **no rights rule stated** | ⚠️ **open** |

**The one open cell is deliberate.** §13.5 already rules that the *eval* corpus must never draw on
tenant-private content, and ADR-040 goes further by storing anchors rather than text. The
AI-observability layer (ADR-033) traces "retrieval set, reranked passages, structured claims" for every AI
request — which is the same content, continuously, to a backend the plan never names as a subprocessor.
The fix is the discipline ADR-040 already demonstrates (self-host inside the trust boundary, or store
anchors and hashes rather than passage text), and it is tracked as finding **I7** in
[`GAP_ANALYSIS.md`](GAP_ANALYSIS.md) rather than decided here — the Phase 7 review deliberately closed only
the findings rated Critical.

**Enforced by:** this table is a standing review artifact. **Any new component that touches passage text,
generated derivatives of passage text, or prompts must be added to it before it ships**, with a named ADR
in the "governed by" column. A blank cell is a release blocker, not a note.

---

## 5. Data architecture

*Full detail: [`plan/02_data.md`](plan/02_data.md) · ADR-006…012, ADR-036/037.*

### 5.1 The canonical model — four levels

Grey literature forces four levels, not one. A flat "one row per file" model cannot express *"these
five PDFs are the same report"*, *"this is the 2024 final, not the 2023 draft"*, or *"cite page 12,
this paragraph."*

| Level | What it is | Role |
|---|---|---|
| **Work** | The abstract intellectual item | The **dedup cluster** — cross-source identity without stable IDs |
| **Document** | A concrete version/edition | Carries **provenance, licence, rights, tenancy** |
| **Manifestation** | A specific file/rendition | The physical artifact; `content_hash` gives free file-level dedup |
| **Passage** | An anchored, addressable span — of kind `section`, `paragraph`, `sentence` or **`table`** | The **citable unit** — what we chunk, embed and highlight |

A **table Passage** (ADR-045) is atomic — never split, never flattened into prose — and carries a
structured cell grid alongside its text rendering, with row and column headers preserved. Its anchor
extends to `(…, table_id, row, col)`, so a **single figure is citable and highlightable**. That
matters because `5.2` alone is meaningless; what carries meaning is *Pakistan · fiscal deficit · 2023
· 5.2 % of GDP*, and every part of that except the digits lives in headers that flattening destroys.

```mermaid
erDiagram
    WORK ||--o{ DOCUMENT : "has versions"
    DOCUMENT ||--o{ MANIFESTATION : "has renditions"
    MANIFESTATION ||--o{ PASSAGE : "decomposes into"
    PASSAGE ||--o{ PASSAGE : "parent/child hierarchy"
    PASSAGE ||--o| EMBEDDING : "embedded as"
    DOCUMENT }o--|| RIGHTS : "governed by"
    DOCUMENT }o--|| TENANT_SCOPE : "shared or tenant-private"
    DOCUMENT ||--o{ CITATION_EDGE : "cites"
```

`RIGHTS` = `{license_id, visibility: full_text | abstract_only | metadata_only,
may_generate_ai_derivative, redistribution_allowed}`. The **controlling fields** — `tenant_scope`,
`visibility`, `may_generate_ai` — are **denormalised onto every Passage, vector and lexical record**,
because retrieval happens in stores outside the transactional system of record (ADR-012).

### 5.2 Storage — one authority, many rebuildable stores

| Store | Holds | Why here |
|---|---|---|
| **PostgreSQL** *(system of record)* | Canonical model, rights, tenancy, anchors, ingestion state | Rights and tenancy joins must be relational and transactional |
| **Object store** | Raw files, parse artifacts, **persisted vectors** — all content-hash keyed | Large immutable blobs don't belong in the DB; hash keys give idempotency and dedup free |
| **Lexical index** | Passage text + facet fields | BM25 and faceting are what these engines do best; rebuildable |
| **Vector index** | Passage embeddings + denormalised control fields | Semantic retrieval; pgvector's filtered join is the multi-tenant advantage |

**The rule that makes 10× survivable:** every derived store can be dropped and rebuilt from Postgres
plus the object store. Re-embedding, re-chunking and engine migrations therefore never risk the
source of truth — and with ADR-037, rebuilding is a bulk load rather than a re-spend.

### 5.3 Ingestion — staged, idempotent, rights-first

```mermaid
flowchart LR
    A[Acquire<br/>open · licensed · tenant-upload] --> B[Validate and rights-tag]
    B --> SEC[Sandboxed parse ADR-026<br/>AV scan · network-isolated · strip active content]
    SEC --> C[Parse · layout-first]
    C --> D{Text layer?}
    D -- no --> E[OCR]
    D -- hardest pages --> F[VLM fallback]
    E --> G[Normalize]
    F --> G
    C --> G
    G --> H[Deduplicate<br/>MinHash → LSH → Union-Find → Work]
    H --> I[Chunk + anchor<br/>hierarchical · parse_version stamped]
    I --> CTX[Contextual augmentation ADR-051<br/>situating context per child chunk<br/>indexed + embedded · NEVER citable]
    CTX --> J[Embed + persist vectors]
    J --> K[Index · lexical + vector]
    style B fill:#fff3e0,stroke:#e65100
    style SEC fill:#fff3e0,stroke:#e65100
    style H fill:#fff3e0,stroke:#e65100
    style CTX fill:#fff3e0,stroke:#e65100
```

Rights are attached **before** any full text or derivative is exposed. Every stage writes a durable
content-hash-keyed artifact, so any stage can re-run in isolation and identical inputs are never
reprocessed. Parsing is tiered — layout-aware parser first, OCR only where there is no text layer,
VLM only for the hardest pages — because parse errors cascade and per-page VLM cost is high.

### 5.4 Chunking and anchoring — the bridge to grounding

Chunking is **hierarchical and structure-aware**: embed precise child chunks for retrieval recall,
return the larger parent for generation context. Every Passage carries an anchor:
`(manifestation_id, parse_version, page_number, bounding_box, char_start, char_end, section_path,
table_id, row, col)` — the last three null for everything but table cells.

**Tables are the exception to hierarchical splitting.** A table is chunked atomically; one too large
for a single chunk splits **by row groups with headers repeated into each group** — never mid-row,
never without headers. A table split mid-grid produces chunks of orphan digits that match well
lexically and cannot be verified at all.

That single key is shared by the lexical index, the vector index, the reader UI and the citation
validity check — it is what makes a citation *verifiable* rather than *asserted*. Anchors are
immutable **per parse generation**; a re-parse creates a new generation with the old one retained and
mapped, so an exported citation never silently resolves to different text (ADR-036).

**Chunks are augmented for retrieval, but never for citation (ADR-051).** Small child chunks retrieve
precisely and read terribly out of context: *"the deficit rose to 5.2% in the following year"* names no
country, no fiscal basis, no report, and no base year. Parent expansion (§6.2) restores that for
*generation* — but retrieval still matches the naked child, so the passage is never surfaced in the first
place. So each child chunk is augmented with a short generated statement situating it in its document, and
**that augmented text is what gets embedded and lexically indexed** — both arms, since the published gain
comes substantially from the lexical half. The augmentation is a staged, content-hash-keyed artifact like
every other, so regenerating it re-runs `context → embed → index` and never re-parses. The discipline that
keeps this safe is absolute: **generated context is retrieval material only.** Anchors resolve to the
original span, the ADR-035 closure is computed over original passages, and no citation a researcher can
click ever points at text a model wrote.

---

## 6. AI/ML architecture

*Full detail: [`plan/03_ai.md`](plan/03_ai.md) · ADR-013…019, ADR-035.*

### 6.1 The end-to-end pipeline

```mermaid
flowchart TB
    Q[Query + tenant context] --> RW[Query understanding<br/>rewrite · complexity route ADR-016]
    RW --> PRED[Resolve per-path predicate profile ADR-022/038]
    PRED --> LEX[Lexical BM25 · top-N filtered]
    PRED --> VEC[Vector · top-N filtered]
    LEX --> RRF[RRF fusion · k≈60]
    VEC --> RRF
    RRF --> RR[Cross-encoder rerank<br/>top-k child chunks]
    RR --> EXP[Parent expansion → supplied-context closure]
    EXP --> RC[SoR rights re-check ADR-039]
    RC --> GEN[Grounded generation ADR-015<br/>structured claims, streamed]
    GEN --> GATE[L1 + L2/L3 gate, per claim]
    GATE --> EMIT[Emit verified claim ADR-047<br/>or abstain]
    style PRED fill:#fff3e0,stroke:#e65100
    style RC fill:#fff3e0,stroke:#e65100
    style GATE fill:#fff3e0,stroke:#e65100
    style EMIT fill:#e8f5e9,stroke:#2e7d32
```

**Three invariants hold on every path:** predicates apply **before** fusion — we never rank content the
user cannot see, and **filtered recall is measured, not assumed** (ADR-050); generation passes the
**L1+L2/L3 gate** before reaching a user; and the gate runs **before emission, per claim** — nothing
unverified is ever rendered, so verification is pipelined against generation rather than bolted on after
the user has already read the output (ADR-047).

### 6.2 Ranking — why four stages, over augmented chunks

- **Contextual augmentation before either index (ADR-051).** The stages below all operate on
  chunks that have been situated in their document (§5.4). This is the largest single quality lever
  available to this stack, and it applies *upstream* of all of it: a passage that is never retrieved
  cannot be reranked, cannot enter the closure, and cannot be cited — so first-stage recall is the true
  ceiling on the entire product. Published measurements put the reduction in top-20 retrieval failure at
  ~35% for contextual embeddings alone, ~49% with contextual BM25 as well, and ~67% with reranking on
  top. It is eval-gated like everything else (ADR-019), not taken on the published number.
- **Hybrid + RRF for recall.** Grey-lit vocabulary is inconsistent: pure vector is brittle on exact
  terms, acronyms and organisation names; pure keyword is blind to paraphrase. RRF fuses on **rank,
  not score**, sidestepping the fact that BM25 scores are unbounded while cosine sits in [-1,1] — and
  it needs near-zero tuning, which is the right property for a heterogeneous multi-source corpus.
- **Cross-encoder rerank for precision@k.** First-stage fusion has good recall but mediocre top-k
  precision. A grounding-gated product needs the *top few* passages to actually be the right ones.
  Reranking is **per-path**: on for AI answers, skippable for facet browsing. Note that a hosted
  cross-encoder is a substantial share of the interactive budget on its own, so §8.3 states the latency
  target **per path** rather than as one number, and the reranker bake-off is judged on latency as well
  as nDCG.
- **Parent expansion** gives the generator enough context without sacrificing retrieval precision.
  Because retrieval scores rank *child* chunks while generation runs on the closure, a rerank score is a
  **selection signal only** — it never feeds the confidence surfaced to the user (§7.5).

### 6.3 Model selection

| Role | Choice | Rationale |
|---|---|---|
| **Generation** | **Claude Opus 4.8** `claude-opus-4-8` — 1M context, $5/$25 per MTok | Latest, most capable per the brief; pluggable and version-stamped |
| **Volume tier** | **Claude Haiku 4.5** `claude-haiku-4-5` — $1/$5 per MTok | Snippets, first-pass tags, and the default L2 verification judge |
| **Embedding** | Hosted top-tier multilingual, **Voyage-4-large-class** lead | Chosen by eval bake-off, not asserted; multilingual is a hard requirement |
| **Reranker** | Hosted cross-encoder, **Cohere Rerank 3.5-class** | Best quality/latency balance; pluggable |
| **Residency tier** | **BGE-M3 + BGE-reranker**, self-hosted on the scale-to-zero GPU pool | For tenants who cannot send text to a third-party API |

Model choice is a **criterion, not a vendor bet**: the embedding and reranker winners are decided by
the ADR-019 bake-off on a labelled policy query set, and every choice sits behind a version-stamped
interface so it is reversible via blue/green cutover.

### 6.4 Summarisation and synthesis — technique matched to risk × volume

| Tier | Technique | Why |
|---|---|---|
| **Snippets** *(MVP, highest volume)* | **Extractive-first** — highlight the real passage via its anchor | Minimises hallucination surface exactly where oversight is lowest |
| **Single-doc summary** *(MVP)* | **Hierarchical map-reduce** over parent chunks, citations carried structurally | Handles documents longer than the context window without one lossy mega-prompt |
| **Cross-doc synthesis** *(post-MVP, F9)* | **Agentic**, per-claim attribution, **explicit conflict surfacing** | Policy documents contradict each other — we show the disagreement, we do not average it away |

### 6.5 Query routing

Research is consistent: agentic RAG **trades latency and tokens for faithfulness on hard questions,
and loses on easy ones.** So we route by complexity rather than pick one shape. MVP is single-pass
(correct and fast for the single-document scope); the agentic path — decomposition, multi-hop,
retrieval grading, self-correcting re-query — is reserved for synthesis and hard multi-part
questions, and is post-MVP. **Both paths pass the same L1+L2 gate.**

### 6.6 Quantitative extraction — numbers out of documents, in the shape you asked for *(F14)*

The highest-value repetitive task in policy research is transcribing figures — budget lines,
indicators, survey results, emissions data — out of reports and into a spreadsheet. This is the
feature that compresses it, and it is the **hardest case for the grounding guarantee**, which is why
it gets its own verification layer.

```mermaid
flowchart TB
    ASK["User in chat:<br/>pull the budget figures as a table<br/>with year, sector, amount, units"] --> INF[Infer extraction schema]
    INF --> CONF{Show schema back<br/>user confirms}
    CONF --> RET[Retrieve · table and prose passages ADR-045]
    RET --> EX[Schema-directed extraction<br/>each cell = value · unit · period · basis · anchor]
    EX --> L1X[L1 · anchor validity]
    L1X --> L3X{L3 · exact reconciliation<br/>re-read digits · unit · period<br/>from the source span}
    L3X -- mismatch --> EMPTY[Cell abstains<br/>explicitly empty with a reason]
    L3X -- pass --> NORM{Basis comparable?}
    NORM -- provably lossless --> OUT[Cited table]
    NORM -- unstated or conflicting --> FLAG[Flagged cell<br/>discrepancy surfaced, not harmonised]
    FLAG --> OUT
    EMPTY --> OUT
    OUT --> EXPORT[Chat · or async job → CSV/XLSX<br/>with a provenance column per row]
    style L3X fill:#fff3e0,stroke:#e65100
    style FLAG fill:#fff3e0,stroke:#e65100
    style EMPTY fill:#ffebee,stroke:#c62828
    style OUT fill:#e8f5e9,stroke:#2e7d32
```

Four design rules carry it:

- **The user declares the shape, in chat.** Natural language in, inferred schema back for
  confirmation, then extraction. This reuses ADR-015's existing structured-output mechanism pointed at
  a user-supplied schema rather than a fixed one — it is not new machinery.
- **Every value is a cited datum**, never a bare number: `{value, unit, period, basis, anchor,
  confidence}`, where the anchor resolves to a **table cell** or a prose span.
- **L3 replaces entailment for numerics.** The model does what models are good at — finding and
  organising the right figures. A deterministic layer does what models are bad at — guaranteeing the
  digits are right. Exactly the division of labour L1 already applies to citations.
- **Units are never silently coerced.** Normalise only where the conversion is provably lossless and
  the source states its basis. Where sources disagree or a basis is unstated, **flag the cell**. This
  is the numeric form of ADR-017's conflict rule, and it is the difference between a table a
  researcher can cite in a methods appendix and one that quietly manufactures a comparison across
  incompatible base years.

**Scope follows the MVP boundary honestly.** Single-document extraction ships in **B3**;
**cross-document extraction matrices** — one indicator across many reports — ship with **B5**
alongside F9 synthesis, on the agentic path, because they multiply exactly the basis-mismatch risks
above. Small extractions stream back in the chat turn; large ones become async jobs exporting to
CSV/XLSX **with a provenance column per row**.

**Rights.** Extraction resolves under a dedicated **`extract` predicate profile** (ADR-038) that
requires `may_generate_ai_derivative` *and* consults `redistribution_allowed` — bulk extraction of a
document's data content is the most redistribution-sensitive derivative the platform produces.

### 6.7 Tagging

An explicit policy taxonomy populated by a **hybrid classifier**: cheap embedding nearest-centroid at
scale, LLM few-shot for the nuanced tail, and **confidence-thresholded human review** for the
uncertain few — with librarian corrections feeding back as few-shot exemplars. Tags are versioned, so
a taxonomy change is a re-classification, not a migration.

---

## 7. Application & platform

*Full detail: [`plan/04_application.md`](plan/04_application.md) · ADR-020…026, ADR-038/039.*

### 7.1 Tenancy — isolation strength matched to data sensitivity

| Data class | Mechanism | Why |
|---|---|---|
| **Shared corpus** | One pooled index + mandatory predicates + RLS backstop | Preserves shared-corpus economics; never duplicated per tenant |
| **Relational metadata/rights** | Pooled tables, `tenant_id` on every row, **RLS policies** | Rights joins must be transactional; RLS is the DB-level backstop |
| **Tenant-private uploads and vectors** | **Physical partition per tenant** | Structural isolation and clean per-tenant hard-delete |
| **Cached answers and entitlement decisions** | **Resolved predicate profile is cache-key material**; anchor-tracked for revocation; no cross-tenant semantic matching | A cache is a retrieval store; keying on the query alone serves one tenant's answer to another (ADR-048) |
| **Largest / regulated tenant** | **Dedicated cell** — isolated DB, same images and IaC, in-region | Promotion path with no code fork |

Session context is set **server-side from the authenticated token**, never from client input — a
client cannot claim another tenant. The same rule governs the cache: the key is built from the
**server-resolved entitlement profile**, never from anything the client supplies or from the query text
alone — and profile, not `tenant_id`, is the correct granularity, because two users in one tenant on
different plans have different entitlements.

### 7.2 Identity — buy authN, own authZ

**Buy** enterprise identity (SAML 2.0 + OIDC SSO, SCIM provisioning, MFA, organisation modelling)
from a WorkOS-class provider, with self-hosted Keycloak/Ory as the residency fallback. Institutional
customers *require* SSO for procurement and hand-rolling SAML/SCIM is a multi-quarter DevOps tax on a
commodity.

**Own** authorisation: tenant-scoped RBAC mapping the personas — reader, researcher, librarian,
tenant-admin, platform-admin — through a single centralised authorisation service. Authorisation
encodes *our* rights and entitlements and must stay auditable in one place. It ships as RBAC and is
built ReBAC-ready for collection-level sharing later.

### 7.3 Entitlements — the keystone

One computation, three outputs, many consumers:

| Output | Consumed by |
|---|---|
| **Per-path predicate profile** — `search` / `read` / `ai_generate` / `extract` | Retrieval + the DB session context |
| **Feature grants** | UI capability gating + API authorisation |
| **Quotas / rate budgets** | Metering + gateway rate limits |

Cached with explicit invalidation, stamped into a short-lived request token so retrieval never
re-derives rights ad hoc — and **revalidated at each durable step** for async jobs and open streams,
which outlive any request token (ADR-039).

### 7.4 API — three interaction styles, one contract

**Contract-first REST/JSON described by OpenAPI** is the core surface, versioned by URI major version
with an additive/deprecation policy. **SSE** streams AI answers with far less machinery than websockets —
but it streams **verified claims, not tokens** (ADR-047). The stream carries three event kinds in order:
the **resolved source set** as soon as retrieval completes (hitting first-source < 1s, and giving the
researcher something real and checkable to read immediately), then each **verified claim** with its
anchors as it clears L1 and L2/L3, then completion. Verification is pipelined against generation — the
model produces claim *n+1* while claim *n* is being checked — so the user-visible wait is one claim, not
the whole answer. A claim is never emitted and then withdrawn; an abstaining claim arrives in its
abstention state rather than vanishing. An **async job API** handles ingestion, summaries, re-embedding
and exports — `POST` returns a job id; poll or subscribe. A **BFF/gateway** fronts everything and enforces
authN, the entitlement token, quotas and validation in one place.

Deployed as a **modular monolith** with pre-drawn, extractable seams — ingestion, retrieval, AI,
entitlements, billing, admin — split only when a measured signal fires.

### 7.5 Frontend — the reader *is* the product

The differentiator is *policy corpus × best-in-class AI reading UX*, so the surface where the entire
grounding chain becomes **visible and checkable** is the core of the application.

```mermaid
flowchart LR
    subgraph READER["Document reader — two conformant paths"]
        DOC[Rendered PDF/HTML] --> HL[Anchor-driven highlight overlay<br/>page · bbox · char span]
        TXT[Accessible text mode ADR-049<br/>reflowed · semantic structure<br/>anchors as ARIA landmarks] --> HL
    end
    subgraph ANSWER["AI answer panel"]
        CLAIM[Structured claims] --> CITE[Inline citations · clickable]
        CONF[Surfaced confidence]
        ABS[Abstention state]
        CONFLICT[Source-conflict view · post-MVP]
    end
    CITE -->|scroll-to and highlight exact passage| HL
    RIGHTS[Provenance and rights · always visible]
    style READER fill:#e3f2fd,stroke:#1565c0
    style ANSWER fill:#e8f5e9,stroke:#2e7d32
    style ABS fill:#ffebee,stroke:#c62828
```

**Trust states are designed states, not error states.** Confidence, abstention and source-conflict
render as first-class, legible UI. Honesty is what earns a research audience — a system that says
"insufficient evidence in the available sources" is more trustworthy than one that always answers.
Claims appear **only once verified** (ADR-047), so the panel grows as evidence is confirmed rather than
rewriting itself; surfaced confidence comes from the grounding gate, never from a retrieval or rerank
score, which ranks child chunks and would be quietly misleading here.

**Accessibility is a constraint on the differentiator, not a coat of paint (ADR-049).** A
coordinate-overlay highlight over a frequently-scanned PDF is the single hardest accessibility surface in
this product — and inherently unreadable to a screen reader. So the reader ships **two conformant paths
from the start**: the visual overlay, and a reflowed **accessible text mode** in which the same ADR-010
anchors are exposed as programmatically navigable landmarks rather than pixel geometry. They resolve the
same anchors, so a citation is checkable either way and neither is a degraded fallback. This is
achievable only because passages are already structured and anchors already generational — it is a
design constraint that is nearly free taken in order, and very expensive retrofitted, which is why it
lands with the reader in B2 rather than with the compliance paperwork in B4.

**Admin surfaces** give the human-in-the-loop workflows a real home: the tag-review queue, the
ambiguous-dedup review path, tenant administration, and platform ingestion/quality/cost dashboards.

### 7.6 Platform security — the distinctive risk is content-borne

We ingest **arbitrary third-party PDFs** and accept **tenant uploads**, and both enter a renderer
*and* an LLM prompt. Five layers, matched to where each threat lives:

1. **Ingestion trust boundary** — AV/malware scan, sandboxed network-isolated parsing, strip active
   content, size/type limits, *before* the corpus or any prompt.
2. **Safe output handling** — all ingested text **and** all AI output is untrusted at render:
   context-aware encoding + strict CSP, so a poisoned document cannot XSS the reader.
3. **OWASP LLM Top 10 + ASVS alignment** — prompt injection and RAG poisoning treated as real;
   ingested text is data, never instructions; retrieval predicates limit what can reach generation.
4. **Tenant-aware audit logging** — access, AI operations, admin actions, entitlement changes.
5. **Least-privilege secrets and keys** — encryption at rest and in transit, per-tenant keys
   available for dedicated cells.

---

## 8. Infrastructure, stack & operations

*Full detail: [`plan/05_infra_and_stack.md`](plan/05_infra_and_stack.md) · ADR-027…034.*

### 8.1 Deployment topology

```mermaid
flowchart TB
    subgraph SHARED["Pooled shared plane · primary region"]
        LB[CDN + WAF + load balancer] --> BFF[BFF / gateway]
        BFF --> MONO[Modular monolith · FastAPI]
        MONO --> PG[(PostgreSQL + pgvector + RLS)]
        MONO --> OBJ[(Object store)]
        MONO --> LEX[(FTS/ParadeDB → OpenSearch)]
        MONO --> RED[(Redis · cache + rate limits)]
        MONO -->|enqueue| TMP[Temporal · durable workers]
        MONO --> CLAUDE[Claude API / Claude-on-AWS]
        MONO --> HOSTAI[Hosted embed + rerank]
        MONO --> IDPX[Managed identity]
        MONO --> BILLX[Managed billing]
    end
    subgraph CELL["Dedicated cell · tenant's region"]
        CB[Same images · same IaC · parameterized] --> CPG[(Isolated Postgres · per-tenant KMS)]
        CB --> GPU[Scale-to-zero GPU tier<br/>self-hosted embed + rerank + identity]
    end
    OTEL[(OpenTelemetry + AI/RAG + cost observability)]
    SHARED -.-> OTEL
    CELL -.-> OTEL
    style SHARED fill:#e3f2fd,stroke:#1565c0
    style CELL fill:#fff3e0,stroke:#e65100
```

**Residency is placement, not code.** One primary cloud (AWS lead) with strict portability discipline
— OCI containers, Kubernetes, Terraform, S3-compatible storage, standard Postgres — so a dedicated
cell is a parameter set landing in any region, cloud or on-prem, running the same images.

### 8.2 The stack

Each choice is the **ecosystem default that implements an existing decision**, not a re-litigation.

| Layer | Choice | Realises |
|---|---|---|
| AI / data / ingestion core | **Python 3.12 + FastAPI** | The RAG/parser/eval ecosystem is Python-first; OpenAPI-native |
| Frontend + BFF | **TypeScript + Next.js/React**, PDF.js reader with coordinate overlay, SSE client | The anchor-highlight reader |
| System of record | **Managed PostgreSQL** + pgvector/pgvectorscale + RLS | Transactional rights/tenancy + filtered vector join + DB backstop |
| Vector escape hatch | **Qdrant**, pre-selected | The ~50–100M vector migration |
| Object store | **S3-compatible** | Blobs, parse artifacts, persisted vectors |
| Lexical / facets | **Postgres FTS / ParadeDB → OpenSearch** | Keyword + facets, migrating by trigger |
| Cache + light queue | **Redis** | Entitlement/token cache, rate-limit counters |
| Durable pipeline | **Temporal** | Idempotent, resumable staged ingestion; blue/green re-embedding |
| Generation | **Claude Opus 4.8** lead + **Haiku 4.5** tier | Latest Claude with tiered routing |
| Embedding + rerank | **Voyage-4-large-class + Cohere Rerank 3.5-class**; **BGE-M3 + BGE-reranker** self-hosted | Bake-off winner + residency path |
| Identity | **Managed B2B** + Keycloak/Ory fallback | Buy authN, own authZ |
| Billing | **Managed platform** with usage meters | Hybrid subscription + metered AI |
| IaC + delivery | **Terraform/OpenTofu + Helm + GitHub Actions** | One codebase for plane and cells; enforced gates |
| Telemetry | **OpenTelemetry** + **LLM/RAG-observability layer** | Infra + AI-quality + cost signals |
| Sandboxed ingestion | **gVisor/Firecracker microVM or isolated namespace** | The untrusted-file trust boundary |

**Two languages, on purpose:** the differentiating ML work lives in Python's ecosystem, the
differentiating reader UX in React's.

### 8.3 SLOs and the means to hold them

Latency is stated **per path**, because the paths have genuinely different work in them and one number
hid that. A hosted cross-encoder is a large share of an interactive budget on its own, so a single "search
P95 < 1s" was really a promise about the un-reranked path being quietly extended to the reranked one.

| Signal | Target | How |
|---|---|---|
| Browse / facet search P95 | **< 1s** | Rerank off on this path; entitlement + hot-result cache (profile-keyed, ADR-048) |
| Search-with-rerank P95 | **< 1.5s** | Reranker chosen on latency *and* nDCG; sub-200ms self-hosted candidates evaluated alongside hosted |
| AI — first source | **< 1s** | Retrieval set streamed as soon as it resolves (ADR-047) |
| AI — first verified claim | **< 3s** | Verification pipelined against generation; prompt-cached document context; retrieval sub-budget ≤ 700ms |
| AI — answer complete | **P95 tracked + alerted** | Reported separately; the regenerate-once path carries its own declared allowance |
| Read/search availability | **99.9%** | Stateless pods autoscaled, multi-AZ |
| AI feature failure | **degrade, don't error** | Fall back to extractive or abstain; provider-degradation fallback |
| Retrieval quality | **no regression** | nDCG/MRR gate pre-release + monitored in production |
| **Filtered retrieval recall** | **no regression at realistic selectivity** | recall@k measured **per predicate profile**, incl. a ~1–2% selectivity case (ADR-050); a filtered-recall miss is its own Qdrant migration trigger |
| Cross-tenant isolation | **zero leaks** | Predicates + RLS + **profile-keyed cache**; leak suite as gate and canary |
| Rights-revocation propagation | **within SLO, alerted** | Priority lane + SoR re-check at generation + **cache invalidation by anchor** |
| Accessibility conformance | **WCAG 2.2 AA, ACR current** | Automated a11y checks in CI; ACR refreshed on reader changes (ADR-049) |
| DR | **RPO ≤ 15 min · RTO ≤ a few hours** | SoR PITR; derived stores rebuilt by bulk load |

**Scaling is a set of pre-committed triggers:** vectors → Qdrant at ~50–100M **or on a filtered-recall
miss, whichever fires first** (ADR-050 — quality can break long before scale does, and only one of those
was previously being watched); lexical → OpenSearch on facet load; monolith → services only when a
measured signal fires, with ingestion and AI workers the first candidates and entitlements staying
in-process for correctness latency.

### 8.4 Observability

The product's real health signals are **grounding quality, tenant isolation and per-tenant cost** —
not CPU and latency. So alongside OpenTelemetry infrastructure metrics, an **AI/RAG-observability
layer** traces every AI request end-to-end: retrieval set → reranked passages → structured claims →
L1/L2 outcome → abstention → model and token usage. That single trace feeds **both** the eval harness
and the cost telemetry. Tenant-aware audit logging is an operational and forensic surface.

**Disaster recovery follows from the architecture rather than fighting it:** back up the system of
record with point-in-time recovery; rebuild derived stores from persisted artifacts. Because vectors
are durable artifacts (ADR-037), that rebuild is a bulk load whose duration we control.

---

## 9. The four release gates — the operational spine

These are not tooling. They are the operational form of "tenant isolation and AI correctness *are*
the product — and the product must be buyable," and they are **pipeline-enforced with no manual override**.

```mermaid
flowchart LR
    BUILD[Build + unit tests] --> G1{Cross-tenant isolation<br/>every cross-tenant query, retrieval<br/>and CACHE READ returns nothing}
    G1 --> G2{Entitlement correctness<br/>identity x plan ∩ rights<br/>per predicate profile}
    G2 --> G3{Retrieval + generation evals<br/>nDCG/MRR · FILTERED RECALL<br/>citation validity · faithfulness<br/>abstention · never-retract}
    G3 --> G4{Accessibility + assurance<br/>WCAG 2.2 AA checks · ACR current<br/>audit evidence intact}
    G4 --> DEPLOY[Progressive canary deploy<br/>SLO-triggered rollback]
    BG[Blue/green index and model cutover<br/>eval-gated] -.-> DEPLOY
    G1 -.doubles as.-> CANARY[Production canary]
    G2 -.doubles as.-> CANARY
    style G1 fill:#fff3e0,stroke:#e65100
    style G2 fill:#fff3e0,stroke:#e65100
    style G3 fill:#fff3e0,stroke:#e65100
    style G4 fill:#fff3e0,stroke:#e65100
    style DEPLOY fill:#e8f5e9,stroke:#2e7d32
```

| Gate | Asserts | Added by the coherency review | Added by the Phase 7 benchmark |
|---|---|---|---|
| **Cross-tenant isolation** | No query, retrieval **or cache read** returns a foreign tenant's rows | **Rights-revocation propagation** case (ADR-039) | **Cache-key collision, cache poisoning, revocation-invalidates-cache** (ADR-048) |
| **Entitlement correctness** | The `(identity × plan) ∩ rights` intersection is right | **Per-profile** cases — notably that `ai_generate` refuses readable-but-non-derivable passages (ADR-038) | — |
| **Retrieval + generation evals** | No embedding/fusion/reranker/prompt/model change ships without beating baseline | **Supplied-context closure** regression case; abstention-rate as the canary metric (ADR-035) | **recall@k under each predicate profile** (ADR-050); **claim never rendered before it passes** (ADR-047); **no anchor resolves into generated context** (ADR-051) |
| **Accessibility + assurance** *(new)* | The product stays shippable to its market: automated WCAG 2.2 AA checks pass, the ACR is current against the shipped reader, and audit evidence is unbroken | — | **The whole gate** (ADR-049) |

**Why assurance earns a gate rather than a checklist.** SOC 2 evidence is only cheap if it accrues
continuously from controls that already exist — and an accessibility conformance report is only true of
the build it was written against. Both decay silently between releases, which is exactly the property that
makes something a gate rather than a document.

A gate that is not wired into an un-bypassable pipeline is a hope. Three environments — dev, staging,
production — are provisioned from **one IaC codebase**, parameterised per environment and per cell,
so a dedicated cell is a parameter set rather than a bespoke build. That same IaC discipline is what makes
the fourth gate affordable: change management and environment provenance are already evidence, and only
needed mapping to a framework.

---

## 10. Cost model & unit economics

*2026 list prices, re-verified 2026-07-21 against the Anthropic model catalogue. **Vendor prices move
— re-verify before committing to a price sheet.***

### 10.1 The shape

**AI generation is the dominant, variable driver. Everything else is small and largely fixed.**

| Operation | Rough unit cost | Basis |
|---|---|---|
| Grounded single-doc AI answer, Opus 4.8 | **~$0.04–0.08** | Few-k input incl. L2 verification + sub-k output at $5/$25 per MTok; rerank ~$0.001 |
| Same answer, Haiku-routed or cache-hit | **~$0.01** | Haiku 4.5 at $1/$5 per MTok; cached document context at ~0.1× |
| Snippet / first-pass tag, Haiku, high volume | **≪ $0.01** | Extractive-first + Haiku routing |
| Full corpus re-embed | **~$120 / 100k docs · ~$1.2k / 1M docs** | Voyage-4-large-class $0.12/M, ~10k tok/doc — **one-time per model version**, not per query |
| Contextual augmentation (ADR-051) | **one-time per parse generation** | Haiku tier, **prompt-cached** over the parent document and run via the **Batch API** — the two levers §10.2 already commits to. A per-*ingestion* cost, never a per-query one; regeneration re-runs `context → embed → index` only |
| Vector storage at 10×, ~100M vectors | **hundreds of GB** | int8/Matryoshka 1024-dim — the *trigger* to move to Qdrant, not a runaway cost |
| Reranker call | **~$0.001/search** | Self-host tier removes the per-call fee |
| Managed identity | **~$100–125 per enterprise connection/month** | Laddering down with volume |

### 10.2 The levers, in priority order

1. **Model routing** — Haiku tier for high-volume low-risk work, Opus reserved for grounded answers,
   summaries and later synthesis. The single biggest lever.
2. **Prompt caching** — repeated Q&A over the same document pays cache-read (~0.1×) on the large
   context block instead of full input.
3. **Batch API + off-peak** for non-interactive work — bulk summarisation, re-tagging, eval runs — at
   ~50% off.
4. **Embedding thrift** — Matryoshka truncation + int8/binary quantisation; re-embed only changed
   content by content hash; batch-tier pricing.
5. **Scale-to-zero GPU** — no idle cost until a residency tenant is active.
6. **Tiered storage** for cold blobs, audit logs and superseded parse generations.

**Every lever leaves the correctness floor untouched.** Opus stays on the answers that need it; L1 and
L2 are never skipped to save money.

### 10.3 Two implementation notes the review surfaced

- **Prompt caching has a minimum.** On Opus 4.8 the minimum cacheable prefix is **4,096 tokens** —
  below that, a `cache_control` marker silently does nothing. The ~0.1× cache-read assumption
  therefore only holds for genuinely large document-context blocks. Short-context answers should be
  costed at full input rate, and the caching lever is a *long-document* optimisation. Cache writes
  cost 1.25× at the 5-minute TTL, so a cached block needs at least two reads to pay for itself.
- **The L2 judge is a cost line, not a rounding error.** L2 entailment runs per decomposed claim, so a
  ten-claim answer means roughly ten judge calls. The verification judge therefore runs on the **Haiku
  tier**, escalating to Opus only for claims scoring inside a borderline band around the threshold
  (ADR-043). On the Opus tier, verification would dominate the per-answer cost the table above models.

### 10.4 1× versus 10×

At **1×** (internal MVP) cost is dominated by the fixed plane — Kubernetes, Postgres, observability,
identity — plus modest internal AI usage; embedding is a one-time few hundred dollars.

At **10×** (20+ tenants, millions of documents, 10× QPS) **AI generation scales super-linearly with
usage** while storage, embedding and infrastructure scale sub-linearly. That is the only line that can
break margin, and it is the line every lever targets.

**Pricing rule:** the metered-AI unit price must sit **above the routed per-answer cost with margin**;
the institutional subscription covers the fixed plane. Per-tenant dashboards reconcile spend to the
meter — keyed on the **acting** tenant (ADR-038) — so a heavy-AI tenant is visible and priced, never
silently subsidised.

---

## 11. Delivery roadmap

Dependency-ordered, internal-first, **relative** — exact durations depend on team and budget. Post-MVP
items are **promoted by explicit triggers**, not built speculatively.

```mermaid
flowchart LR
    B0[B0 Foundations<br/>infra · IaC + gates · schema + RLS<br/>entitlements + identity · obs + eval scaffold] --> B1
    B1[B1 Ingestion and corpus<br/>Temporal pipeline · parse/OCR/dedup<br/>chunk/anchor · embed/index] --> B2
    B2[B2 Search and read<br/>hybrid → RRF → rerank → parent<br/>facets · anchor-highlight reader] --> B3
    B3[B3 Grounded single-doc AI = MVP<br/>cited summary + Q&A · L1+L2 gate<br/>abstention · INTERNAL-FIRST] --> B4
    B4[B4 SaaS hardening + external<br/>billing + quotas · SSO/SCIM at scale<br/>full security + pen-test · alerts · upload GA] --> B5
    B5[B5 Synthesis and scale · POST-MVP<br/>F9 synthesis + conflict UI · F11 auto-tag<br/>self-serve billing · F12 ReBAC<br/>dedicated cell · service extraction · F10 graph]
    style B3 fill:#e8f5e9,stroke:#2e7d32
    style B5 fill:#fff3e0,stroke:#e65100
```

| Phase | Delivers | Realises |
|---|---|---|
| **B0 Foundations** | Infra + IaC with the **four** mandatory gates wired; four-level schema + RLS; Entitlements service + managed identity; observability and eval-harness scaffold. **Compliance track opens: control mapping to SOC 2 TSC, subprocessor register, DPA template, retention/deletion policy, no-training commitment** | ADR-006/019/020/021/022/027/028/031/033/**049** — ***nothing user-facing ships until the gates exist*** |
| **B1 Ingestion** | Staged pipeline on Temporal — parse/OCR/VLM, MinHash/LSH dedup, hierarchical anchored chunking, **contextual augmentation**, embed + persist + index — for open and tenant-private channels. **Table passages with cell anchors; `numeric_density` escalation** | ADR-009/010/011/014/036/037/**045**/**051** |
| **B2 Search & read** | Hybrid retrieval → RRF → rerank → parent expansion, over augmented chunks; **filtered-recall eval slice live**; faceting; anchor-highlight reader with provenance and rights *(F1–F3, F6)*. **Cell-level highlighting. Accessible text-mode reading path + published VPAT/ACR against WCAG 2.2 AA** | ADR-013/018/025/**045**/**049**/**050** |
| **B3 Grounded single-doc AI — the MVP boundary** | Cited summary + Q&A under the full L1+L2 gate, **streamed claim-by-claim after verification**; abstention and confidence UX; extractive snippets; Haiku-tier routing. **Single-document quantitative extraction with L3 reconciliation and CSV/XLSX export *(F14)***. **Internal WIT/LUMS first** | ADR-005/015/017/019/035/039/**046**/**047** |
| **B4 SaaS hardening & first external tenants** | Billing metering + quotas; SSO/SCIM at scale; full security posture + first external pen-test; **SOC 2 Type II observation window complete; EU AI Act Art. 50 disclosures live**; saved searches/alerts *(F7)*; tenant-private upload GA *(F8)* | ADR-021/023/026/038/**049** |
| **B5 Synthesis & scale — trigger-promoted** | Agentic cross-doc synthesis + source-conflict UI *(F9)*; **cross-document extraction matrices *(F14 cross-doc)***; full auto-tagging *(F11)*; self-serve billing UI; ReBAC sharing *(F12)*; dedicated-cell provisioning; monolith→services extraction; citation graph *(F10)* | ADR-016/017/020/021/030/**046** — each on a named trigger |

**Promotion triggers for B5:** a regulated or large tenant arriving *(dedicated cell)* · a measured
scaling/ownership/blast-radius signal *(service extraction)* · ~50–100M vectors *(Qdrant)* · facet load
*(OpenSearch)* · internal quality bars met *(external onboarding)*.

---

## 12. Risk register

**L** = likelihood, **I** = impact.

| # | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R1 | **Cross-tenant / cross-rights leak** | L | **H** | Denormalised predicates + RLS defence-in-depth; leak tests as hard gate **and** production canary; private data partitioned; cells for regulated tenants; **bounded revocation propagation + SoR re-check at generation** (ADR-039) |
| R2 | **Wrong citation / hallucination ships** | M | **H** | L1+L2 grounding gate + regenerate-then-abstain; two-tier eval gate; grounding quality monitored in production; **closure rule prevents both false abstention and blunt citations** (ADR-035) |
| R3 | **AI cost blow-up at 10×** | M | **H** | Model routing + prompt caching + Batch API; metered price above cost; per-tenant dashboards **keyed on the acting tenant** (ADR-038) |
| R4 | **Parsing failure cascade** | M | M | Tiered layout-first parse with OCR/VLM fallback; staged idempotent artifacts; parse quality is an eval target; **re-parse is safe via anchor generations** (ADR-036) |
| R5 | **Prompt injection / RAG poisoning / malware via uploads** | M | **H** | Sandboxed network-isolated ingestion + AV; untrusted-text guardrail; encoded output + CSP; OWASP-LLM/ASVS cadence |
| R6 | **Vector-scale wall** past ~50–100M vectors | M | M | Retrieval interface + pre-committed Qdrant escape hatch + trigger metric; **migration is a bulk load, not a re-embed** (ADR-037) |
| R7 | **Vendor dependency / price shift** | M | M | Everything pluggable and version-stamped; self-host tiers for AI and identity; portable substrate |
| R8 | **Data-residency mandate** blocks hosted AI/identity | M | M | Dedicated cell + self-hosted AI + self-hosted identity, placed in-region — a *deployment* change |
| R9 | **Delivery over-reach** — synthesis/billing before quality | M | M | Internal-first, dependency-ordered roadmap; post-MVP items trigger-promoted |
| R10 | **Eval-set rot** | M | M | Versioned golden files + periodic human re-audit; LLM judges calibrated to a human-audited set |
| R11 | **Entitlement drift** | L | **H** | Single central authority computed once; entitlement-correctness tests as a gate; **per-path profiles remove caller discretion** (ADR-038) |
| R12 | **DR gap** — slow derived-store rebuild breaches RTO | L | M | SoR PITR; **persisted vectors make rebuild I/O-bound rather than inference-bound** (ADR-037) |
| R13 | **Wrong number extracted** — OCR digit confusion, lost table headers, or a silently mismatched unit or base year propagating into a researcher's spreadsheet | M | **H** | Table passages keep headers and are never split (ADR-045); **L3 exact reconciliation** replaces entailment for numerics, mismatches abstain (ADR-046); no silent unit coercion — discrepancies are flagged cells; `numeric_density` escalates parse tier (ADR-041); exact-match numeric eval slice (ADR-040) |
| R14 | **Cross-tenant leak via the answer cache** — a store introduced for latency that sat outside every isolation defence | L | **H** | Predicate profile is cache-key material, not a check around it; no cross-tenant semantic matching; anchor-tracked invalidation on revocation; cache cases in the leak gate **and** as production canaries (ADR-048) |
| R15 | **Silent filtered-recall degradation** — entitlement predicates quietly shrink the candidate set, so constrained tenants get worse results with no error, no alert and no gate failure | M | **H** | Iterative index scans; control fields drive index *selection* not post-filtering; **recall@k measured per predicate profile** incl. a harsh-selectivity case; filtered-recall miss is its own migration trigger (ADR-050) |
| R16 | **Procurement blocked on assurance or accessibility** — the platform is correct but cannot complete a university or government purchasing cycle | **M** | **H** | Compliance track from B0 so SOC 2 evidence accrues rather than being reconstructed; accessible reading path shipped *with* the reader in B2 plus a published ACR; explicit FedRAMP scope decision; assurance as a release gate so neither decays between releases (ADR-049) |

**Top four by exposure:** R1 (leak), R2 (wrong citation), R5 (content-borne attack), R13 (wrong
number). All four carry defence-in-depth *and* a release gate — reflecting that trust and isolation
are the moat. R13 ranks with them deliberately: a wrong number is *more* damaging than a wrong prose
claim, because it gets copied into a spreadsheet and propagated without anyone re-reading the source.

**R14–R16 were added by the Phase 7 external benchmark**, and two of them share an instructive property:
R14 and R15 are **failures with no symptom**. A leaking cache returns a plausible answer; a filtered index
returns plausible results. Neither raises an error, fails a gate, or shows up on a latency dashboard —
which is precisely why each is now attached to a measurement rather than to a mitigation alone. R16 is
different in kind: it is the only risk in this register whose impact is commercial rather than technical,
and it was previously invisible because the plan measured itself against engineering criteria only.

---

## 13. Coherency review — method, findings, verdict

### 13.1 Method

Phase 6 traced each of the four cross-cutting chains link by link, asking of every hand-off: **does a
named ADR own this link, and do the producer and consumer agree on the contract?** Volatile external
facts the plan depends on — Claude model IDs, pricing, caching economics — were re-verified against
the current Anthropic model catalogue rather than carried forward on trust.

### 13.2 Chain verification

| Chain | Links traced | Verdict |
|---|---|---|
| **A · Access correctness** | identity → RBAC → entitlements → predicates → retrieval filter → RLS → stores → gates | ✅ Closes — **2 seams found and closed** (ADR-038, ADR-039); **1 store found outside the chain in Phase 7** (ADR-048) |
| **B · Grounding** | anchors → retrieval → parent expansion → structured claims → L1 → L2 → abstain → reader highlight | ✅ Closes — **1 blocking ambiguity found and resolved** (ADR-035); **1 contradiction with the transport found in Phase 7** (ADR-047) |
| **C · Evolvability** | rebuildable stores → blue/green → eval gate → triggers → DR | ✅ Closes — **2 seams found and closed** (ADR-036, ADR-037) |
| **D · Economics** | meter → levers → traces → dashboards → pricing | ✅ Closes — **1 attribution defect found and corrected** (ADR-038) |
| **E · Content residency** *(added Phase 7)* | enumeration of every place controlled content rests: SoR → object store → indexes → cache → prompts → eval set → exports → audit → traces | ⚠️ **1 cell open** — AI-observability traces (I7, backlog) |

### 13.3 ADR consistency

**ADR-001…034 are internally consistent. None is superseded, deprecated, or in conflict.** Each phase
*implemented* the prior phase's deferrals rather than revising them:

- ADR-004's correctness requirement → operationalised by ADR-015 and ADR-019.
- ADR-011's deferred model choice → resolved by ADR-014 within the shape ADR-011 fixed.
- ADR-012's deferred enforcement mechanism → resolved by ADR-020 (RLS) and ADR-022 (value source).
- ADR-024's deferred service-extraction decision → resolved by ADR-030's metric trigger.
- ADR-019/020/022's separately declared gates → given an un-bypassable mechanism by ADR-031.
- ADR-007's rebuildable rule → became ADR-033's DR strategy.

The one candidate refresh — ADR-014's lead embedding candidate moving **Voyage-3-large → Voyage-4-large**
— sits *inside* ADR-014's existing eval-bake-off criterion. It is recorded as a candidate note, not a
decision change. That mechanism working as designed is itself evidence the pluggability discipline holds.

### 13.4 The five seams, and why they mattered

Each was a place where **two ADRs each assumed the other owned a rule**. None contradicted an existing
decision; each left a chain open. All five are now closed by ADR-035…039.

| # | Seam | Consequence had it shipped |
|---|---|---|
| **1** | **L1's "retrieved set" was undefined** where retrieval returns *child* chunks but generation runs on *parent* chunks | The sharpest finding. Read one way, **every answer fails L1 and abstains**; read the other, citations degrade to whole sections and the highlight — the differentiator — goes blunt. → **ADR-035** |
| **2** | **Anchors called "immutable" while re-parsing is planned and encouraged** | Improving the parser would silently invalidate every citation a researcher had already exported, or worse, resolve it to *different text at the same offsets* — the fatal failure arriving through the back door of a quality improvement. → **ADR-036** |
| **3** | **"Rebuild, don't back up" was safe only before the Qdrant migration** | Vectors live inside the PITR-backed Postgres today. Post-migration, "rebuild" silently means re-embedding the whole corpus — a four-figure bill and an RTO bound by a vendor's inference throughput, at exactly the scale where the RTO commitment matters most. → **ADR-037** |
| **4** | **`tenant_scope` was doing two incompatible jobs** — document visibility *and* cost attribution | Tenant B querying the shared corpus produces passages scoped `shared`, so their AI spend attributes to *nobody*. The per-tenant dashboards and the margin protection that justify the hybrid pricing model would be blind to the usage that actually drives cost. → **ADR-038** |
| **5** | **Rights-change staleness had no bound and no owner**, and worker-plane execution had no session-context rule | An unbounded window in which the platform can serve licensed full text — or generate a derivative it no longer has the right to generate. A *legal* exposure, invisible because nothing measured the lag. → **ADR-039** |

### 13.5 Two implementation notes, no ADR required

- **Eval corpora must be shared-corpus or synthetic, never tenant-private.** The labelled retrieval set
  and golden generation files run inside CI and are versioned in the repository; sourcing them from
  tenant-private content would export that content into the build system. *Now carried into ADR-040,
  which additionally stores only anchors rather than passage text — so the eval set carries no licensed
  content either.*
- **Prompt caching's 4,096-token minimum on Opus 4.8** bounds where the caching lever applies — see
  §10.3.

### 13.6 Phase 7 — the external benchmark, and what the method missed

Phase 6 asked *"is this plan consistent with itself?"* and answered yes. Phase 7 asked two questions it
could not ask of itself — *"is this current against 2025–26 practice?"* and *"can the named market
actually buy it?"* — and found five Critical gaps, now closed as ADR-047…051. Full findings, including
those rated Important and Nice-to-have that were **deliberately not decided**, are in
[`GAP_ANALYSIS.md`](GAP_ANALYSIS.md).

| # | Gap | Kind | Closed by |
|---|---|---|---|
| **1** | **Token-by-token streaming contradicts the L1/L2 gate.** ADR-024 promised streamed tokens under a <3s first-token target; ADR-015/043/046 verify *per completed claim*. Streaming tokens necessarily renders unverified text; buffering the answer misses the target. Both commitments were individually correct and jointly impossible | **Contradiction** | **047** |
| **2** | **The answer cache stood outside every isolation defence.** ADR-012 requires control fields to travel into every store outside the SoR; the cache was the one store where the rule was never applied, so a query-keyed entry returns one tenant's grounded answer to another | **Unowned component** | **048** |
| **3** | **No assurance or accessibility posture** for a product sold to universities and government agencies — no SOC 2 path, no ACR, no DPA or subprocessor register, and "WCAG-aware" as an NFR | **Missing workstream** | **049** |
| **4** | **Filtered vector recall was assumed, never measured.** ADR-008's "filtering is essentially free" over-states pgvector's behaviour; selective entitlement predicates degrade recall **silently**, and no eval named a predicate profile | **Over-stated premise** | **050** |
| **5** | **Retrieval sat at the 2024 ceiling.** Contextual chunk augmentation — the largest published gain available to this stack, and unusually well suited to grey literature — was absent, while the cost levers that make it affordable were already committed | **Quality gap vs. state of the art** | **051** |

**The method had a blind spot, and it is worth naming.** Phase 6 traced *chains* and verified hand-offs
between ADRs. That is a sound way to find seams between components, and it found five. It is
**structurally unable** to find a component that is present in the plan and belongs to *no* chain — such a
component has no hand-off to inspect. Two existed, both handling controlled content: the answer cache
(finding 2, now closed) and the AI-observability layer (finding I7, open). §4.5's **Chain E** exists to
make that class of gap findable by enumeration rather than by tracing, and it is a standing artifact: a
new component that touches passage text, generated derivatives of it, or prompts must appear in that table
with a named ADR before it ships.

Two of the five gaps also share a property worth carrying forward: findings 2 and 4 are **failures with no
symptom**. Both return plausible output, raise no error, fail no gate, and move no latency metric. That is
why each is closed with a *measurement* rather than only a mitigation — and why the abstention SLI
(ADR-043) turns out to have been the right instinct applied to one case out of several.

### 13.7 Implementation readiness

| Criterion | Status |
|---|---|
| Every layer has concrete technology selected with rationale | ✅ ADR-029 |
| Every deferred decision from an earlier phase is resolved | ✅ Verified above |
| The four guarantees close end-to-end with a named owner per link | ✅ After ADR-035…039 |
| Release gates have an enforcement mechanism, not just a declaration | ✅ ADR-031, non-bypassable |
| Scaling and promotion are triggers, not guesses | ✅ ADR-008/030/034 |
| Build sequence is dependency-ordered with a defined MVP boundary | ✅ ADR-034, B3 |
| The one critical-path open question is answered | ✅ ADR-040 — see §14.1 |
| Remaining open questions block *values*, not *architecture* | ✅ Each has a working assumption — §14.2 |
| Every guarantee holds through its **transport**, not only in the abstract | ✅ After ADR-047 |
| Every component touching controlled content appears in a chain | ✅ After ADR-048 and §4.5's Chain E — **one cell open and tracked** (I7) |
| Load-bearing quality properties are **measured**, not assumed | ✅ After ADR-050 |
| The plan is current against external practice, not only internally consistent | ✅ Phase 7 — §13.6 |
| The product can complete a purchasing cycle in its named market | ✅ After ADR-049 — track opens in B0 |

**Verdict: implementation-ready.** A team can begin B0 immediately. The technical open questions are
resolved as ADR-040…044; the remainder are institutional and commercial facts, each with a working
assumption and a documented consequence if it turns out wrong. None blocks the architecture, and the
only one that was ever on the critical path — the labelled eval set — is now a staffing task rather
than a decision.

Phase 7 does not change that verdict, and it is worth being precise about why. Four of its five Critical
findings were absorbed **without altering a single prior decision**: ADR-047 resolves a contradiction
between two ADRs rather than choosing between them, ADR-048 extends an existing rule to a store that had
escaped it, ADR-050 corrects a *rationale* while leaving the choice it defended intact, and ADR-051 slots
into ADR-009's staged-artifact model with no structural change at all. That the plan absorbed four
external corrections this cleanly is itself evidence the data and access architectures are sound. The
fifth, ADR-049, is genuinely new work — and it is new because the plan had been measured against
engineering criteria only.

---

## 14. Open questions — resolved and remaining

The questions split cleanly into two kinds, and the distinction matters more than the list.

**Technical trade-offs** are decided here (§14.1) as ADR-040…044. Their constraints were already on
disk; waiting on a user answer would have stalled the build for no information gain. Each carries an
explicit revisit trigger, so a later answer refines rather than reverses.

**Institutional and business facts** are *not* decided (§14.2). Nobody can derive what institution WIT
is, which regulators bind a tenant, or what a seat should cost. Inventing them would put fabricated
premises into a document that every later phase reasons against — a far worse outcome than an
acknowledged gap. Each carries a **working assumption** so B0 can proceed, plus what changes if the
assumption is wrong.

### 14.1 Resolved — technical decisions

| # | Question | Decision | ADR | Revisit when |
|---|---|---|---|---|
| **10** | **Labelled eval set — who curates it?** | **Domain panel** of 2–3 practising policy researchers, coordinated by the **librarian**; engineering builds tooling and writes no labels. **150 queries in two waves** — 50 to unblock the bake-off, +100 to stabilise the gate — plus **60 golden answers incl. ~15 no-answer cases**. **Pooled, graded judging** `0–3`. Stored as `(query, anchor, parse_version, grade)` — **anchors, never passage text**. Shared corpus only. | **040** | Systems separate by less than noise · new retriever enters the pool · judge κ < 0.6 |
| **9** | **Parse quality bar / budget** | **Local open parser as the default tier** for everything, on the existing worker plane. **Confidence-triggered escalation** to cloud document-AI, **capped VLM residual**, both under a page-percentage budget with an alarm. Private and residency-bound content **never escalates** — it fails to a review queue. | **041** | Escalation rate exceeds budget · local parser reaches cloud-tier table accuracy |
| **11** | **Policy taxonomy source** | **Adopt** an OECD/IGO-derived scheme as the **spine**, **extend** with a thin marked local layer, **never fork**. **Two levels** exposed as MVP facets. | **042** | Q#1 lands *(populate the local layer)* · analytics show filtering below level two |
| **12** | **Abstention posture & AI cost tolerance** | **Conservative at internal-first launch**, relaxed **only against measured abstention-correctness data**. **L2 judge on the Haiku tier** with borderline-band escalation to Opus. **Abstention rate is a two-sided SLI** — alerts on both bounds. | **043** | False abstentions dominate true ones · verification exceeds its cost share |
| **4 + 6** | **Crawl vs. licence · corpus breadth** | **Curated-deep first** with **self-built adapters** for open sources. **Broaden by trigger.** A licensed feed is a **supplement, never the core index**. | **044** | Quality bars met and tenants ask outside the set · a licence beats adapter cost |

**Why #10's design is the one that unblocks everything.** Eval sets are rarely built because the task
reads as unbounded — *"label the corpus."* Pooled judging makes it finite: run the candidate
retrievers, union their top-k, and the panel grades twenty passages instead of searching millions.
That is roughly **3,000 judgements, ~17 person-hours, ~6 hours each across three people** — schedulable
work, not a project. Two waves mean the bake-off starts after wave 1 rather than after the whole set.
And because judgements reference **ADR-010 anchors rather than passage text**, the eval set contains no
licensed content — so it lives in the repository and runs in CI with no redistribution problem. The
anchors pin an ADR-036 parse generation, so a re-parse re-maps labels instead of invalidating them.

Three composition choices are load-bearing rather than cosmetic: **~15% entity/acronym-heavy queries**
are the case pure-vector retrieval fails, so they are what proves the hybrid earns its cost; **~10%
non-English** is the only thing that actually tests ADR-014's multilingual requirement; and **~10%
deliberately unanswerable** queries are what make abstention correctness measurable at all — most eval
sets omit them and consequently cannot tell a working grounding gate from a disabled one.

### 14.2 Remaining — facts only you can supply

Each has a **working assumption** that lets B0 proceed. None blocks starting.

| # | Question | Working assumption | If the assumption is wrong |
|---|---|---|---|
| **1** | **"WIT" identity, scale, discipline focus** | Treated as a peer research institution comparable to LUMS; personas weighted evenly; taxonomy local layer left empty | Populate ADR-042's local layer; re-weight the ADR-040 query mix toward the real discipline focus. **Cheap — both are late-binding by design** |
| **2 / 8** | **Residency regimes · is there a tenant that legally cannot use a third-party AI API?** | **No hard-residency tenant at MVP.** Shared plane in one region; self-hosted AI tier and dedicated cell stay **shape-only** | Stand up the GPU tier and provision a cell — **deployment work, not architecture** (ADR-020/027). Cost, not redesign |
| **3** | **Existing licensed content** | The licensed channel is **modelled but unpopulated** at MVP; launch runs on open sources + tenant-private | Populate the channel — ingestion configuration, since ADR-003's rights model already carries it |
| **5** | **Budget, team size, timeline** | B0–B5 stays **relative and dependency-ordered**, no absolute dates | Convert the sequence to a calendar. ADR-041 was deliberately designed so the budget-sensitive share of parse cost stays small either way |
| **7 / 13** | **Plan tiers and pricing** | Structure fixed *(hybrid subscription + metered AI + quotas)*; **price points not set**. **The cost model does give you the floor** — see below | Set the points. Nothing architectural changes; the meter and quota machinery are price-agnostic |
| **14** | **Identity provider choice + budget** | A **WorkOS-class managed provider**, behind the ADR-021 abstraction so the pick is reversible | Swap the provider, or self-host if #2/#8 forces it. The abstraction is what makes this a configuration change |
| **15** | **Which tenants need a dedicated cell at launch** | **None.** Cell provisioning stays in B5, trigger-promoted | Promote cell provisioning into B4. The IaC already builds cells as a parameter set (ADR-031) |

**On pricing (#7/13) — what the architecture *can* tell you.** The cost model fixes the **floor**
even though it cannot fix your price: a grounded answer costs **~$0.04–0.08 on Opus 4.8**, dropping
toward **~$0.01** when Haiku-routed or cache-hit. The metered-AI price must clear the *routed* cost
with margin, so a defensible starting point is a **2–3× markup on the blended per-answer cost**, sold
as bundled credits rather than per-call — institutional buyers price-shop on predictability, not unit
price. The institutional subscription should cover the fixed plane: Kubernetes, Postgres,
observability, and the per-connection identity fee of **~$100–125 per enterprise connection per
month**. Those are the constraints; the point on the curve is a commercial call.

> **Nothing here is on the critical path any more.** Open question #10 was, and it is now answered
> (ADR-040). What #10 still needs is not a decision but **people**: two or three policy researchers and
> a librarian, for roughly six hours each. **That recruitment is the one thing worth starting this
> week** — it runs in parallel with all of B0 and gates the wave-1 bake-off at the end of B1.

---

## 15. ADR index

All 51 decisions, in order. Full argumentation — options considered, why each won, consequences
accepted — is in [`plan/decisions/ADR.md`](plan/decisions/ADR.md). **All Accepted; none superseded.**

**Phase 1 — Requirements & positioning**
| # | Decision |
|---|---|
| 001 | One multi-tenant platform serves internal WIT/LUMS and external subscribers |
| 002 | Position as a policy/grey-literature discovery platform, not a general academic search engine |
| 003 | Hybrid corpus acquisition — open + licensed/partner + tenant-private, rights per document |
| 004 | AI correctness is a release gate — no ungrounded generative output ships |
| 005 | MVP = search + read + grounded single-document AI, internal-tenant first |

**Phase 2 — Data architecture**
| # | Decision |
|---|---|
| 006 | Canonical model is a 4-level hierarchy — Work → Document → Manifestation → Passage |
| 007 | Polyglot persistence, Postgres as system of record, all derived stores rebuildable |
| 008 | pgvector behind a retrieval interface, with a planned escape hatch to a dedicated store |
| 009 | Staged, idempotent ingestion with content-hash artifacts and MinHash/LSH dedup |
| 010 | Structure-aware hierarchical chunking with immutable passage anchors |
| 011 | Pluggable, version-stamped embeddings with blue/green re-embedding; hybrid retrieval |
| 012 | Rights + tenancy threaded to passage/vector level, enforced as mandatory query predicates |

**Phase 3 — AI/ML architecture**
| # | Decision |
|---|---|
| 013 | Multi-stage ranking — filtered hybrid → RRF → cross-encoder rerank → parent expansion |
| 014 | Embedding model — hosted top-tier multilingual default, BGE-M3 residency path, chosen by bake-off |
| 015 | Grounded generation with a dual citation-correctness gate; abstain on failure |
| 016 | Query-complexity routing — single-pass for MVP, agentic reserved for synthesis |
| 017 | Tiered summarisation — extractive snippets, map-reduce single-doc, attributed synthesis with conflict surfacing |
| 018 | Auto-tagging — policy taxonomy + hybrid classifier + confidence-thresholded human review |
| 019 | Two-tier eval harness as the release gate; latest Claude with tiered fallback; ingested text is untrusted |

**Phase 4 — Application & platform**
| # | Decision |
|---|---|
| 020 | Tenant isolation — pooled + Postgres RLS defence-in-depth, private data partitioned, dedicated-cell path |
| 021 | Identity — buy managed B2B authN, own policy-based authZ, ReBAC-ready |
| 022 | A central Entitlements service is the single authority for access decisions |
| 023 | Subscriptions — hybrid institutional plans + metered AI usage on a managed billing platform |
| 024 | API — contract-first REST/OpenAPI + SSE + async jobs behind a BFF; modular monolith |
| 025 | Frontend — reader-centric app where citations, abstention, confidence and conflict are first-class states |
| 026 | Platform security — ingestion trust boundary, safe output handling, OWASP-LLM/ASVS, audit, least privilege |

**Phase 5 — Infrastructure, delivery & economics**
| # | Decision |
|---|---|
| 027 | Cloud & region — single primary cloud with portability discipline; cells placed in-region |
| 028 | Runtime — managed Kubernetes + durable async-worker plane + on-demand GPU tier |
| 029 | Concrete tech stack across every layer |
| 030 | Scalability, reliability & SLOs, with a metrics-driven service-extraction trigger |
| 031 | Environments, IaC & CI/CD, with the three suites as hard non-bypassable release gates |
| 032 | Cost model & FinOps — per-operation unit economics with generation as the dominant driver |
| 033 | Observability, SRE & continuity — AI/RAG + cost telemetry, audit as ops surface, DR on the rebuild rule |
| 034 | Delivery roadmap — internal-first build sequence with trigger-promoted post-MVP items |

**Phase 6 — Coherency review** *(gap-closing; none revises a prior decision)*
| # | Decision |
|---|---|
| 035 | L1 validates against the supplied-context closure; finest-contained-anchor citations; structural citation propagation through map-reduce |
| 036 | Anchors are immutable per parse generation; re-parse retains and maps prior generations |
| 037 | Embedding vectors are durable artifacts — rebuild is a bulk load, not a re-embed |
| 038 | Usage attribution keys on the acting tenant, distinct from document `tenant_scope`; per-path predicate profiles |
| 039 | Rights-revocation priority lane with a bounded SLO, SoR re-check at the generation boundary, entitlement revalidation for long-running work |

**Phase 6 — Open-question resolution** *(technical questions only; institutional facts deliberately left open)*
| # | Decision |
|---|---|
| 040 | The labelled evaluation corpus — domain-curated, pooled graded judging, anchor-referencing, 150 queries in two waves + 60 golden answers |
| 041 | Parsing — local open parsers as the default tier, confidence-triggered cloud escalation, capped VLM residual, private content never escalates |
| 042 | Taxonomy — adopt an OECD/IGO-derived spine, extend with a thin local layer, two levels at MVP |
| 043 | Abstention posture — conservative at internal launch, relaxed on measured data; Haiku-tier L2 judge with borderline escalation; two-sided abstention SLI |
| 044 | Corpus strategy — curated-deep first with self-built open adapters; licensed feeds supplement, never substrate |

**Phase 6 — Feature addition: quantitative extraction *(F14)***
| # | Decision |
|---|---|
| 045 | Tables are a first-class Passage kind with cell-level anchors and preserved headers; never split, never flattened |
| 046 | Schema-directed numeric extraction — user declares the output shape, every value is a cited datum, L3 exact reconciliation replaces entailment for numerics, units are never silently coerced |

**Phase 7 — external benchmark** *(closes the five Critical findings in [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md); none supersedes a prior decision)*
| # | Decision |
|---|---|
| 047 | Answers stream **claim-by-claim after verification**; a claim is never rendered then retracted; the latency SLO restates as first-source / first-verified-claim / answer-complete |
| 048 | Every cache entry is **entitlement-bearing** — the resolved predicate profile is key material, entries are anchor-tracked for revocation, no cross-tenant semantic caching |
| 049 | A **compliance and assurance track** runs from B0 — SOC 2 Type II readiness, WCAG 2.2 AA with a published ACR at B2, data-protection posture, explicit FedRAMP scope decision |
| 050 | **Filtered retrieval recall is measured, not assumed** — iterative index scans, control fields as index selection, recall-under-predicate eval slice, filtered-recall migration trigger *(amends ADR-008/013/019)* |
| 051 | **Contextual chunk augmentation** is a B1 ingestion stage; generated context is indexed and embedded, **never citable** |

---

## 16. Document map & sources

### 16.1 Where the detail lives

| Document | Contains |
|---|---|
| **This file** | The consolidated, coherency-reviewed, externally-benchmarked plan |
| [`plan/decisions/ADR.md`](plan/decisions/ADR.md) | All 51 decisions with full argumentation — **the authority on *why*** |
| [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md) | The Phase 7 external benchmark: five Critical findings (folded in as ADR-047…051) plus **the Important and Nice-to-have backlog, reviewed but deliberately not decided** |
| [`plan/00_PROJECT_BRIEF.md`](plan/00_PROJECT_BRIEF.md) | Durable project context and working method |
| [`plan/00_PLAN_OF_PHASES.md`](plan/00_PLAN_OF_PHASES.md) | The planning workflow and its mandatory method |
| [`plan/00_PROGRESS.md`](plan/00_PROGRESS.md) | Phase status, hand-off notes, open-question log |
| [`plan/01_requirements.md`](plan/01_requirements.md) | Personas, requirements, corpus characterisation, competitive landscape |
| [`plan/02_data.md`](plan/02_data.md) | Data model, storage, ingestion, chunking, embeddings, tenancy in schema |
| [`plan/03_ai.md`](plan/03_ai.md) | Ranking, model selection, grounding gate, routing, synthesis, tagging, evals |
| [`plan/04_application.md`](plan/04_application.md) | Isolation, identity, entitlements, billing, API, frontend, security |
| [`plan/05_infra_and_stack.md`](plan/05_infra_and_stack.md) | Cloud, runtime, stack, SLOs, CI/CD, cost model, roadmap, risks |

### 16.2 The open backlog

Phase 7 rated fourteen further findings **Important** and eight **Nice-to-have**. They are not decided
here, and they are not forgotten — they live in [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md) with evidence and a
proposed fix each. The four most likely to be regretted if left:

| # | Finding | Why it matters |
|---|---|---|
| **I11** | No reference-manager export, no collections | §2.1's job map ends at *"CITE and EXPORT into their own work"* — and **no feature implements it**. The most mundane adoption failure available to us |
| **I4** | No metadata enrichment (GROBID / ROR / Crossref) | Without organisation normalisation, the MVP `organisation` facet is noise — "World Bank", "The World Bank" and "IBRD" are three values. Reference extraction is also the unbuilt substrate for F10 |
| **I7** | Observability traces carry passage text | The one open cell in Chain E (§4.5) |
| **I1** | Hosted reranker latency vs. the interactive budget | Partially addressed by the per-path SLOs in §8.3; the reranker *selection* criterion still needs latency as a co-equal gate |

### 16.3 A note on freshness

Every phase output carries its own sourced bibliography — vector stores, embedding models, PDF
parsing, chunking, dedup (P2); hybrid search, rerankers, RAG evaluation, agentic RAG (P3);
multi-tenant RLS, B2B identity, usage-based billing, API design, OWASP-LLM (P4); cloud, Kubernetes,
model and vendor pricing (P5).

**Re-verify before committing.** Model names, prices and benchmark rankings move on a scale of weeks.
The architecture is deliberately built so that they *can* move: every model is pluggable and
version-stamped, every choice is eval-gated, and every cutover is blue/green and reversible. The
candidate refresh from Voyage-3-large to Voyage-4-large is what that discipline looks like in
practice — a note, not a redesign.

---

*Consolidated 2026-07-21 from Phases 1–5. Coherency review complete: four chains verified end-to-end,
five seams closed as ADR-035…039, ADR-001…034 confirmed consistent with none superseded. Technical
open questions resolved as ADR-040…044; institutional and commercial facts remain open by design, each
with a documented working assumption (§14.2). Quantitative extraction (F14) added as ADR-045/046.*

*Phase 7 external benchmark complete (2026-07-21): the plan was measured against 2025–26 practice and
against the procurement reality of its named market. Five Critical findings closed as **ADR-047…051** — a
streaming/gate contradiction, an unowned cache, a missing assurance workstream, an over-stated filtering
premise, and a retrieval quality gap. **Chain E (content residency)** added as a standing enumeration to
cover the coherency review's structural blind spot. Gates: three → four. Risks: R14–R16 added. No prior
decision superseded; four of the five findings were absorbed without changing a decision at all. The
Important and Nice-to-have backlog is reviewed and deliberately open — see
[`GAP_ANALYSIS.md`](GAP_ANALYSIS.md) §16.2.*
