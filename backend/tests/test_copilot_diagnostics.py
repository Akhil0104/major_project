import asyncio
import logging
from datetime import date
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agents.copilot import (
    CopilotState,
    LLMProviderError,
    _sanitize_llm_base_url,
    build_deterministic_copilot_answer,
    generate_grounded_answer,
    retrieve_sales_evidence,
)
from app.api.dependencies import get_db
from app.core.config import Settings, get_settings
from app.db.models import Restaurant, RestaurantMembership, SaleLine, User
from app.main import app


def _make_settings(
    *,
    llm_base_url: str | None = "http://user:url-secret@localhost:11434/v1?token=qs-secret#frag",
    llm_model: str | None = "qwen3:8b",
    llm_api_key: SecretStr | None = SecretStr("sk-super-secret-llm-api-key-987654"),
) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        llm_base_url=llm_base_url,
        llm_model=llm_model,
        llm_api_key=llm_api_key,
    )


def _mock_httpx(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    class MockedAsyncClient(original_async_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.agents.copilot.httpx.AsyncClient", MockedAsyncClient)


def _seed_unit_restaurant(client: TestClient):
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    user = User(email="unit-copilot@example.com", password_hash="hashed-not-logged")
    session.add(user)
    session.flush()
    restaurant = Restaurant(
        name="Secret Bistro Name",
        timezone="UTC",
        currency="USD",
    )
    session.add(restaurant)
    session.flush()
    session.add(
        RestaurantMembership(
            user_id=user.id,
            restaurant_id=restaurant.id,
            role="owner",
        )
    )
    session.add(
        SaleLine(
            restaurant_id=restaurant.id,
            business_date=date.today(),
            item_name="Truffle Pasta",
            quantity=Decimal("3"),
            unit_price=Decimal("20"),
            total_amount=Decimal("60"),
        )
    )
    session.commit()
    return session_gen, session, restaurant


def _assert_no_secrets_in_logs(caplog: pytest.LogCaptureFixture, *forbidden: str) -> None:
    for record in caplog.records:
        serialized = f"{record.getMessage()} {record.__dict__}"
        for secret in forbidden:
            assert secret not in serialized


def test_sanitize_llm_base_url_strips_credentials_query_and_fragment() -> None:
    sanitized = _sanitize_llm_base_url(
        "https://admin:my-pass@ollama.internal:11434/v1/?api_key=leak#fragment"
    )
    assert sanitized == "https://ollama.internal:11434/v1"
    assert _sanitize_llm_base_url(None) == "unconfigured"
    assert _sanitize_llm_base_url("not-a-url") == "invalid-url"


def test_unit_retrieve_sales_evidence_logs_domains_without_restaurant_pii(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    session_gen, session, restaurant = _seed_unit_restaurant(client)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    state: CopilotState = {
        "question": "What are my sales?",
        "history": [],
        "restaurant_id": restaurant.id,
        "branch_id": None,
        "start_date": date.today(),
        "end_date": date.today(),
        "evidence": {},
        "answer": "",
    }
    result = retrieve_sales_evidence(session, state)
    session_gen.close()
    evidence = result["evidence"]
    assert evidence["revenue"] == "60.0000"
    assert "sales" in evidence["domains"]
    assert any(
        getattr(r, "event", None) == "copilot.evidence.retrieve.complete"
        for r in caplog.records
    )
    _assert_no_secrets_in_logs(caplog, "Secret Bistro Name", "Truffle Pasta")


def test_unit_generate_grounded_answer_success_logs_sanitized_metadata(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer sk-super-secret-llm-api-key-987654"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Verified revenue is USD 60.00."}}]},
        )

    _mock_httpx(monkeypatch, handler)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    state: CopilotState = {
        "question": "Summarize sales",
        "history": [],
        "restaurant_id": uuid4(),
        "branch_id": None,
        "start_date": date.today(),
        "end_date": date.today(),
        "evidence": {"domains": ["sales", "orders"], "revenue": "60.00"},
        "answer": "",
    }
    result = asyncio.run(
        generate_grounded_answer(
            _make_settings(llm_base_url="http://localhost:11434/v1"), state
        )
    )
    assert result["answer"] == "Verified revenue is USD 60.00."

    start_log = next(
        r for r in caplog.records if getattr(r, "event", None) == "copilot.llm.request.start"
    )
    complete_log = next(
        r for r in caplog.records if getattr(r, "event", None) == "copilot.llm.request.complete"
    )
    assert getattr(start_log, "llm_model") == "qwen3:8b"
    assert getattr(start_log, "llm_base_url") == "http://localhost:11434/v1"
    assert getattr(start_log, "evidence_domains") == ["sales", "orders"]
    assert getattr(complete_log, "http_status_category") == "2xx"

    _assert_no_secrets_in_logs(
        caplog,
        "sk-super-secret-llm-api-key-987654",
        "url-secret",
        "qs-secret",
        "#frag",
        "Authorization",
        "Summarize sales",
    )


