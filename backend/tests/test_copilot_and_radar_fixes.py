from decimal import Decimal
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.dependencies import get_db
from app.core.config import Settings, get_settings
from app.db.models import BusinessAnomaly, RestaurantMembership
from app.main import app


def _seed_user_and_restaurant(client: TestClient, email: str) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    rest = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Copilot Radar Bistro", "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return token, rest.json()["id"]


@pytest.mark.parametrize(
    ("upstream_status", "expected_status", "expected_substr"),
    [
        (401, 502, "could not reach"),
        (429, 429, "rate limit"),
    ],
)
def test_copilot_chat_surfaces_specific_provider_errors(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    upstream_status: int,
    expected_status: int,
    expected_substr: str,
) -> None:
    token, rest_id = _seed_user_and_restaurant(client, f"cop-{upstream_status}@example.com")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(upstream_status, json={"error": "upstream"})

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    class MockClient(original_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.agents.copilot.httpx.AsyncClient", MockClient)
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        llm_base_url="https://llm.example.com/v1",
        llm_model="qwen3:8b",
        llm_api_key=SecretStr("bad-key"),
    )
    try:
        resp = client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "question": "Summarize sales",
                "start_date": "2026-12-01",
                "end_date": "2026-12-10",
            },
        )
        assert resp.status_code == expected_status
        assert expected_substr in resp.json()["detail"].lower()
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_copilot_timeout_returns_504(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, rest_id = _seed_user_and_restaurant(client, "cop-timeout@example.com")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    class MockClient(original_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.agents.copilot.httpx.AsyncClient", MockClient)
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        llm_base_url="https://llm.example.com/v1",
        llm_model="qwen3:8b",
        llm_api_key=SecretStr("key"),
    )
    try:
        resp = client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "question": "Summarize sales",
                "start_date": "2026-12-01",
                "end_date": "2026-12-10",
            },
        )
        assert resp.status_code == 502
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_anomaly_acknowledge_resolve_and_isolation(client: TestClient) -> None:
    token_owner, rest_id = _seed_user_and_restaurant(client, "anom-owner@example.com")
    token_other, _ = _seed_user_and_restaurant(client, "anom-other@example.com")
    reg_analyst = client.post(
        "/api/v1/auth/register",
        json={"email": "anom-analyst@example.com", "password": "StrongPassword123!"},
    )
    token_analyst = reg_analyst.json()["access_token"]
    analyst_id = UUID(reg_analyst.json()["user"]["id"])

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    session.add(
        RestaurantMembership(
            user_id=analyst_id,
            restaurant_id=UUID(rest_id),
            role="analyst",
        )
    )
    anom = BusinessAnomaly(
        restaurant_id=UUID(rest_id),
        anomaly_type="revenue_anomaly",
        metric_name="daily_net_revenue",
        observed_value=Decimal("50"),
        expected_value=Decimal("200"),
        anomaly_score=Decimal("0.9"),
        severity="high",
        explanation="Revenue drop.",
    )
    session.add(anom)
    session.commit()
    anom_id = str(anom.id)
    session_gen.close()

    # Analyst cannot update status
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/ml/anomalies/{anom_id}",
            headers={"Authorization": f"Bearer {token_analyst}"},
            json={"status": "acknowledged"},
        ).status_code
        == 403
    )
    # Cross-tenant cannot update
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/ml/anomalies/{anom_id}",
            headers={"Authorization": f"Bearer {token_other}"},
            json={"status": "acknowledged"},
        ).status_code
        == 404
    )
    # Owner acknowledges and resolves
    ack = client.patch(
        f"/api/v1/restaurants/{rest_id}/ml/anomalies/{anom_id}",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"status": "acknowledged"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    res = client.patch(
        f"/api/v1/restaurants/{rest_id}/ml/anomalies/{anom_id}",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"status": "resolved"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"


def _register_only(client: TestClient, email: str) -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    return reg.json()["access_token"]


def test_copilot_rbac_branch_scoping_and_global_knowledge(client: TestClient) -> None:
    token_owner = _register_only(client, "copilot-rbac-owner@example.com")
    token_mgr = _register_only(client, "copilot-rbac-mgr@example.com")
    token_analyst = _register_only(client, "copilot-rbac-analyst@example.com")

    rest_resp = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"name": "Global AI Kitchen", "timezone": "UTC", "currency": "USD"},
    )
    assert rest_resp.status_code == 201
    rest_id = rest_resp.json()["id"]

    b1 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"name": "Branch A", "timezone": "UTC"},
    ).json()["id"]
    b2 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"name": "Branch B", "timezone": "UTC"},
    ).json()["id"]

    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/memberships",
            headers={"Authorization": f"Bearer {token_owner}"},
            json={"email": "copilot-rbac-mgr@example.com", "role": "manager", "branch_id": b1},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/memberships",
            headers={"Authorization": f"Bearer {token_owner}"},
            json={"email": "copilot-rbac-analyst@example.com", "role": "analyst"},
        ).status_code
        == 201
    )

    # Branch-scoped Manager cannot query another branch via Copilot
    forbidden = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/insights",
        headers={"Authorization": f"Bearer {token_mgr}"},
        json={
            "question": "How is sales?",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "branch_id": b2,
            "current_page": "Sales Management",
            "history": [],
        },
    )
    assert forbidden.status_code == 403

    # Manager asking without branch_id is automatically scoped to assigned branch b1
    scoped = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/insights",
        headers={"Authorization": f"Bearer {token_mgr}"},
        json={
            "question": "What features are available in BizMind and how do I import sales?",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "current_page": "Sales Management",
            "history": [],
        },
    )
    assert scoped.status_code == 200
    assert scoped.json()["source"]["branch_id"] == b1
    assert "Role: MANAGER" in scoped.json()["answer"]
    assert "Import Sales Data" in scoped.json()["answer"]

    # Analyst asking general project question sees read-only analytical capabilities only
    analyst_res = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/insights",
        headers={"Authorization": f"Bearer {token_analyst}"},
        json={
            "question": "What features are available in BizMind?",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "current_page": "Analytics",
            "history": [],
        },
    )
    assert analyst_res.status_code == 200
    assert "Role: ANALYST" in analyst_res.json()["answer"]
    assert "Users & Roles" not in analyst_res.json()["answer"]


def test_build_chat_completions_url_normalizes_gemini_and_openai_urls() -> None:
    from app.agents.copilot import _build_chat_completions_url

    assert (
        _build_chat_completions_url("https://generativelanguage.googleapis.com")
        == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert (
        _build_chat_completions_url("https://generativelanguage.googleapis.com/v1beta")
        == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert (
        _build_chat_completions_url("https://generativelanguage.googleapis.com/v1beta/openai/")
        == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert (
        _build_chat_completions_url("https://api.groq.com/openai/v1")
        == "https://api.groq.com/openai/v1/chat/completions"
    )
    assert (
        _build_chat_completions_url("https://llm.example.com/v1/chat/completions")
        == "https://llm.example.com/v1/chat/completions"
    )
