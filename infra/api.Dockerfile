# The API image. Targets a free CPU host (Hugging Face Spaces, Fly.io, Render) — which is the
# whole point of ADR-059: with local models there is no inference vendor to pay, so the only
# hosting requirement is enough RAM to hold the weights.
#
# Two deliberate choices:
#
#  * **The extractive tier is the default.** It needs no weights, no daemon and no key, so a bare
#    image serves grounded, cited, verified answers on first boot. `POLICY_AI_TIER=local` with the
#    local-models extra installed upgrades the judge; nothing about the correctness path changes.
#  * **Runs as a non-root user.** The container parses untrusted document text (ADR-026), so the
#    process that touches it should not own the filesystem it runs on.

FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_SYSTEM_PYTHON=1 \
    # Model caches live under the app dir so a read-only or non-writable $HOME does not break
    # first-run weight download on a managed host.
    HF_HOME=/app/.cache/huggingface \
    POLICY_AI_TIER=extractive

WORKDIR /app

# libgomp is required by onnxruntime (fastembed's backend); curl is the healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Dependency layer first: manifests and lockfile only, so a source edit does not re-resolve.
COPY pyproject.toml uv.lock ./
COPY packages/schema/pyproject.toml packages/schema/
COPY apps/api/pyproject.toml apps/api/
COPY apps/ingest/pyproject.toml apps/ingest/
COPY eval/pyproject.toml eval/

COPY packages/ packages/
COPY apps/ apps/
COPY eval/ eval/

RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 policy \
    && mkdir -p /app/.cache/huggingface \
    && chown -R policy:policy /app
USER policy

EXPOSE 8000

# /healthz reports the resolved tier, so an orchestrator restarting a container that silently
# fell back to a different arm is visible rather than invisible.
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://localhost:8000/healthz || exit 1

CMD ["uv", "run", "--no-dev", "uvicorn", "policy_api.http.app:app", \
     "--host", "0.0.0.0", "--port", "8000"]
