# Phase 4 — Application & Platform

> **Purpose.** Design the **APIs, frontend, multi-tenancy, identity/access,
> subscriptions/billing, and platform security** that turn the data (P2) and AI (P3)
> substrate into a delivered, multi-tenant SaaS product. This phase makes ADR-001's
> "tenancy is first-class" and ADR-012's "rights are mandatory predicates" *enforceable
> mechanisms*, and turns ADR-004/015's grounded AI into a *trustworthy product surface*.
>
> **Method.** Research → self-interrogation (≥2 options per hard question) → decisions
> ([`decisions/ADR.md`](decisions/ADR.md), **ADR-020…026**) → this output. It builds
> directly on Phase 1 ([`01_requirements.md`](01_requirements.md), ADR-001…005),
> Phase 2 ([`02_data.md`](02_data.md), ADR-006…012), and Phase 3
> ([`03_ai.md`](03_ai.md), ADR-013…019).
>
> **Inputs honored (from the P3→P4 handoff):** P4 owns the **entitlement→plan mapping**
> and the **isolation enforcement mechanism** that make ADR-012 predicates correct and
> unspoofable; AI outputs are **structured (claims + anchors + confidence + abstention/
> conflict)** and must be **first-class UI states**; the **prompt-injection surface is
> shared** — P4 owns the **platform-security view** (untrusted uploads, tenant content,
> output handling); **HITL tooling needs an admin surface**; MVP is **single-pass /
> single-doc** — don't assume synthesis exists, but don't preclude it.

---

## 1. Executive summary

The application layer is designed around one binding idea: **access correctness must be a
property of the platform, computed once and enforced everywhere — never re-derived by each
caller.** Seven decisions carry it:

1. **Tenant isolation** (ADR-020): **pooled multi-tenancy with Postgres RLS as
   defense-in-depth** behind the ADR-012 application predicates; **tenant-private data
   physically partitioned**; a **dedicated cell** as the promotion path for the largest/
   regulated tenants. The shared corpus stays one filtered index.
2. **Identity & access** (ADR-021): **buy** B2B managed identity (SSO/SAML+OIDC, SCIM,
   MFA) from a WorkOS-class provider (Keycloak/Ory self-host as the residency fallback);
   keep **tenant-scoped RBAC + a central authorization service in-product**, ReBAC-ready.
3. **Entitlements service** (ADR-022): the **single authority** that resolves
   `(identity × plan) ∩ document-rights` into **(a) the ADR-012 predicate set, (b) feature
   grants, (c) quotas** — the concrete "entitlement→plan mapping" P3 handed over.
4. **Subscriptions & billing** (ADR-023): **hybrid** institutional subscription **+
   metered AI usage + quotas**, on a managed billing platform; **usage events keyed on
   `tenant_scope`** (the P2 attribution key). Quotas double as **cost + abuse control**.
5. **API architecture** (ADR-024): **contract-first REST/OpenAPI** core + **SSE token
   streaming** + an **async job API**, behind a **BFF/gateway**; deployed as a **modular
   monolith** with pre-drawn, extractable service seams.
6. **Frontend & research UX** (ADR-025): a **reader-centric app** where **citations,
   abstention, confidence, and source-conflict are first-class UI states**, with
   **admin surfaces** for HITL (tag/dedup review) and tenant/platform administration.
7. **Platform security** (ADR-026): an **ingestion trust boundary** for untrusted uploads,
   **safe output handling** against AI/ingested-content XSS, **OWASP-LLM/ASVS alignment**,
   **tenant-aware audit logging**, and **least-privilege secrets/keys**.

MVP populates a subset (§8), but the *shape* — especially the entitlements authority and
the isolation backstop — is fixed now because retrofitting access control is the costliest
and most dangerous change a multi-tenant platform can make.

---

## 2. The access-correctness spine (the heart of Phase 4)

Everything in P4 orbits one question: **how does a request end up carrying the exact,
unspoofable ADR-012 predicates P3 assumes?** The answer is a single left-to-right chain,
computed once per request and consumed by every downstream store.

