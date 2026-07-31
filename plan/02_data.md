# Phase 2 — Data Architecture

> **Purpose.** Design how policy papers enter the platform, get parsed and normalized,
> are stored and modeled, and are represented for AI (chunks + embeddings + vectors).
> This is the substrate every later phase (AI → application → infra) builds on.
>
> **Method.** Research → self-interrogation (≥2 options per hard question) → decisions
> ([`decisions/ADR.md`](decisions/ADR.md), **ADR-006…012**) → this output. It builds
> directly on Phase 1 ([`01_requirements.md`](01_requirements.md)) and ADR-001…005.
>
> **Inputs honored (from the P1→P2 handoff):** policy/grey-literature-first corpus
> (ADR-002), three acquisition channels + per-document rights (ADR-003), tenancy as a
> schema dimension from day one (ADR-001), passage-level anchoring for grounding
> (ADR-004), 10× cost/scale obligations, and MVP = search + read + grounded single-doc
> AI (ADR-005).

---

## 1. Executive summary

The data architecture is built around one idea: **grey literature is messy, rights-laden,
and identifier-poor, so the data model must make identity, versioning, rights, and
citable location first-class — and must let every expensive derived artifact be rebuilt
cheaply.** Seven decisions carry that idea:

1. **A 4-level canonical model** — *Work → Document → Manifestation → Passage* (ADR-006) —
   so we can dedup without stable IDs, track versions and multiple file formats, attach
   rights per document, and anchor citations to an exact location.
2. **Polyglot persistence with Postgres as system-of-record** (ADR-007): Postgres owns
   the model + rights + tenancy; an object store holds immutable blobs; a lexical engine
   and a vector index are **rebuildable** derived stores.
3. **pgvector now, dedicated store later** (ADR-008): pgvector/pgvectorscale for MVP and
   early scale (its filtered-join is the multi-tenant superpower), behind an interface
   with a planned escape hatch to Qdrant/Milvus at ~50–100M vectors.
4. **A staged, idempotent ingestion pipeline** (ADR-009) with content-hash-keyed
   artifacts, layout-first parsing (OCR/VLM only where needed), and MinHash/LSH dedup.
5. **Structure-aware hierarchical chunking with immutable passage anchors** (ADR-010) —
   the bridge that lets P3 cite a specific, highlightable passage.
6. **Pluggable, version-stamped embeddings with blue/green re-embedding** (ADR-011), and
   **hybrid** lexical+vector retrieval keyed to the same anchors.
7. **Rights + tenancy threaded down to the passage/vector level as mandatory query
   predicates** (ADR-012), so cross-tenant / cross-rights leakage is structurally hard.

MVP needs only a subset of this to be *populated* (§9), but the *shape* must be right
from the first migration because collapsing these distinctions later is expensive.

---

## 2. The canonical data model (ADR-006)

### 2.1 Why four levels

A single "document" row cannot answer the questions grey literature forces on us:

- *"Are these five PDFs from four different sites the same report?"* → needs an identity
  level above the file: the **Work**.
- *"Is this the 2023 draft or the 2024 final?"* → needs a version level: the **Document**.
- *"Do we cite the PDF or the HTML, and which page/region?"* → needs a rendition level
  (**Manifestation**) and an addressable span (**Passage**).

| Level | What it is | Identity / dedup role | Rights? |
|---|---|---|---|
| **Work** | The abstract intellectual item ("the report") | The **dedup cluster** — Documents that are the same work are grouped here | — |
| **Document** | A concrete version/edition of a Work (draft, final, translation, re-issue) | Carries **provenance, license, rights, tenancy** | **Yes (ADR-012)** |
| **Manifestation** | A specific file/rendition of a Document (PDF, HTML, scanned copy) | Physical file; `content_hash` gives file-level dedup | inherits |
| **Passage** | An anchored, addressable text span within a Manifestation | The **citable unit**; carries the anchor + is what we chunk/embed | inherits (denormalized) |

### 2.2 Entity–relationship view

