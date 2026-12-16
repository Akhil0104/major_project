import json
from datetime import date
from decimal import Decimal
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.db.models import SaleLine
from app.main import app


def create_restaurant(client: TestClient) -> tuple[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": "copilot-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = registration["access_token"]
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Copilot Restaurant", "timezone": "UTC", "currency": "USD"},
    )
    assert response.status_code == 201
    return token, response.json()["id"]


def override_copilot_settings(**kwargs: object) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        llm_base_url=kwargs.get("llm_base_url"),  # type: ignore[arg-type]
        llm_model=kwargs.get("llm_model"),  # type: ignore[arg-type]
        llm_api_key=kwargs.get("llm_api_key"),  # type: ignore[arg-type]
    )


def mock_httpx_transport(monkeypatch, handler) -> None:
    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    class MockedAsyncClient(original_async_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.agents.copilot.httpx.AsyncClient", MockedAsyncClient)


def test_copilot_requires_server_side_provider_configuration(
    client: TestClient,
    monkeypatch,
) -> None:
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected outbound HTTP call to {request.url}")

    mock_httpx_transport(monkeypatch, fail_if_called)
    token, restaurant_id = create_restaurant(client)
    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What were my sales?",
            "start_date": date.today().isoformat(),
            "end_date": date.today().isoformat(),
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The copilot LLM provider is not configured."


@pytest.mark.parametrize(
    "overrides",
    [
        {"llm_base_url": "http://localhost:11434/v1", "llm_model": None, "llm_api_key": None},
        {
            "llm_base_url": "http://localhost:11434/v1",
            "llm_model": "qwen3:8b",
            "llm_api_key": None,
        },
        {
            "llm_base_url": None,
            "llm_model": "qwen3:8b",
            "llm_api_key": SecretStr("test-secret-key"),
        },
        {
            "llm_base_url": "   ",
            "llm_model": "qwen3:8b",
            "llm_api_key": SecretStr("test-secret-key"),
        },
        {
            "llm_base_url": "http://localhost:11434/v1",
            "llm_model": "   ",
            "llm_api_key": SecretStr("test-secret-key"),
        },
        {
            "llm_base_url": "http://localhost:11434/v1",
            "llm_model": "qwen3:8b",
            "llm_api_key": SecretStr("   "),
        },
        {
            "llm_base_url": "localhost:11434/v1",
            "llm_model": "qwen3:8b",
            "llm_api_key": SecretStr("test-secret-key"),
        },
    ],
)
def test_copilot_rejects_incomplete_or_invalid_provider_configuration(
    client: TestClient,
    monkeypatch,
    overrides: dict[str, object],
) -> None:
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected outbound HTTP call to {request.url}")

    mock_httpx_transport(monkeypatch, fail_if_called)
    token, restaurant_id = create_restaurant(client)
    override_copilot_settings(**overrides)

    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What were my sales?",
            "start_date": date.today().isoformat(),
            "end_date": date.today().isoformat(),
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The copilot LLM provider is not configured."


def test_copilot_answers_from_authorized_sales_evidence(
    client: TestClient,
    monkeypatch,
) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today()
    from app.api.dependencies import get_db

    session_generator = app.dependency_overrides[get_db]()
    session = next(session_generator)
    session.add(
        SaleLine(
            restaurant_id=UUID(restaurant_id),
            business_date=today,
            item_name="Tea",
            quantity=Decimal("2"),
            unit_price=Decimal("3"),
            total_amount=Decimal("6"),
        )
    )
    session.commit()
    session_generator.close()

    override_copilot_settings(
        llm_base_url="https://llm.example.invalid/v1",
        llm_model="test-model",
        llm_api_key=SecretStr("test-key"),
    )

    async def fake_provider(question, history, evidence, settings):
        assert question == "How much tea revenue was recorded?"
        assert history == [{"role": "user", "content": "Hello"}]
        assert evidence["revenue"] == "6.0000"
        return "Recorded revenue was USD 6.0000."

    monkeypatch.setattr("app.agents.copilot._complete_with_provider", fake_provider)
    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
        headers=headers,
        json={
            "question": "How much tea revenue was recorded?",
            "start_date": today.isoformat(),
            "end_date": today.isoformat(),
            "history": [{"role": "user", "content": "Hello"}],
        },
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Recorded revenue was USD 6.0000."
    assert response.json()["source"]["sales_line_count"] == 1


def test_copilot_calls_configured_provider_and_returns_valid_response(
    client: TestClient,
    monkeypatch,
) -> None:
    token, restaurant_id = create_restaurant(client)
    override_copilot_settings(
        llm_base_url="https://llm.example.invalid/v1/",
        llm_model="test-model",
        llm_api_key=SecretStr("super-secret-provider-key"),
    )

    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "No sales were recorded for today."}}]},
        )

    mock_httpx_transport(monkeypatch, handler)
    today = date.today().isoformat()
    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What were my sales?",
            "start_date": today,
            "end_date": today,
        },
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "No sales were recorded for today."
    assert captured["url"] == "https://llm.example.invalid/v1/chat/completions"
    assert captured["auth"] == "Bearer super-secret-provider-key"
    assert captured["body"]["model"] == "test-model"