```mermaid
flowchart LR
    U[User / institution] --> IDP[Identity ADR-021<br/>SSO SAML/OIDC · SCIM · MFA]
    IDP --> AUTHZ[Authorization ADR-021<br/>tenant-scoped RBAC · roles]
    AUTHZ --> ENT[Entitlements service ADR-022<br/>identity × plan ∩ doc-rights]
    PLAN[Subscription + quotas ADR-023] --> ENT
    RIGHTS[Per-document rights ADR-003/012] --> ENT
    ENT --> TOK[Short-lived request token<br/>predicates · features · quota budget]
    TOK --> GW[BFF / gateway ADR-024<br/>validate · rate-limit]
    GW --> SESS[DB session context ADR-020<br/>SET LOCAL tenant_id · RLS on]
    GW --> RET[P3 retrieval<br/>mandatory predicates ADR-012]
    SESS --> PG[(Postgres · RLS backstop)]
    RET --> STORES[(lexical · vector<br/>filtered)]
    style ENT fill:#fff3e0,stroke:#e65100
    style TOK fill:#e3f2fd,stroke:#1565c0
    style SESS fill:#e8f5e9,stroke:#2e7d32
```

Two invariants make this safe:

- **Computed once, consumed everywhere.** The Entitlements service (ADR-022) is the *only*
  place `(identity × plan) ∩ rights` is calculated. Retrieval, the DB session, billing, and
  the UI all read its output — they never recompute it. This is what stops the N-callers-N-
  leaks failure ADR-012 warns about.
- **Two independent guarantees, not one.** The application passes ADR-012 predicates into
  every store *and* Postgres RLS (ADR-020) refuses cross-tenant rows at the database. A
  single forgotten filter is caught by the other layer.

---

## 3. Multi-tenancy & isolation (ADR-020)

### 3.1 The model: pooled, with strength matched to sensitivity

| Data class | Isolation mechanism | Why |
|---|---|---|
| **Shared corpus** (open + licensed) | One pooled index; ADR-012 **predicates** + RLS backstop | Preserves shared-corpus economics (ADR-008); never duplicated per tenant |
| **Relational metadata/rights/tenancy** | Pooled tables, `tenant_id` on every tenant-scoped row, **RLS policies** | Rights joins must be transactional (ADR-007); RLS is the DB-level backstop |
| **Tenant-private uploads + private vectors** | **Physical partition per tenant** (native partitioning + per-tenant vector collections, ADR-008) | Structural isolation + clean per-tenant hard-delete; private data is highest-consequence |
| **Largest / regulated / residency-bound tenant** | **Dedicated cell** (isolated DB/instance, same interfaces) + self-host AI tier (ADR-014/019) | Promotion path without a code fork; answers open Q#2/#8 |

### 3.2 How the DB backstop works

```mermaid
flowchart TB
    REQ[Authenticated request<br/>+ ADR-022 token] --> MW[Per-request middleware]
    MW -->|SET LOCAL app.tenant_id<br/>SET LOCAL app.entitlements| TX[DB transaction]
    TX --> RLS{RLS policy<br/>row.tenant_scope ∈ allowed?}
    RLS -->|yes| ROW[Row returned]
    RLS -->|no| NADA[Row invisible — even if app forgot to filter]
    style RLS fill:#fff3e0,stroke:#e65100
    style NADA fill:#ffebee,stroke:#c62828
```

The session context is set **server-side from the authenticated token**, never from client
input — a client cannot claim another tenant. **Cross-tenant isolation tests become a hard
release gate** (assert every cross-tenant query and every retrieval call returns nothing for
a foreign tenant), mirroring ADR-019's eval-gate discipline.

### 3.3 Why not the alternatives

- **App-predicates only, no DB backstop** — one forgotten `WHERE` is a cross-tenant leak with
  no second line of defense. Rejected for the highest-consequence bug in the system.
- **Schema/DB-per-tenant for everyone** — hits Postgres's practical schema ceiling
  (~10k–50k), fans migrations across every tenant, and destroys shared-corpus economics.
  Reserved instead as the *dedicated-cell* promotion path for the few tenants that need it.