```mermaid
erDiagram
    WORK ||--o{ DOCUMENT : "has versions"
    DOCUMENT ||--o{ MANIFESTATION : "has renditions"
    MANIFESTATION ||--o{ PASSAGE : "decomposes into"
    PASSAGE ||--o{ PASSAGE : "parent/child (hierarchical)"
    PASSAGE ||--o| EMBEDDING : "embedded as"
    DOCUMENT }o--|| RIGHTS : "governed by"
    DOCUMENT }o--o{ ORGANIZATION : "published by"
    DOCUMENT }o--o{ AUTHOR : "authored by"
    DOCUMENT }o--|| TENANT_SCOPE : "shared or tenant-private"
    DOCUMENT ||--o{ CITATION_EDGE : "cites (doc→doc / doc→DOI)"

    WORK {
        uuid work_id PK
        text canonical_title
        text work_type
        text primary_topic
        text external_ids "DOI/handle/COI if any (often null)"
    }
    DOCUMENT {
        uuid document_id PK
        uuid work_id FK
        text source_channel "open | licensed | tenant_private"
        text source_url
        date published_date
        text language
        text version_label
        uuid rights_id FK
        text tenant_scope "shared | <tenant_id>"
    }
    MANIFESTATION {
        uuid manifestation_id PK
        uuid document_id FK
        text format "pdf | html | docx | scan"
        text storage_uri "object-store key"
        text content_hash "sha256 (file-level dedup)"
        int page_count
        bool ocr_applied
    }
    PASSAGE {
        uuid passage_id PK
        uuid manifestation_id FK
        uuid parent_passage_id FK "hierarchy"
        int level "section|paragraph|sentence"
        int page_number
        json bounding_box
        int char_start
        int char_end
        text section_path
        text text
        text tenant_scope "denormalized (ADR-012)"
        text visibility "denormalized"
        bool may_generate_ai "denormalized"
    }
    RIGHTS {
        uuid rights_id PK
        text license_id
        text visibility "full_text | abstract_only | metadata_only"
        bool may_generate_ai_derivative
        bool redistribution_allowed
    }
    EMBEDDING {
        uuid passage_id FK
        text embedding_model
        text model_version
        int dim
        text index_version
        vector embedding "in pgvector / dedicated store"
    }
```

`CITATION_EDGE` (document→document and document→external DOI) is modeled now but only
*populated* later (F10 citation graph is roadmap, ADR-005) — the shape is cheap to carry.

---

## 3. Storage architecture (ADR-007)

### 3.1 Source of truth vs. derived, rebuildable stores

```mermaid
flowchart TB
    subgraph SoR["System of record (authoritative)"]
        PG[("PostgreSQL<br/>canonical model · rights · tenancy<br/>passage anchors · citation edges")]
        OBJ[("Object store S3<br/>immutable blobs, content-hash keyed<br/>raw files + parse artifacts")]
    end
    subgraph DER["Derived stores (rebuildable from SoR)"]
        LEX[("Lexical index BM25<br/>Postgres FTS/ParadeDB → OpenSearch<br/>keyword + facets")]
        VEC[("Vector index<br/>pgvector → Qdrant/Milvus<br/>semantic retrieval")]
    end
    PG -->|rebuild| LEX
    PG -->|rebuild| VEC
    OBJ -->|re-parse/re-chunk/re-embed| VEC
    OBJ -->|re-index| LEX
    style SoR fill:#e8f5e9,stroke:#2e7d32
    style DER fill:#e3f2fd,stroke:#1565c0
```

**The rule that makes 10× survivable:** every derived store can be dropped and rebuilt
from Postgres + the object store. Re-embedding, re-chunking, and search-engine
migrations therefore never risk the source of truth.

### 3.2 Who stores what, and why

| Store | Holds | Why here (not elsewhere) |
|---|---|---|
| **PostgreSQL** | Work/Document/Manifestation/Passage rows, rights, tenancy, citation edges, ingestion state | Rights + tenancy joins **must** be relational + transactional (ADR-012); this is the small, authoritative core |
| **Object store (S3-compatible)** | Raw source files; normalized parse artifacts (layout JSON, extracted text); keyed by `content_hash` | Large immutable blobs don't belong in the DB (backup/WAL bloat); content-hash keys give free idempotency + file dedup |
| **Lexical index (BM25)** | Passage text + facet fields | Keyword search + faceted filtering (F1/F2) are what BM25 engines do best; rebuildable |
| **Vector index** | Passage embeddings + denormalized control fields | Semantic retrieval (F1/F4/F5); see ADR-008 for the engine choice |

> **Scale note (ADR-007 option 1):** raw blobs leave Postgres, but **vectors stay in
> Postgres for MVP** (ADR-008) — a deliberate, bounded exception justified by the
> filtered-join advantage, with a migration path when the shared index outgrows it.

---

## 4. Ingestion pipeline (ADR-009)

### 4.1 The stages