@pytest.mark.parametrize(
    ("exc_factory", "expected_event", "expected_failure_type"),
    [
        (
            lambda req: httpx.ConnectError("Connection refused", request=req),
            "copilot.llm.request.connection_error",
            "connection_error",
        ),
        (
            lambda req: httpx.ReadTimeout("Timed out", request=req),
            "copilot.llm.request.timeout",
            "timeout",
        ),
    ],
)
def test_unit_generate_grounded_answer_handles_connection_and_timeout_failures(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    exc_factory,
    expected_event: str,
    expected_failure_type: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_factory(request)

    _mock_httpx(monkeypatch, handler)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    state: CopilotState = {
        "question": "Check sales",
        "history": [],
        "restaurant_id": uuid4(),
        "branch_id": None,
        "start_date": date.today(),
        "end_date": date.today(),
        "evidence": {"domains": ["sales"]},
        "answer": "",
    }
    with pytest.raises(LLMProviderError):
        asyncio.run(generate_grounded_answer(_make_settings(), state))

    err_log = next(r for r in caplog.records if getattr(r, "event", None) == expected_event)
    assert getattr(err_log, "failure_type") == expected_failure_type
    assert getattr(err_log, "http_status_category") == "none"
    assert getattr(err_log, "llm_base_url") == "http://localhost:11434/v1"
    _assert_no_secrets_in_logs(caplog, "sk-super-secret-llm-api-key-987654", "url-secret")


@pytest.mark.parametrize(
    ("status_code", "expected_category"),
    [(401, "4xx"), (500, "5xx")],
)
def test_unit_generate_grounded_answer_handles_http_errors(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    status_code: int,
    expected_category: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"error": "sk-super-secret-llm-api-key-987654"})

    _mock_httpx(monkeypatch, handler)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    state: CopilotState = {
        "question": "Check sales",
        "history": [],
        "restaurant_id": uuid4(),
        "branch_id": None,
        "start_date": date.today(),
        "end_date": date.today(),
        "evidence": {"domains": ["sales"]},
        "answer": "",
    }
    with pytest.raises(LLMProviderError):
        asyncio.run(generate_grounded_answer(_make_settings(), state))

    err_log = next(
        r for r in caplog.records if getattr(r, "event", None) == "copilot.llm.request.http_error"
    )
    assert getattr(err_log, "http_status_category") == expected_category
    assert getattr(err_log, "failure_type") == "http_error"
    _assert_no_secrets_in_logs(caplog, "sk-super-secret-llm-api-key-987654", "url-secret")