---

## 4. Identity & access (ADR-021)

### 4.1 Buy authN, own authZ

```mermaid
flowchart LR
    subgraph BUY["Buy — commodity identity (managed, WorkOS-class)"]
        SSO[SSO: SAML 2.0 + OIDC]
        SCIM[SCIM provisioning]
        MFA[MFA / passwordless]
        ORG[Organization = tenant model]
    end
    subgraph OWN["Own — product-specific authorization (in-product)"]
        RBAC[Tenant-scoped RBAC<br/>reader · researcher · librarian<br/>tenant-admin · platform-admin]
        AUTHZ[Central authorization service<br/>emits effective grants]
    end
    SSO --> AUTHZ
    ORG --> RBAC
    RBAC --> AUTHZ
    AUTHZ --> ENT[Feeds ADR-022 entitlements<br/>+ ADR-020 session context]
    style BUY fill:#e3f2fd,stroke:#1565c0
    style OWN fill:#e8f5e9,stroke:#2e7d32
```

- **Identity is commodity + procurement-critical**, so we buy it: institutional customers
  require SSO/SCIM, and hand-rolling SAML/SCIM is a multi-quarter effort and, in 2026, a
  sales liability. **Keycloak/Ory self-hosted** is the residency/on-prem fallback (dedicated
  cell, ADR-020).
- **Authorization is product-specific + security-critical**, so we own it: RBAC roles map the
  P1 personas; a **single central authorization service** produces the effective grants that
  ADR-020's session context and ADR-022's entitlements consume. It ships as **RBAC** for MVP
  but is **ReBAC-ready** for collection/annotation-level sharing (F12) later.

### 4.2 Role → capability sketch (MVP)

| Role | Discover/read | AI answers | Private upload | Admin |
|---|---|---|---|---|
| Reader / student | ✓ (entitled scope) | limited/plan | — | — |
| Researcher | ✓ | ✓ | ✓ (if plan) | — |
| Librarian | ✓ | ✓ | ✓ | HITL: tag/dedup review, collection curation |
| Tenant admin | ✓ | ✓ | ✓ | seats/roles/SSO (SCIM), usage view |
| Platform admin (WIT/LUMS) | ✓ | ✓ | ✓ | ingestion, corpus, tenants, quality/cost |

Final capability-per-role is refined against the ADR-022 feature grants; this is the MVP baseline.

---

## 5. Entitlements — the keystone (ADR-022)

The P3→P4 handoff assigned P4 the **entitlement→plan mapping**. This is where it lives.

```mermaid
flowchart TB
    A[Authenticated identity<br/>+ org + roles ADR-021] --> R[Resolve]
    B[Subscription plan + add-ons<br/>+ quotas ADR-023] --> R
    C[Per-document rights ADR-003/012<br/>tenant_scope · visibility · may_gen_ai] --> R
    R{{Entitlements service<br/>effective = identity × plan ∩ rights}}
    R --> P1[1 · ADR-012 predicate set<br/>tenant_scope · visibility · may_generate_ai]
    R --> P2[2 · Feature grants<br/>AI answers · private upload · synthesis…]
    R --> P3q[3 · Quotas / rate budgets<br/>seats · AI calls · tokens]
    P1 --> USE1[P3 retrieval + ADR-020 session]
    P2 --> USE2[UI capability gating + API auth]
    P3q --> USE3[ADR-023 metering + gateway rate-limit]
    style R fill:#fff3e0,stroke:#e65100
```

- **One computation, three outputs, many consumers.** Predicates → retrieval + DB session;
  feature grants → UI + API; quotas → billing + rate limits.
- **Cached with explicit invalidation** on plan/rights change, and **stamped into a
  short-lived request token** so retrieval never re-derives rights ad hoc (fast *and*
  consistent).
- **Entitlement correctness is a tested release gate** alongside ADR-020's leak tests —
  because a wrong intersection is a rights/tenant leak.