```mermaid
flowchart LR
    A[Acquire<br/>open · licensed · tenant-upload] --> B[Validate &<br/>rights-tag]
    B --> C[Parse<br/>layout-first]
    C --> D{Text layer?}
    D -- no --> E[OCR]
    D -- hardest pages --> F[VLM fallback]
    E --> G[Normalize<br/>to canonical model]
    F --> G
    C --> G
    G --> H[Deduplicate<br/>MinHash → LSH → Union-Find → Work]
    H --> I[Chunk + anchor<br/>ADR-010]
    I --> J[Embed<br/>ADR-011]
    J --> K[Index<br/>lexical + vector]
    B -. rights attached BEFORE any exposure .-> B
    style B fill:#fff3e0,stroke:#e65100
    style H fill:#fff3e0,stroke:#e65100
```

**Idempotency:** each stage writes a durable artifact to the object store keyed by the
**content hash** of its input. A chunking change re-runs `chunk → embed → index` only;
an embedding change re-runs `embed → index` only. Identical files are never reprocessed.

### 4.2 Parsing strategy (the dominant failure mode)

Research is consistent: **parse errors cascade** (bad layout detection → bad OCR → bad
chunks), and **tables are the hardest element**. So the parse stage is tiered:

1. **Layout-aware parser first** — detect regions/reading order/tables, extract text +
   coordinates. Candidates: **Docling** or **Marker** (open, local — good for
   residency-sensitive/tenant-private content), or a cloud service (**AWS Textract /
   Google Document AI / Azure Document Intelligence / LlamaParse**) for scale/accuracy.
2. **OCR only when there is no text layer** (true scans) — avoids degrading
   already-digital PDFs.
3. **VLM fallback for the hardest pages** (complex tables, irregular layouts) — selective,
   because per-page VLM cost is high.

Final tool selection + the local-vs-cloud split is a **P5 cost/infra** decision;
P2 fixes the *tiered, coordinate-preserving* shape (coordinates are non-negotiable — they
feed ADR-010 anchors).

### 4.3 Deduplication without stable IDs (ADR-002 made concrete)

Two-stage, near-linear, and non-destructive:

1. **File-level:** identical files collapse by `content_hash` for free.
2. **Near-duplicate:** **MinHash signatures → LSH bucketing → Union-Find clustering**
   groups near-identical Documents; ambiguous clusters go to a **human-review** path.
   Clustered Documents attach to a shared **Work** — **we keep every source** (provenance
   preserved), we don't delete duplicates.

---

## 5. Chunking & passage anchoring (ADR-010) — the P3 bridge

### 5.1 Hierarchical "small-to-big" with immutable anchors

```mermaid
flowchart TB
    DOC[Manifestation] --> S1[Section chunk parent]
    S1 --> P1[Paragraph child]
    S1 --> P2[Paragraph child]
    P1 --> A1["Anchor:<br/>manifestation_id, page 12,<br/>bbox, char 3400-3720,<br/>section_path"]
    P2 --> A2["Anchor: page 12, bbox, char 3721-4050"]
    R[Retrieval] -->|match small child| P1
    P1 -->|return large parent for context| S1
    P1 -->|cite exact span| A1
    style A1 fill:#e8f5e9,stroke:#2e7d32
    style A2 fill:#e8f5e9,stroke:#2e7d32
```

- **Retrieve small, generate on large:** embed precise child chunks for retrieval recall;
  return the larger parent as generation context — resolving the precision-vs-context
  trade-off that a single chunk size can't.
- **Immutable anchor** on every Passage: `(manifestation_id, page_number, bounding_box,
  char_start, char_end, section_path)`. This one key is shared by the lexical index, the
  vector index, and the reader UI, and it enables a **deterministic citation-validity
  check** (a cited span must resolve to a real stored anchor) — the mechanism P3 uses to
  satisfy ADR-004.

Chunk sizes/overlap are an **eval-tuned P3 variable**; P2 fixes the hierarchical +
anchored structure.

---

## 6. Embeddings & retrieval representation (ADR-011)

### 6.1 Pluggable + version-stamped

Every vector stores `embedding_model + model_version + dim + index_version`, so multiple
generations coexist and any change is measurable and reversible.

```mermaid
flowchart LR
    T[Normalized text<br/>in object store] --> E{Embedding interface}
    E --> B[Blue index<br/>model v1]
    E --> G[Green index<br/>model v2 candidate]
    G --> EVAL[Eval vs baseline<br/>ADR-004 gate]
    EVAL -->|passes| CUT[Atomic cutover]
    EVAL -->|fails| DROP[Discard green]
    style EVAL fill:#fff3e0,stroke:#e65100
```

