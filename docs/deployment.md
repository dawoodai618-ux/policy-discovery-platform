# Deployment

Three components, each on a free tier. This is possible only because of **ADR-059**: with the model
tier local, there is no inference vendor to pay, so hosting is the entire running cost.

| Component | Target | Why |
|---|---|---|
| Web (Next.js) | **Vercel** | Native Next.js host; the app builds to 3 routes |
| API (FastAPI) | **Hugging Face Spaces** (Docker, 2 vCPU / 16 GB) | The only free tier with room for the model weights |
| Database | **Supabase** (Postgres 17 + pgvector 0.8) | Already provisioned and migrated |

Render/Fly free tiers are 256–512 MB and cannot hold the NLI judge, which is why the API goes to
Spaces. On the extractive tier the API needs no weights at all and will run anywhere.

---

## 1. Database

Already done — `access.schema_migrations` records versions 1–3. To bring a fresh database up:

```bash
export DATABASE_URL='postgresql://…'
uv run policy-migrate
```

The runner is idempotent, so it is safe on every deploy. Verify RLS is not just enabled but
**forced** (without FORCE the table owner — which is who the app connects as — bypasses isolation):

```sql
SELECT relname, relrowsecurity, relforcerowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'access' AND relname IN ('documents','passages');
-- both columns must be true for both tables
```

## 2. API → Hugging Face Spaces

1. Create a **Docker** Space.
2. Point it at this repo, with `infra/api.Dockerfile` as the Dockerfile.
3. Set these as **Secrets** (never in the repo):

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | the Supabase connection string |
   | `POLICY_AI_TIER` | `extractive` (or `local` once weights are baked in) |

4. The Space exposes port 8000. Confirm with `GET /healthz` — it reports the resolved tier, so a
   container that silently fell back to a different arm is visible.

**Do not set `ANTHROPIC_API_KEY`.** With no key present, `resolve_arms` never selects the hosted
tier, which is the safeguard against an accidental billable deploy.

## 3. Web → Vercel

```bash
cd apps/web
vercel --prod
```

Set one environment variable in the Vercel project:

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_BASE` | the Space's public URL, e.g. `https://<user>-<space>.hf.space` |

Vercel auto-detects Next.js; the root directory is `apps/web`.

## 4. CORS

The browser calls the API cross-origin once the two are on different hosts. Set the allowed origin
to the Vercel deployment URL — not `*`, which would let any page spend a signed-in user's quota.

## Running it all locally

```bash
# terminal 1 — API
uv run uvicorn policy_api.http.app:app --port 8000

# terminal 2 — web
cd apps/web && NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 pnpm dev
```

Then open <http://localhost:3000>. Ask *"What was the fiscal deficit in 2023?"* — the answer streams
a cited claim; clicking the citation opens the reader with the source passage highlighted. Ask
*"What is the boiling point of mercury?"* and it abstains.

### Optional: the fluent local arm

```bash
uv sync --extra local-models      # NLI judge + BGE reranker weights
ollama serve && ollama pull qwen3:4b
export POLICY_AI_TIER=local OLLAMA_MODEL=qwen3:4b
```

**Measured on CPU-only hardware, this arm takes ~110 s per answer** and does not meet ADR-047's
<3 s first-claim target; the extractive arm does, in milliseconds. Do not set `OLLAMA_THINK=0` to
speed it up — measured at ~10 s, it fabricates answers to unanswerable questions and corrupts
figures. ADR-032 governs: a cost lever may not lower the correctness floor.

## What is not covered here

Per ADR-058 these remain seams, unchanged by this deployment: the Stripe/Metronome meter, the WorkOS
SCIM endpoint, the Redis rate-limit store, alert delivery, the API gateway, the SOC 2 observation
window and the external pen test. The metering, quota, provisioning and disclosure *logic* is real
and tested; the managed dependency behind each is procurement, not code.