Rejected alternatives: **per-endpoint recomputation** (N chances to diverge/leak, unauditable)
and **baking entitlements into IdP tokens** (plan + document-level rights are product data the
identity vendor doesn't own and that change faster than sessions).

---

## 6. Subscriptions, billing & metering (ADR-023)

### 6.1 Hybrid model

```mermaid
flowchart LR
    subgraph PLAN["Institutional subscription (predictable)"]
        SEAT[Per-seat or site license<br/>search + read + baseline AI]
    end
    subgraph METER["Metered AI (variable → margin-safe)"]
        USE[AI answers · summaries · later synthesis<br/>priced on tokens/calls]
        CREDIT[Optional credit / quota bundles per tier]
    end
    OP[Each AI operation] -->|usage event keyed on tenant_scope| MTR[(Managed meter<br/>Stripe/Metronome-class)]
    MTR --> INV[Invoice / entitlement]
    OP --> QUOTA{Quota / rate limit ADR-022}
    QUOTA -->|over budget| THROTTLE[Throttle / upgrade prompt]
    style METER fill:#fff3e0,stroke:#e65100
    style MTR fill:#e3f2fd,stroke:#1565c0
```

- **Why hybrid:** institutions want **budget certainty** (subscription) while AI cost is
  **variable and spiky** (tokens per answer/synthesis). Pure per-seat risks margin on
  heavy-AI tenants; pure usage deters procurement-driven academic buyers. Hybrid gives both,
  and is the 2026 industry response to flat plans breaking under inference cost.
- **Metering keys on `tenant_scope`** — the same P2/ADR-012 attribution key P5 needs for
  per-tenant unit economics. Usage events are **idempotent** and reconcilable.
- **Quotas do double duty:** cost control *and* abuse/DoS defense (enforced at the gateway,
  ADR-024/026).
- **Internal WIT/LUMS** run as **internally-funded plans** — metered for cost visibility, not
  necessarily invoiced. **Self-serve billing UI is post-MVP** (ADR-005): MVP bills internal +
  early external tenants via managed/assisted setup.
- **Build the billing engine? No** — invoicing/tax/dunning/metering are commodity plumbing;
  we use a managed platform and own only the usage-event emission + plan/quota definitions
  (which must stay in sync with ADR-022 feature grants).

---

## 7. API architecture (ADR-024)

### 7.1 Three interaction styles, one contract

```mermaid
flowchart TB
    WEB[Web app / SDK / API tenants] --> GW[BFF / API gateway<br/>authN ADR-021 · request token ADR-022<br/>rate-limit ADR-023 · validation]
    GW --> REST[REST/JSON · OpenAPI contract-first<br/>search · documents · reader/anchors<br/>collections · admin · billing]
    GW --> SSE[SSE stream<br/>AI answer tokens + inline anchors<br/>first-token <3s NFR]
    GW --> JOB[Async job API<br/>ingestion · summaries · re-embed · export<br/>POST→job id → poll/subscribe]
    JOB --> PIPE[ADR-009 pipeline · ADR-017 summaries]
    style GW fill:#fff3e0,stroke:#e65100
    style REST fill:#e3f2fd,stroke:#1565c0
    style SSE fill:#e3f2fd,stroke:#1565c0
    style JOB fill:#e3f2fd,stroke:#1565c0
```

- **REST/OpenAPI core** — contract-first is the 2026 norm: one source of truth generating
  SDKs, docs, validation, and the **typed error models** that agent/API callers increasingly
  need. REST's cacheability and a **single place to enforce ADR-012/022 predicates + quotas**
  beat GraphQL's aggregation flexibility for a document-and-search-shaped API. Versioned via
  **URI major version + additive/deprecation policy**.
- **SSE for AI answers** — token-by-token streaming with inline citation anchors hits the
  **<3s first-token** NFR with far less machinery than websockets/subscriptions.
- **Async job API** — ingestion, summaries, re-embedding, and exports are long jobs that must
  not block request threads: `POST` returns a job id; client polls or subscribes for status.
- **Modular monolith now, services later** — module boundaries (ingestion, retrieval, AI,
  entitlements, billing, admin) are **drawn now**; the process split is a **P5** decision.
  Honors ADR-005's lean MVP without foreclosing scale.

---

## 8. Frontend & research UX (ADR-025)

### 8.1 The reader is the product

The differentiator (ADR-002) is *policy corpus × best-in-class AI reading UX*. The UI where
the entire grounding chain becomes **visible and checkable** is the core surface.

```mermaid
flowchart LR
    subgraph READER["Document reader (PDF/HTML)"]
        DOC[Rendered document] --> HL[Anchor-driven highlight overlay<br/>ADR-010 page · bbox · char span]
    end
    subgraph ANSWER["AI answer / summary panel"]
        CLAIM[Structured claims ADR-015] --> CITE[Inline citations → click]
        CONF[Surfaced confidence]
        ABS[Abstention state:<br/>'insufficient evidence']
        CONFLICT[Source-conflict view ADR-017<br/>show disagreement, don't average]
    end
    CITE -->|scroll-to + highlight exact passage| HL
    RIGHTS[Provenance + rights F6 always visible]
    style READER fill:#e3f2fd,stroke:#1565c0
    style ANSWER fill:#e8f5e9,stroke:#2e7d32
    style ABS fill:#ffebee,stroke:#c62828
```

- **Citations are verifiable in place:** clicking an AI claim scroll-to-highlights the exact
  ADR-010 passage in the rendered document — the UI embodiment of "AI correctness is the
  product" (ADR-004).
- **Trust states are designed, not error states:** **confidence**, **abstention**, and
  **source-conflict** (ADR-017) render as first-class, legible UI — honesty earns a research
  audience's trust.
- **Accessible (WCAG-aware)** per the P1 NFR; **provenance + rights (F6/ADR-003)** always on
  documents and results.

### 8.2 Admin surfaces (homes for HITL and administration)

| Surface | Serves | From |
|---|---|---|
| **Tag-review queue** | Confidence-thresholded classification review | ADR-018 (P3) |
| **Ambiguous-dedup review** | Human arbitration of near-duplicate Work clustering | ADR-009 (P2) |
| **Tenant administration** | Seats, roles, SSO/SCIM setup, usage view | ADR-021/023 |
| **Platform administration** | Ingestion ops, corpus, tenants, quality/cost dashboards | P4/P5 |

Rejected alternative: a **chat-box-over-search** UI — fast to build but abandons the
reading/verification workflow that *is* the differentiator, and leaves abstention/conflict
with no designed home.

---

## 9. Platform security (ADR-026)

P3 owns only the **generation-time** injection mitigation. P4 owns the **platform view** —
because this product's distinctive risk is **content-borne**: arbitrary third-party PDFs and
tenant uploads enter both a **renderer** and an **LLM prompt**.

```mermaid
flowchart LR
    IN[Upload / crawl<br/>UNTRUSTED] --> B1[Trust boundary 1 · ingestion<br/>AV scan · sandboxed, network-isolated parse<br/>strip active content · size/type limits]
    B1 --> CORPUS[(Corpus)]
    CORPUS --> RET[Retrieval<br/>ADR-012 predicates block cross-tenant/RAG-poison reach]
    RET --> GEN[Generation<br/>ADR-019 untrusted-text guardrail]
    GEN --> B2[Trust boundary 2 · output<br/>context-aware encoding · strict CSP<br/>AI + ingested text untrusted at render]
    B2 --> UI[Reader ADR-025]
    AUDIT[(Tenant-aware audit log<br/>access · AI ops · admin · entitlement changes)]
    RET -.-> AUDIT
    GEN -.-> AUDIT
    style B1 fill:#fff3e0,stroke:#e65100
    style B2 fill:#fff3e0,stroke:#e65100
    style AUDIT fill:#e3f2fd,stroke:#1565c0
```

Five layers, matched to where each threat lives:

1. **Ingestion trust boundary** — every file is hostile until proven otherwise: AV/malware
   scan, **sandboxed network-isolated parsing**, strip/neutralize active content (PDF JS,
   macros, external entities), enforce size/type limits — *before* the corpus or any prompt.
2. **Safe output handling** — all ingested text **and** all AI output is untrusted at render:
   context-aware encoding + **strict CSP** so a poisoned document or model output can't XSS
   the reader (OWASP **LLM05 Insecure Output Handling**).
3. **OWASP-LLM-Top-10 + ASVS alignment** — as a standing checklist; **RAG-poisoning** treated
   as real (ADR-012 predicates stop cross-tenant retrieval; ADR-009 rights-tagging limits what
   untrusted content reaches generation). Research confirms RAG/fine-tuning alone do **not**
   neutralize injection — hence layering.
4. **Tenant-aware audit logging** — access, AI operations, admin actions, entitlement changes
   (research integrity + compliance + incident forensics).
5. **Least-privilege secrets/keys + data protection** — encryption at rest/in transit;
   **per-tenant keys** for dedicated-cell/regulated tenants (ADR-020); PII in uploads under
   tenant data-processing terms.

---

## 10. The 10× stress test (P4's obligations from P1 §3.3)

| Dimension | What breaks at 10× tenants/scale | Mitigation (this phase) |
|---|---|---|
| **Isolation blast radius** | More tenants → more chances for a cross-tenant leak | RLS backstop + private partitioning (ADR-020); leak tests as a release gate |
| **Noisy neighbor** | One tenant's load/AI spend degrades others | Per-tenant **quotas + rate limits** (ADR-022/023); dedicated cell for the largest (ADR-020) |
| **Per-tenant cost attribution** | Can't tell whose AI usage costs what | Usage events **keyed on `tenant_scope`** (ADR-023) → P5 unit economics |
| **Auth/SSO scale** | N institutional IdPs, SCIM sync | Managed identity provider (ADR-021) absorbs SSO/SCIM fan-out |
| **Entitlement latency** | Rights recomputed on every call | Cache + **request-token stamping** (ADR-022); computed once |
| **Attack surface growth** | More uploads/tenants → more content-borne threats | Layered ADR-026 boundaries; sandboxed ingestion; CSP; audit |
| **API/UX under load** | Long AI/ingestion jobs block request threads | Async job API + SSE streaming (ADR-024) |

---

## 11. What MVP actually needs live (ADR-005 grounding)

- **Populate:** pooled Postgres + **RLS backstop**; private-data partitioning for tenant
  uploads (F8 fast-follow); **managed SSO/OIDC + tenant-scoped RBAC** (ADR-021); the
  **Entitlements service** producing predicates + feature grants + quotas (ADR-022); **hybrid
  billing with metered AI** wired to a managed platform, internal tenants on internally-funded
  plans (ADR-023); **REST/OpenAPI + SSE answer streaming + async job API behind a BFF**
  (ADR-024); the **reader with citation highlighting + abstention/confidence** and the
  **HITL/tenant/platform admin** surfaces (ADR-025); the **ingestion trust boundary + output
  encoding/CSP + audit logging** (ADR-026).
- **Shape-only (not live at MVP):** self-serve billing UI (post-MVP), ReBAC fine-grained
  sharing (tracks F12), the dedicated-cell deployment (until a regulated/large tenant
  arrives), source-conflict UI (ships with F9 synthesis), full model-routing/quotas matrix,
  and monolith→services extraction (P5).

The **entitlements authority and the isolation backstop are not deferrable** — they are the
access-correctness guarantee and must exist from the first multi-tenant request.

---

## 12. Self-interrogation (hard questions, argued)

Full argumentation is in the ADRs; summarized with the winning reasoning.

1. **How do we enforce tenant isolation across a polyglot store path — and survive a bug?**
   → **Pooled + Postgres RLS defense-in-depth behind ADR-012 predicates; private data
   partitioned; dedicated cell for the few (ADR-020).** App-only filtering has no second line;
   schema-per-tenant-for-all hits Postgres's ceiling and kills shared economics.
2. **Build or buy identity — and where's the build/buy line?** → **Buy B2B managed identity
   (SSO/SCIM/MFA), own authorization (ADR-021).** Identity is commodity + procurement-critical;
   authorization encodes *our* rights/entitlements and must stay ours and central.
3. **Where does the ADR-012 predicate value actually come from?** → **A central Entitlements
   service computing `(identity × plan) ∩ rights` once (ADR-022).** Per-caller recomputation is
   the N-leaks anti-pattern; IdP tokens can't hold document-level rights.
4. **How do we monetize AI without margin blowing up or scaring institutional buyers?** →
   **Hybrid subscription + metered AI + quotas on a managed platform, metered on `tenant_scope`
   (ADR-023).** Pure per-seat risks margin; pure usage deters procurement.
5. **What API shape serves a streaming-AI, long-job, multi-tenant research product?** →
   **Contract-first REST/OpenAPI + SSE + async jobs behind a BFF; modular monolith (ADR-024).**
   GraphQL's flexibility doesn't outweigh REST's cacheable, enforce-predicates-in-one-place
   simplicity here.
6. **What UX makes grounded AI trustworthy to researchers?** → **A reader where citations are
   verifiable in place and abstention/confidence/conflict are first-class states (ADR-025).**
   Chat-over-search abandons the verification workflow that is the differentiator.
7. **We ingest arbitrary third-party documents into a renderer *and* a prompt — how do we not
   get owned?** → **Layered platform security: sandboxed ingestion, encoded output + CSP,
   OWASP-LLM/ASVS, audit, least-privilege keys (ADR-026).** Content-borne threats need
   defense at every layer, not just the perimeter or P3's generation guardrail.

---

## 13. Consistency check against earlier phases

Per the method, I checked whether P4 forces any earlier ADR to be superseded. **None do.**

- **ADR-001 (one multi-tenant platform)** is *implemented* by ADR-020 (isolation mechanism) +
  ADR-021 (org model) — fulfillment, not conflict.
- **ADR-012 (mandatory predicates)** gets its enforcement mechanism (ADR-020 RLS + session
  context) and its value-source (ADR-022 entitlements) — exactly the P2/P3 deferral, now
  resolved. Consistent.
- **ADR-008 (shared filtered / private partitioned)** maps 1:1 onto ADR-020's data-class table.
  Consistent.
- **ADR-015/017 (structured claims, abstention, conflict)** become the ADR-025 UI states, over
  ADR-024's SSE stream — the P3→P4 handoff honored. Consistent.
- **ADR-019 (shared injection surface)** is completed by ADR-026's platform view; P3's
  generation-time guardrail and P4's ingestion/output boundaries are complementary layers. No
  overlap conflict.
- **ADR-005 (lean MVP)** respected: self-serve billing, ReBAC, dedicated cell, conflict UI, and
  service extraction are all explicitly shape-only/post-MVP. Consistent.
- **Open questions:** #2 (residency/compliance) and #7 (business-model specifics) are now
  *partially resolved by architecture* — residency → dedicated cell + self-host tier (ADR-020/
  021); business model → hybrid subscription + metered AI (ADR-023) — but their **specific
  values** (which regulations; exact plan tiers/prices) remain user inputs for P5's cost model.
  No ADR superseded.

---

## 14. What Phase 5 inherits (handoff preview)

- **Deployment topology is now decidable.** ADR-024's modular monolith with drawn service seams,
  ADR-020's pooled-vs-dedicated-cell split, and ADR-021's managed-vs-self-host identity give P5
  the concrete units to place into environments/regions/IaC.
- **The cost model has its inputs.** Per-tenant **usage metering keyed on `tenant_scope`**
  (ADR-023) + managed-identity per-MAU/connection cost (ADR-021) + billing-platform fees +
  AI/reranker/embedding spend (P3) + sandboxed-ingestion + audit-log infra (ADR-026) are the
  line items for P5's unit economics at 1× and 10×.
- **Scalability/reliability targets are set.** Isolation blast radius, noisy-neighbor quotas
  (ADR-022/023), the <3s first-token / P95<1s NFRs, and the async-job backbone define P5's SLOs
  and the monolith→services extraction trigger.
- **Security operations are P5's to schedule.** Pen-testing, OWASP/ASVS review cadence, per-tenant
  KMS, and dedicated-cell provisioning (ADR-020/026) are operational commitments P5's roadmap and
  risk register must resource.
- **Residency/compliance path is architectural, values pending.** A strict answer to open Q#2/#8
  routes affected tenants to a **dedicated cell + self-hosted AI + self-hosted identity** — a P5
  deployment/cost decision, not an architecture change.

**Assumption P5 should revisit if the user answers open questions:** exact plan tiers/pricing
(open Q#7) and the specific regulatory regimes (open Q#2) set the real numbers in P5's cost model
and the region/residency layout — the *shapes* (hybrid billing, dedicated cell) are fixed here.

---

## Sources

Application/platform research grounding this phase (re-verify before relying — this space moves fast):

- **Multi-tenant isolation (Postgres RLS vs schema/DB-per-tenant):**
  [Shipping multi-tenant SaaS using Postgres RLS (Nile)](https://www.thenile.dev/blog/multi-tenant-rls) ·
  [Approaches to tenancy in Postgres (PlanetScale)](https://planetscale.com/blog/approaches-to-tenancy-in-postgres) ·
  [Multi-tenant data isolation with PostgreSQL RLS (AWS)](https://aws.amazon.com/blogs/database/multi-tenant-data-isolation-with-postgresql-row-level-security) ·
  [SaaS multi-tenant managed PostgreSQL best practices (AWS Prescriptive Guidance)](https://docs.aws.amazon.com/prescriptive-guidance/latest/saas-multitenant-managed-postgresql/best-practices.html)
- **B2B identity / SSO / build-vs-buy:**
  [Best authentication for multi-tenant B2B SaaS (Descope)](https://www.descope.com/blog/post/auth-multi-tenant-b2b-saas) ·
  [6 best auth platforms for B2B SaaS 2026 (PropelAuth)](https://www.propelauth.com/post/6-best-auth-platforms-b2b-saas) ·
  [Top enterprise SSO providers for B2B SaaS 2026 (WorkOS)](https://workos.com/blog/enterprise-sso-providers-b2b-saas) ·
  [Build vs buy: enterprise identity management (Security Boulevard)](https://securityboulevard.com/2026/06/build-vs-buy-enterprise-identity-management-for-saas-companies/) ·
  [Keycloak (open-source IAM)](https://www.keycloak.org/)
- **Usage-based / metered AI billing + entitlements:**
  [Stripe introduces tools to meter and charge AI usage (PYMNTS)](https://www.pymnts.com/news/artificial-intelligence/2026/stripe-introduces-billing-tools-to-meter-and-charge-ai-usage/) ·
  [Stripe usage-based billing for AI](https://stripe.com/billing/usage-based-billing) ·
  [Usage billing software for B2B SaaS 2026 (Schematic)](https://schematichq.com/blog/usage-billing-software) ·
  [Open-source Stripe Billing alternatives (Flexprice)](https://flexprice.io/blog/open-source-stripe-billing-alternatives)
- **API design (REST/GraphQL, streaming, contract-first):**
  [GraphQL vs REST vs gRPC 2026 (dasroot)](https://dasroot.net/posts/2026/04/graphql-vs-rest-vs-grpc-api-architecture-comparison-2026/) ·
  [API design best practices (Fern, 2026)](https://buildwithfern.com/post/api-design-best-practices-guide) ·
  [REST API design in 2026 — what's changed](https://medium.com/@md.mohiuddin/rest-api-design-in-2026-whats-changed-what-still-works-8f2f09e925e2)
- **Platform / LLM security (OWASP LLM Top 10 2025):**
  [OWASP Top 10 for LLM Applications 2025 (Gravitee)](https://www.gravitee.io/blog/owasp-top-10-for-llm-applications-2025-a-practical-guide) ·
  [LLM01:2025 Prompt Injection (OWASP GenAI)](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) ·
  [OWASP Top 10 LLM 2025 — examples & mitigations (Oligo)](https://www.oligo.security/academy/owasp-top-10-llm-updated-2025-examples-and-mitigation-strategies)

*Phase 4 completed 2026-07-21. Decisions ADR-020…026. Builds on ADR-001…019.*