**Blue/green re-embedding:** build a new index version from stored normalized text (no
re-parse — ADR-009), eval-compare against the baseline (ADR-004), then cut over
atomically. This is the concrete 10× re-embedding path.

### 6.2 Model choice (MVP default, decided finally in P3)

| Option | Dim | Notes |
|---|---|---|
| **Voyage-3-large / Voyage-4** | truncatable | Top retrieval quality on current benchmarks; hosted (per-token cost) |
| **OpenAI text-embedding-3-large** | 3072 → 1024/256 (Matryoshka) | Strong default at scale; dimension-reducible to cut storage |
| **Cohere embed-v4** | truncatable | Pairs with Cohere Rerank in one pipeline |
| **BGE-M3 (self-hosted)** | 1024 | Free, multilingual, **residency-safe** — the option for tenants who can't send text to a 3rd-party API (open Q#2) |

P2 fixes the *pluggable, versioned, residency-optional* shape; **P3 picks the model,
fusion method, and reranker against evals.**

### 6.3 Hybrid retrieval, one anchor

Lexical (BM25) and vector indexes are queried together and fused; **both key to the same
passage anchor** (ADR-010). Grey literature's inconsistent vocabulary makes pure-vector
brittle and pure-keyword blind — hybrid is the floor, not an optimization. (Fusion +
rerank details: P3.)

---

## 7. Tenancy & rights in the schema (ADR-012)

### 7.1 The rule

- **Rights descriptor per Document:** `{tenant_scope, license_id, visibility (full_text |
  abstract_only | metadata_only), may_generate_ai_derivative, redistribution_allowed}`.
- **Denormalize the *controlling* fields** (`tenant_scope`, `visibility`,
  `may_generate_ai`) **onto every Passage / vector / lexical record**, because retrieval
  happens in stores *outside* the transactional SoR.
- **Every retrieval, in every store, applies these as mandatory predicates.** Effective
  access = `(user tenant + subscription entitlements) ∩ (document rights)`.

```mermaid
flowchart LR
    Q[User query] --> CTX[Resolve tenant +<br/>entitlements]
    CTX --> PRED[Build mandatory predicates<br/>tenant_scope ∈ {shared, my_tenant}<br/>visibility ≥ allowed<br/>may_generate_ai when AI feature]
    PRED --> VEC[Vector index<br/>filtered]
    PRED --> LEX[Lexical index<br/>filtered]
    VEC --> R[Only permitted passages]
    LEX --> R
    style PRED fill:#fff3e0,stroke:#e65100
```

### 7.2 Isolation split (composes with ADR-008)

- **Shared corpus** → one index, entitlement/tenant **predicates** (shared-corpus
  economics preserved).
- **Tenant-private** → **per-tenant partition/collection** (structural isolation +
  per-tenant deletion).

> The **enforcement mechanism** (Postgres RLS, separate schemas, per-tenant keys) and the
> **subscription→entitlement mapping** are **P4**. P2 only guarantees the data *shape*
> that makes "forgot to filter" structurally hard and makes P4's job possible.

---

## 8. The 10× stress test (answering P1 §3.3 obligations)

| Dimension | What breaks at 10× | Mitigation (this phase) |
|---|---|---|
| **Vector storage cost** | Tens of millions of passage vectors × 3072 dims | Matryoshka dimension reduction + **int8/binary quantization**; store full-precision only where recall needs it |
| **Vector index build/recall** | pgvector HNSW degrades past ~50–100M vectors | **Escape hatch to Qdrant/Milvus** for the shared index (ADR-008), interface already in place |
| **Embedding spend** | Re-embedding the whole corpus on a model change | **Blue/green re-embed from stored text** (no re-parse); embed only changed content (content-hash) |
| **Parsing cost** | Re-processing on every pipeline tweak | **Staged, content-hash-keyed artifacts** (ADR-009): re-run only downstream stages |
| **Dedup cost** | Pairwise comparison is O(n²) | **MinHash + LSH + Union-Find** ≈ near-linear |
| **Per-tenant cost attribution** | Can't tell whose storage/queries cost what | `tenant_scope` on every stored/queried unit → usage metering keys off it (feeds P4/P5) |
| **Lexical index scale** | Postgres FTS strains on facets at volume | Rebuildable derived store → migrate FTS/ParadeDB → **OpenSearch** without SoR change |

