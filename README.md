# AI-Powered Policy Paper Discovery Platform

Multi-tenant, AI-native discovery platform for policy papers and grey literature.
Internal WIT/LUMS researchers + paying external institutions, one platform.

> **Status: M8 landed** (2026-08-02) — grounded single-doc AI = MVP, now SaaS-hardened. The
> corpus pipeline, four-stage retrieval, the two-path reader/search UI, and the L1+L2/L3
> grounded-generation serving path are built; M8 adds billing/metering, quotas, tenant-upload
> GA, SCIM provisioning, saved-search alerts and EU AI Act Art. 50 disclosures (real logic,
> managed vendors as seams). The four release gates are non-bypassable from M3. **M9
> (synthesis & scale — trigger-promoted, POST-MVP) is next.** See
> [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) for the milestone backlog and
> [`ARCHITECTURE_PLAN.md`](ARCHITECTURE_PLAN.md) / [`plan/decisions/ADR.md`](plan/decisions/ADR.md)
> for the source of truth.

## Layout

```
apps/api/        FastAPI — retrieval, generation, entitlements, admin, billing
apps/web/        TypeScript/Next.js — reader, search, admin
apps/ingest/     Temporal workers — acquire→parse→dedup→chunk→embed→index
packages/schema/ Shared canonical Work/Document/Manifestation/Passage schema + types
eval/            Tier-1 retrieval + Tier-2 generation eval harness
infra/           Terraform/OpenTofu + Helm
docs/            Specs (planning record lives in plan/)
```

## Toolchain

- **Python 3.12+** with [uv](https://docs.astral.sh/uv/) (workspace, locked).
- **TypeScript** with [pnpm](https://pnpm.io/) workspaces.

## Run / test / lint

```bash
# Python (apps/api, apps/ingest, packages/schema, eval) — uv workspace
uv sync                      # install locked deps
uv run pytest                # all Python tests
uv run ruff check .          # lint      ·  uv run ruff format .   to format
uv run mypy .                # type-check

# TypeScript (apps/web) — pnpm workspaces
pnpm install
pnpm test                    # vitest
pnpm lint                    # eslint    ·  pnpm format  (prettier)
pnpm typecheck               # tsc --noEmit
```

CI (GitHub Actions, `.github/workflows/ci.yml`) runs lint + format-check + typecheck +
tests for both stacks on every PR. The four release gates (see `CLAUDE.md`) become
non-bypassable pipeline checks from M3.
