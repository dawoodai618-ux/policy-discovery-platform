"""The FastAPI application — the runtime the M5/M7/M8 logic is served over.

``create_app`` takes its :class:`~policy_api.http.context.AppContext` explicitly rather than
building one from module-level globals, so the same application object serves a test with
in-memory stores and a deployment with Postgres + pgvector. That is what makes the isolation tests
in ``test_http_api.py`` meaningful: they exercise the *shipped* app, not a parallel test harness.

Run locally::

    uv run uvicorn policy_api.http.app:app --reload
"""

from __future__ import annotations

from fastapi import FastAPI

from policy_api.http.context import AppContext
from policy_api.http.routes import router

API_TITLE = "Policy Paper Discovery API"
API_VERSION = "1.0.0"


def create_app(context: AppContext) -> FastAPI:
    """Build the application around an already-assembled context."""
    application = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        summary="Grounded, cited, verified answers over policy papers and grey literature.",
    )
    application.state.context = context
    application.include_router(router)
    return application


def build_default_context() -> AppContext:
    """Assemble the demo/dev context: in-memory stores over the deterministic sample corpus.

    The Postgres-backed assembly lands with the deployment target (B4); keeping the entry point
    here means switching stores is a change to this function alone.
    """
    from policy_api.access.entitlements import AI_PLAN, BASELINE_PLAN, EntitlementsService
    from policy_api.access.identity import Identity, InMemoryIdentityProvider
    from policy_api.retrieval.testing import build_corpus

    corpus = build_corpus()
    identity = InMemoryIdentityProvider()
    identity.register(
        "dev-session",
        Identity(user_id="dev", tenant_id="tenant-a", roles=frozenset({"researcher"})),
    )
    return AppContext(
        identity=identity,
        entitlements=EntitlementsService({"tenant-a": AI_PLAN}, BASELINE_PLAN),
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        control_fields_by_id=corpus.control_fields_by_id,
    )


app = create_app(build_default_context())

__all__ = ["API_TITLE", "API_VERSION", "app", "build_default_context", "create_app"]