---

## 9. What MVP actually needs populated (ADR-005 grounding)

The full *shape* above is fixed now, but MVP only needs a subset **live**:

- **Populate:** Work/Document/Manifestation/Passage; rights descriptor + denormalized
  control fields; object store; **pgvector** + lexical index; ingestion stages
  acquire→…→index for **open + tenant-private** channels (F8 fast-follow may lag);
  hierarchical chunking + anchors; one embedding model.
- **Shape-only (not populated at MVP):** `CITATION_EDGE` (F10 roadmap), cross-Work
  synthesis structures (F9 roadmap), the dedicated-vector-store backend (until scale
  triggers it), and the self-hosted embedding path (until a residency-constrained tenant
  arrives).

This keeps MVP small while guaranteeing no destructive migration later.

---

## 10. Self-interrogation (hard questions, argued)

Full argumentation is in the ADRs; summarized here with the winning reasoning.

1. **What *is* a "paper" when there are no stable IDs?** → **4-level Work→Document→
   Manifestation→Passage (ADR-006).** A flat model can't dedup non-destructively, track
   versions, or anchor citations. The four levels map exactly to the three hard realities
   (no IDs, per-doc rights, passage citation).
2. **One database or many?** → **Polyglot, Postgres SoR, rebuildable derived stores
   (ADR-007).** Rights correctness needs a transactional relational core; scale + model
   churn need heavy/derived data outside it and reconstructible.
3. **pgvector or a dedicated vector DB?** → **pgvector now + interface + escape hatch
   (ADR-008).** The filtered-join is the multi-tenant superpower for MVP; a dedicated
   store from day one turns entitlement filtering into a leak-prone app-layer fan-out
   before we need the scale.
4. **How do we keep reprocessing affordable and debuggable?** → **Staged, idempotent,
   content-hash-keyed pipeline (ADR-009).** A monolith re-parses everything on any tweak;
   staging localizes the parse failure mode and makes re-embedding cheap.
5. **How do we cite a *specific passage*?** → **Hierarchical chunks + immutable anchors
   (ADR-010).** Only option that satisfies retrieval quality *and* ADR-004's verifiable
   citation, and it hands P3 a clean retrieval↔context↔location contract.
6. **How do we survive embedding-model change and residency limits?** → **Pluggable,
   version-stamped, blue/green re-embed, hosted default + self-host option (ADR-011).**
   Makes model choice reversible and eval-gated; keeps a residency escape hatch.
7. **How do we make cross-tenant / cross-rights leakage structurally hard?** →
   **Denormalize control fields to passage/vector level + mandatory predicates
   (ADR-012).** Post-retrieval filtering in external stores is the classic leak; the
   store itself must be unable to return forbidden passages.

---

## 11. Consistency check against earlier phases

Per the method, I checked whether anything in Phase 1 now looks wrong. **Nothing requires
superseding an ADR.** Specific checks:

- **P1 §3.3 corpus projection** ("toward millions") → tens of millions of passage vectors
  at 10×, which lands exactly at the pgvector wall — **consistent** with, and the reason
  for, ADR-008's escape hatch. No change.
- **ADR-004 passage grounding** is fully honored by ADR-010 anchors + the citation-
  validity check. No change.
- **ADR-003 three channels + per-doc rights** map cleanly onto `source_channel` +
  the RIGHTS entity + ADR-012 denormalization. No change.
- **One thing to watch (flagged, not a contradiction):** ADR-011's default hosted
  embedding model could conflict with a strict data-residency answer to **open question
  #2**. This is *already mitigated* by the self-hostable BGE-M3 path — but if the user
  answers "hard residency for all tenants," the *default* flips to self-hosted, which is a
  P3 model-selection decision, not a P2 schema change. No ADR superseded; noted for P3/P5.

---

## 12. What Phase 3 inherits (handoff preview)

- **Retrieval contract:** hybrid lexical+vector, both keyed to the same **passage anchor**;
  retrieval returns child chunks, generation uses parent context (ADR-010/011).
- **Grounding substrate:** immutable anchors + a **deterministic citation-validity check**
  are available — P3 designs the grounding/eval mechanism on top (ADR-004).
- **Mandatory predicates:** every retrieval call P3 designs **must** carry tenant/rights
  predicates (ADR-012) — retrieval is never unfiltered.
