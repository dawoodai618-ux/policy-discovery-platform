"""The transport preserves every guarantee the serving core makes (ADR-020/022/038/047/058).

M2–M8 proved isolation, entitlement correctness, verify-then-emit ordering and Article 50 marking
as *library* properties. A transport is where those get quietly lost: a route that reads a tenant
from the request body, a 403 that confirms a foreign row exists, a stream that forgets to disclose,
a meter attributed to the document's scope instead of the caller's. These tests assert the
properties again at the edge, against the shipped application object rather than a parallel harness.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from policy_api.access.entitlements import AI_PLAN, BASELINE_PLAN, EntitlementsService
from policy_api.access.identity import Identity, InMemoryIdentityProvider
from policy_api.generation.arms import ModelArms
from policy_api.generation.extractive import ExtractiveGenerator
from policy_api.generation.verify import LexicalEntailmentJudge
from policy_api.http.app import create_app
from policy_api.http.context import AppContext
from policy_api.retrieval.rerank import LexicalOverlapReranker
from policy_api.retrieval.testing import Corpus, build_corpus, make_passage
from policy_api.saas.quota import QuotaBudget

# Cross-tenant isolation (g1) and entitlement correctness (g2) asserted at the transport edge.
pytestmark = [pytest.mark.g1, pytest.mark.g2]

_QUERY = "fiscal deficit percent of GDP"


@pytest.fixture
def context() -> AppContext:
    """Two tenants over one corpus, plus a passage private to tenant-b."""
    private = make_passage(
        "b-private",
        "The classified fiscal contingency reserve equals 2.1 percent of GDP.",
        kind="paragraph",
        parent_id="s1",
        char_start=0,
        tenant_scope="tenant-b",
        visibility="full_text",
    )
    corpus: Corpus = build_corpus(extra=[private])

    identity = InMemoryIdentityProvider()
    identity.register(
        "session-a", Identity(user_id="ua", tenant_id="tenant-a", roles=frozenset({"researcher"}))
    )
    identity.register(
        "session-b", Identity(user_id="ub", tenant_id="tenant-b", roles=frozenset({"researcher"}))
    )
    return AppContext(
        identity=identity,
        entitlements=EntitlementsService({"tenant-a": AI_PLAN, "tenant-b": AI_PLAN}, BASELINE_PLAN),
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        control_fields_by_id=corpus.control_fields_by_id,
        arms=ModelArms(
            tier="extractive",
            generator=ExtractiveGenerator(),
            judge=LexicalEntailmentJudge(),
            reranker=LexicalOverlapReranker(),
        ),
    )


@pytest.fixture
def client(context: AppContext) -> TestClient:
    return TestClient(create_app(context))


def _auth(session: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {session}"}


class TestAuthenticationIsTheOnlySourceOfTenant:
    def test_unauthenticated_request_is_refused(self, client: TestClient) -> None:
        assert client.post("/v1/ask", json={"query": _QUERY}).status_code == 401

    def test_unknown_session_is_refused(self, client: TestClient) -> None:
        response = client.post("/v1/ask", json={"query": _QUERY}, headers=_auth("forged"))
        assert response.status_code == 401

    def test_request_body_cannot_carry_a_tenant(self, client: TestClient) -> None:
        """The wire shape has no tenant field, so the attack is unrepresentable, not just rejected.

        Sending one is silently ignored by the schema — what matters is that the answer is still
        scoped to the *authenticated* tenant, which the isolation tests below prove.
        """
        response = client.post(
            "/v1/ask",
            json={"query": _QUERY, "tenant_id": "tenant-b", "tenant_scope": "tenant-b"},
            headers=_auth("session-a"),
        )
        assert response.status_code == 200
        assert "tenant" not in json.dumps(response.json()).lower()


class TestCrossTenantIsolationThroughHttp:
    def test_search_never_returns_a_foreign_tenants_passage(self, client: TestClient) -> None:
        response = client.post(
            "/v1/search",
            json={"query": "classified contingency reserve"},
            headers=_auth("session-a"),
        )
        assert response.status_code == 200
        ids = {p["id"] for p in response.json()["passages"]}
        assert "b-private" not in ids

    def test_owner_can_see_their_own_private_passage(self, client: TestClient) -> None:
        # The mirror case: isolation must not be indiscriminate denial.
        response = client.post(
            "/v1/search",
            json={"query": "classified contingency reserve"},
            headers=_auth("session-b"),
        )
        assert "b-private" in {p["id"] for p in response.json()["passages"]}

    def test_direct_passage_fetch_across_tenants_is_404_not_403(self, client: TestClient) -> None:
        # 403 would confirm the row exists. An existence oracle is a cross-tenant leak.
        forbidden = client.get("/v1/passages/b-private", headers=_auth("session-a"))
        missing = client.get("/v1/passages/no-such-passage", headers=_auth("session-a"))
        assert forbidden.status_code == 404
        assert forbidden.status_code == missing.status_code
        assert forbidden.json() == missing.json()

    def test_answer_never_cites_a_foreign_tenants_passage(self, client: TestClient) -> None:
        response = client.post(
            "/v1/ask",
            json={"query": "classified fiscal contingency reserve percent of GDP"},
            headers=_auth("session-a"),
        )
        body = response.json()
        cited = {a for c in body["claims"] for a in c["citation_anchor_ids"]}
        assert not any("b-private" in anchor for anchor in cited)


class TestAnswerContract:
    def test_grounded_answer_is_cited_and_disclosed(self, client: TestClient) -> None:
        body = client.post("/v1/ask", json={"query": _QUERY}, headers=_auth("session-a")).json()

        assert body["abstained"] is False
        assert body["claims"]
        for claim in body["claims"]:
            assert claim["citation_anchor_ids"]  # no uncited claim reaches the wire
        assert body["ai_disclosure"]  # Article 50 marking on the artifact
        assert body["model_stamp"].startswith("extractive:")

    def test_abstention_is_a_rendered_state_and_is_still_disclosed(
        self, client: TestClient
    ) -> None:
        body = client.post(
            "/v1/ask", json={"query": "boiling point of mercury"}, headers=_auth("session-a")
        ).json()

        assert body["abstained"] is True
        assert body["claims"] == []
        # An un-marked AI artifact is a compliance defect even when it says nothing (ADR-058).
        assert body["ai_disclosure"]

    def test_interaction_disclosure_is_served_up_front(self, client: TestClient) -> None:
        assert client.get("/v1/disclosure").json()["notice"]

    def test_health_reports_the_serving_tier(self, client: TestClient) -> None:
        body = client.get("/healthz").json()
        assert body["status"] == "ok"
        assert body["ai_tier"] == "extractive"


class TestStreamingOrderGuarantee:
    def _events(self, client: TestClient, query: str) -> list[tuple[str, dict[str, object]]]:
        with client.stream(
            "POST", "/v1/ask/stream", json={"query": query}, headers=_auth("session-a")
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            raw = "".join(response.iter_text())

        events: list[tuple[str, dict[str, object]]] = []
        for block in raw.split("\n\n"):
            if not block.strip():
                continue
            name = next(x[len("event: ") :] for x in block.splitlines() if x.startswith("event: "))
            data = next(x[len("data: ") :] for x in block.splitlines() if x.startswith("data: "))
            events.append((name, json.loads(data)))
        return events

    def test_sources_are_disclosed_before_any_claim(self, client: TestClient) -> None:
        names = [name for name, _ in self._events(client, _QUERY)]

        assert names[0] == "disclosure"
        assert "sources" in names
        assert names[-1] == "complete"
        # The ADR-047 ordering guarantee: real provenance lands before any assertion does.
        assert names.index("sources") < min(
            (i for i, n in enumerate(names) if n == "claim"), default=len(names)
        )

    def test_every_streamed_claim_is_cited(self, client: TestClient) -> None:
        claims = [data for name, data in self._events(client, _QUERY) if name == "claim"]
        assert claims
        for claim in claims:
            assert claim["citation_anchor_ids"]

    def test_unanswerable_stream_emits_abstention_not_silence(self, client: TestClient) -> None:
        names = [name for name, _ in self._events(client, "boiling point of mercury")]
        assert "abstention" in names
        assert "claim" not in names


class TestSaasLifecycle:
    def test_quota_is_enforced_before_the_expensive_path(
        self, client: TestClient, context: AppContext
    ) -> None:
        context.quota.set_budget("tenant-a", QuotaBudget(meter="ai_calls_per_day", limit=1))

        first = client.post("/v1/ask", json={"query": _QUERY}, headers=_auth("session-a"))
        second = client.post("/v1/ask", json={"query": _QUERY}, headers=_auth("session-a"))

        assert first.status_code == 200
        assert second.status_code == 429  # fail closed

    def test_usage_is_attributed_to_the_acting_tenant_not_the_content_scope(
        self, client: TestClient, context: AppContext
    ) -> None:
        # tenant-b asks over the SHARED corpus: the bill belongs to b, not to `shared`.
        client.post("/v1/ask", json={"query": _QUERY}, headers=_auth("session-b"))

        billed = {event.billing_tenant_id for event in context.meter.events()}
        assert billed == {"tenant-b"}

    def test_a_retry_carrying_the_same_idempotency_key_is_billed_once(
        self, client: TestClient, context: AppContext
    ) -> None:
        """The client-timeout-and-retry case M8's idempotent meter exists for.

        The guarantee only reaches the wire if the caller can name the retry, so the transport must
        pass ``Idempotency-Key`` through rather than minting its own per call.
        """
        headers = {**_auth("session-a"), "Idempotency-Key": "req-abc-123"}

        first = client.post("/v1/ask", json={"query": _QUERY}, headers=headers)
        second = client.post("/v1/ask", json={"query": _QUERY}, headers=headers)

        assert first.status_code == second.status_code == 200
        assert len(list(context.meter.events())) == 1

    def test_distinct_requests_are_billed_separately(
        self, client: TestClient, context: AppContext
    ) -> None:
        # The mirror case: de-duplication must not swallow genuinely separate usage.
        for key in ("req-1", "req-2"):
            client.post(
                "/v1/ask",
                json={"query": _QUERY},
                headers={**_auth("session-a"), "Idempotency-Key": key},
            )
        assert len(list(context.meter.events())) == 2


class TestCorsPosture:
    """A wildcard origin would let any page a signed-in user visits spend their quota and read
    their tenant's content under their own credentials. Hence: never ``*``, empty by default."""

    def test_no_origin_is_allowed_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from policy_api.http.app import _allowed_origins

        monkeypatch.delenv("POLICY_CORS_ORIGINS", raising=False)
        assert _allowed_origins() == []

    def test_configured_origins_are_parsed_exactly(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from policy_api.http.app import _allowed_origins

        monkeypatch.setenv("POLICY_CORS_ORIGINS", "https://a.example, https://b.example ,")
        assert _allowed_origins() == ["https://a.example", "https://b.example"]