@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: httpx.Response(200, content=b""),
        lambda: httpx.Response(200, content=b"{invalid-json"),
        lambda: httpx.Response(200, json={"choices": []}),
        lambda: httpx.Response(200, json={"choices": [{"message": {}}]}),
        lambda: httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
    ],
)
def test_unit_generate_grounded_answer_handles_empty_and_malformed_responses(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    response_factory,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response_factory()

    _mock_httpx(monkeypatch, handler)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    state: CopilotState = {
        "question": "Check sales",
        "history": [],
        "restaurant_id": uuid4(),
        "branch_id": None,
        "start_date": date.today(),
        "end_date": date.today(),
        "evidence": {"domains": ["sales"]},
        "answer": "",
    }
    with pytest.raises(LLMProviderError):
        asyncio.run(generate_grounded_answer(_make_settings(), state))

    err_log = next(
        r
        for r in caplog.records
        if getattr(r, "event", None) == "copilot.llm.request.invalid_response"
    )
    assert getattr(err_log, "failure_type") == "invalid_response"
    _assert_no_secrets_in_logs(caplog, "sk-super-secret-llm-api-key-987654")


def test_unit_deterministic_fallback_logs_activation(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    session_gen, session, restaurant = _seed_unit_restaurant(client)
    caplog.set_level(logging.INFO, logger="app.agents.copilot")

    result = build_deterministic_copilot_answer(
        session=session,
        restaurant_id=restaurant.id,
        question="Summarize sales",
        start_date=date.today(),
        end_date=date.today(),
    )
    session_gen.close()
    assert "USD 60.0000" in result["answer"]
    fallback_log = next(
        r
        for r in caplog.records
        if getattr(r, "event", None) == "copilot.deterministic_fallback.activated"
    )
    assert "sales" in getattr(fallback_log, "evidence_domains")
    _assert_no_secrets_in_logs(caplog, "Secret Bistro Name", "Truffle Pasta")


def test_integration_copilot_chat_insights_failures_and_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="app")
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "diag-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = reg["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Diagnostic Cafe", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_id = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Downtown", "timezone": "UTC"},
    ).json()["id"]

    today = date.today().isoformat()
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_id,
            "business_date": today,
            "item_name": "Espresso",
            "quantity": "2",
            "unit_price": "5.00",
        },
    )

    # 1. Successful mocked Ollama /chat response
    app.dependency_overrides[get_settings] = lambda: _make_settings()
    active_handler = {
        "fn": lambda req: httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Downtown branch made USD 10.0000."}}]},
        )
    }
    _mock_httpx(monkeypatch, lambda req: active_handler["fn"](req))
    ok_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/chat",
        headers=headers,
        json={
            "question": "Sales today?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch_id,
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["answer"] == "Downtown branch made USD 10.0000."
    assert ok_resp.json()["source"]["branch_id"] == branch_id

    # 2. Ollama unavailable (ConnectError / Timeout / 500) returns safe 502 without stack trace
    def _raise_connect(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=req)

    def _raise_timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timeout", request=req)

    for error_handler in (
        _raise_connect,
        _raise_timeout,
        lambda req: httpx.Response(500, text="Traceback: internal ollama failure"),
    ):
        active_handler["fn"] = error_handler
        fail_resp = client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/chat",
            headers=headers,
            json={"question": "Sales today?", "start_date": today, "end_date": today},
        )
        assert fail_resp.status_code == 502
        assert fail_resp.json() == {
            "detail": "The copilot could not reach its configured LLM provider."
        }

    # 3. Deterministic /insights fallback succeeds even when Ollama is unavailable
    insights_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/insights",
        headers=headers,
        json={
            "question": "Sales today?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch_id,
        },
    )
    assert insights_resp.status_code == 200
    assert "USD 10.0000" in insights_resp.json()["answer"]

    # 4. Tenant and branch isolation
    other_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "diag-other@example.com", "password": "a-secure-test-password"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other_reg['access_token']}"}
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/chat",
            headers=other_headers,
            json={"question": "Sales?", "start_date": today, "end_date": today},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/insights",
            headers=other_headers,
            json={"question": "Sales?", "start_date": today, "end_date": today},
        ).status_code
        == 404
    )

    _assert_no_secrets_in_logs(
        caplog,
        "sk-super-secret-llm-api-key-987654",
        "url-secret",
        "qs-secret",
        token,
        "a-secure-test-password",
    )