- **Model decisions deferred to P3:** the *specific* embedding model, fusion method, and
  reranker (P2 fixed only the pluggable/versioned/hybrid shape).
- **Eval-gated cutover:** the blue/green re-embed mechanism is the hook P3's evals plug
  into for model changes.

---

## 13. Open questions for the user

Carried forward from P1 (still open) and refined by P2:

1. **Data residency (P1 #2, now sharper):** Is there a tenant class that legally **cannot**
   send text to a third-party embedding/LLM API? A "yes" flips ADR-011's default to
   self-hosted BGE-M3 for those tenants. *(needed by P3 model selection)*
2. **Partnerships vs. self-crawl (P1 #4):** Directly sizes the ingestion pipeline's
   acquire stage (adapters to build vs. feeds to license). *(P2/P5 build effort)*
3. **Initial corpus scope (P1 #6):** Broad-crawl vs. curated-deep changes dedup volume,
   parse cost, and whether the pgvector→dedicated escape hatch fires in year one. *(P5 cost)*
4. **Existing licensed content (P1 #3):** Determines how much of the "licensed" channel is
   real at MVP vs. roadmap. *(P2/P3)*
5. **New in P2 — parse quality bar / budget:** Local open parsers (Docling/Marker) vs.
   cloud (Textract/Document AI/LlamaParse) is a cost-vs-accuracy-vs-residency trade the
   user's budget answer (P1 #5) will settle. *(P5)*

---

## Sources

Data-architecture research grounding this phase (re-verify before relying — this space
moves fast):

- **Vector store scale & multi-tenancy:**
  [pgvector vs dedicated vector DBs — when Postgres is enough](https://zenvanriel.com/ai-engineer-blog/pgvector-vs-dedicated-vector-db/) ·
  [Postgres vector search compared: pgvector / pgvectorscale / ParadeDB / Lantern (2026)](https://www.web3aiblog.com/blog/postgres-vector-search-compared-pgvector-pgvectorscale-paradedb-lantern-2026) ·
  [pgvector vs Qdrant (2026)](https://open-techstack.com/blog/pgvector-vs-qdrant-2026/) ·
  [Top vector databases 2026 — production decision guide](https://medium.com/@pratik-rupareliya/top-15-vector-databases-in-2026-a-production-decision-guide-from-100-enterprise-deployments-dd58a04f51a5)
- **Embedding models (2026):**
  [Embedding models comparison — OpenAI vs Cohere vs Voyage vs BGE](https://reintech.io/blog/embedding-models-comparison-2026-openai-cohere-voyage-bge) ·
  [Embedding models: dimensions, price, MTEB specs](https://pecollective.com/tools/text-embedding-models-compared/) ·
  [Voyage 3.5 vs OpenAI vs Cohere (2026)](https://www.buildmvpfast.com/blog/best-embedding-model-comparison-voyage-openai-cohere-2026)
- **PDF parsing / OCR for RAG:**
  [Best PDF parsers for AI and RAG (2026)](https://www.firecrawl.dev/blog/best-pdf-parsers) ·
  [Parse PDFs for RAG locally with Docling](https://towardsdatascience.com/parse-pdfs-for-rag-locally-with-docling-rich-tables-no-cloud-upload/) ·
  [OCR Hinders RAG — cascading impact of OCR (arXiv)](https://arxiv.org/pdf/2412.02592) ·
  [Document parsing for RAG: complete guide 2026](https://www.omdena.com/blog/document-parsing-for-rag)
- **Chunking & passage anchoring:**
  [RAG chunking strategies 2026 — 8 methods compared](https://denser.ai/blog/rag-chunking-strategies/) ·
  [RAG chunking strategies: 2026 retrieval playbook](https://www.digitalapplied.com/blog/rag-chunking-strategies-2026-retrieval-quality-playbook) ·
  [Complete guide to document chunking for RAG](https://kaustavmukherjee-66179.medium.com/the-complete-guide-to-document-chunking-for-rag-ac312e6d635f)
- **Deduplication without DOIs:**
  [Scaling fuzzy deduplication: MinHash, LSH, Union-Find](https://medium.com/@zdj0712/scaling-fuzzy-deduplication-minhash-lsh-and-union-find-bb44622b30e8) ·
  [MinHash: Jaccard similarity, LSH, near-duplicate detection](https://mbrenndoerfer.com/writing/minhash-algorithm-jaccard-similarity-lsh-deduplication)

*Phase 2 completed 2026-07-21. Decisions ADR-006…012. Builds on ADR-001…005.*