@pytest.mark.parametrize("upstream_status", [404, 401])
def test_copilot_returns_502_on_provider_http_errors_without_leaking_secrets(
    client: TestClient,
    monkeypatch,
    caplog,
    upstream_status: int,
) -> None:
    secret_value = "super-secret-provider-key"
    token, restaurant_id = create_restaurant(client)
    override_copilot_settings(
        llm_base_url="https://llm.example.invalid/v1",
        llm_model="test-model",
        llm_api_key=SecretStr(secret_value),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(upstream_status, json={"error": "upstream failure"})

    mock_httpx_transport(monkeypatch, handler)
    today = date.today().isoformat()
    with caplog.at_level("ERROR"):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "question": "What were my sales?",
                "start_date": today,
                "end_date": today,
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == "The copilot could not reach its configured LLM provider."
    assert "answer" not in response.json()
    assert secret_value not in response.text
    assert f"HTTP {upstream_status}" in caplog.text
    assert secret_value not in caplog.text


def test_copilot_returns_502_on_provider_connection_failure(
    client: TestClient,
    monkeypatch,
    caplog,
) -> None:
    secret_value = "super-secret-provider-key"
    token, restaurant_id = create_restaurant(client)
    override_copilot_settings(
        llm_base_url="https://llm.example.invalid/v1",
        llm_model="test-model",
        llm_api_key=SecretStr(secret_value),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    mock_httpx_transport(monkeypatch, handler)
    today = date.today().isoformat()
    with caplog.at_level("ERROR"):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "question": "What were my sales?",
                "start_date": today,
                "end_date": today,
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == "The copilot could not reach its configured LLM provider."
    assert secret_value not in response.text
    assert "ConnectError" in caplog.text
    assert secret_value not in caplog.text


def test_copilot_multi_domain_branch_evidence_and_deterministic_insights(
    client: TestClient,
    monkeypatch,
) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today().isoformat()

    branch = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()
    tomato = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={"name": "Tomato", "unit": "kg", "unit_cost": "3.00", "current_stock": "0"},
    ).json()
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/inventory/adjustments",
        headers=headers,
        json={"branch_id": branch["id"], "ingredient_id": tomato["id"], "quantity_delta": "5"},
    )
    client.patch(
        f"/api/v1/restaurants/{restaurant_id}/inventory/branches/{branch['id']}/ingredients/{tomato['id']}/thresholds",
        headers=headers,
        json={"low_stock_threshold": "8"},
    )
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "branch_id": branch["id"],
            "business_date": today,
            "item_name": "Pasta",
            "quantity": "4",
            "unit_price": "15.00",
        },
    )
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/expenses",
        headers=headers,
        json={
            "branch_id": branch["id"],
            "category": "Utilities",
            "amount": "25.00",
            "expense_date": today,
        },
    )

    # Deterministic insights work without any LLM provider configured
    inv_insights = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/insights",
        headers=headers,
        json={
            "question": "Which inventory items are low on stock?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch["id"],
        },
    )
    assert inv_insights.status_code == 200
    inv_body = inv_insights.json()
    assert "1 low-stock alert(s)" in inv_body["answer"]
    assert inv_body["source"]["branch_id"] == branch["id"]
    assert "inventory" in inv_body["source"]["domains"]

    fin_insights = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/insights",
        headers=headers,
        json={
            "question": "What are my expenses and net profit?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch["id"],
        },
    )
    assert fin_insights.status_code == 200
    assert "operational expenses USD 25.0000" in fin_insights.json()["answer"]
    assert "net operating result USD 35.0000" in fin_insights.json()["answer"]

    # Configured LLM receives multi-domain evidence
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Main branch revenue is USD 60.0000 with 1 low-stock alert."
                        }
                    }
                ]
            },
        )

    override_copilot_settings(
        llm_base_url="http://localhost:11434/v1",
        llm_model="test-model",
        llm_api_key=SecretStr("local-key"),
    )
    mock_httpx_transport(monkeypatch, handler)
    chat_resp = client.post(
        f"/api/v1/restaurants/{restaurant_id}/copilot/chat",
        headers=headers,
        json={
            "question": "Give me a branch status update",
            "start_date": today,
            "end_date": today,
            "branch_id": branch["id"],
        },
    )
    assert chat_resp.status_code == 200
    user_prompt = captured_payload["messages"][-1]["content"]  # type: ignore[index]
    assert "'low_stock_count': 1" in user_prompt
    assert "'total_expenses': '25.0000'" in user_prompt

    # Cross-restaurant branch_id rejected with 404
    other_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "copilot-other-branch@example.com", "password": "a-secure-test-password"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other_reg['access_token']}"}
    other_rest = client.post(
        "/api/v1/restaurants",
        headers=other_headers,
        json={"name": "Other Cafe", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    assert (
        client.post(
            f"/api/v1/restaurants/{other_rest}/copilot/insights",
            headers=other_headers,
            json={
                "question": "Check stock",
                "start_date": today,
                "end_date": today,
                "branch_id": branch["id"],
            },
        ).status_code
        == 404
    )
