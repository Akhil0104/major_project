from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.db.models import (
    Branch,
    PaymentTransaction,
    Restaurant,
    RestaurantMembership,
    Role,
)
from app.main import app
from scripts.seed_indian_business import seed_sr_restaurant


def _create_user_and_sr_restaurant(client: TestClient) -> tuple[str, str, UUID, UUID]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "srijareddy2504@gmail.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    user_id = UUID(reg.json()["user"]["id"])

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    if session.get(Role, "owner") is None:
        session.add(Role(key="owner", name="Owner", description="Owner", permissions=["*"]))
        session.flush()
    rest = Restaurant(name="SR Restaurant", timezone="Asia/Kolkata", currency="INR")
    session.add(rest)
    session.flush()
    session.add(
        RestaurantMembership(user_id=user_id, restaurant_id=rest.id, role="owner")
    )
    b1 = Branch(restaurant_id=rest.id, name="Karimnagar SR branch", timezone="Asia/Kolkata")
    b2 = Branch(restaurant_id=rest.id, name="SR Branch Hanamkonda", timezone="Asia/Kolkata")
    session.add_all([b1, b2])
    session.commit()
    rest_id = str(rest.id)
    b1_id = b1.id
    session_gen.close()
    return token, rest_id, b1_id, user_id


def test_seeder_idempotency_bi_rca_agents_and_copilot_questions(client: TestClient) -> None:
    token, rest_id, b1_id, _ = _create_user_and_sr_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today()

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    first_counts = seed_sr_restaurant(session, today=today)
    second_counts = seed_sr_restaurant(session, today=today)
    session_gen.close()

    assert first_counts["orders"] > 0
    assert first_counts["customers"] >= 10
    assert first_counts["payments"] > 0
    assert first_counts["campaigns"] >= 3
    assert all(v == 0 for v in second_counts.values())

    start = (today - timedelta(days=29)).isoformat()
    end = today.isoformat()

    # 1. BI Dashboard with yearly/monthly granularity, P&L, Customer Growth & Payments
    bi_resp = client.get(
        f"/api/v1/restaurants/{rest_id}/analytics/bi-dashboard",
        headers=headers,
        params={"start_date": start, "end_date": end, "granularity": "monthly"},
    )
    assert bi_resp.status_code == 200
    bi_data = bi_resp.json()
    assert Decimal(bi_data["kpis"]["total_revenue"]) > 0
    assert bi_data["kpis"]["total_orders"] > 0
    assert bi_data["kpis"]["total_customers"] >= 15
    assert bi_data["kpis"]["total_products"] >= 11
    assert Decimal(bi_data["kpis"]["total_expenses"]) > 0
    assert bi_data["kpis"]["profit_margin"] is not None
    assert len(bi_data["payment_distribution"]) > 0
    assert len(bi_data["payment_status_distribution"]) > 0
    assert len(bi_data["profit_and_loss"]) > 0
    assert len(bi_data["customer_growth"]) > 0

    bi_yearly = client.get(
        f"/api/v1/restaurants/{rest_id}/analytics/bi-dashboard",
        headers=headers,
        params={
            "start_date": start,
            "end_date": end,
            "granularity": "yearly",
            "branch_id": str(b1_id),
        },
    )
    assert bi_yearly.status_code == 200
    assert bi_yearly.json()["granularity"] == "yearly"

    # 2. Root Cause Analysis & Multi-Agent Findings endpoint
    rca_resp = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/root-cause",
        headers=headers,
        params={"start_date": start, "end_date": end},
    )
    assert rca_resp.status_code == 200
    rca_data = rca_resp.json()
    agent_names = {a["agent"] for a in rca_data["agents"]}
    assert {
        "Sales Agent",
        "Customer Agent",
        "Inventory Agent",
        "Finance Agent",
        "Marketing Agent",
        "Root Cause Analysis Agent",
        "Recommendation Agent",
    }.issubset(agent_names)
    problem_ids = {f["id"] for f in rca_data["findings"]}
    assert "rca-inventory-shortage" in problem_ids
    assert "rca-payment-failures" in problem_ids
    assert "rca-revenue-drop" in problem_ids

    # 3. Convenience /api/v1/copilot/insights & all 10 business questions
    questions = [
        "What are my total sales?",
        "What is my total revenue this month?",
        "Which product generates the highest revenue?",
        "Which products have low stock?",
        "Why did my sales decrease?",
        "Which month had the highest profit?",
        "Which customers purchase the most?",
        "What are my total expenses?",
        "What is my profit margin?",
        "Which business area needs attention?",
    ]
    for q in questions:
        resp = client.post(
            "/api/v1/copilot/insights",
            headers=headers,
            json={
                "restaurant_id": rest_id,
                "question": q,
                "start_date": start,
                "end_date": end,
                "history": [],
            },
        )
        assert resp.status_code == 200, q
        body = resp.json()
        assert "INR" in body["answer"]
        assert body["restaurant_id"] == rest_id

    # Check global POST /api/v1/copilot/chat returns 503 when unconfigured (no fake LLM answer)
    chat_resp = client.post(
        "/api/v1/copilot/chat",
        headers=headers,
        json={
            "question": "What are my total sales?",
            "start_date": start,
            "end_date": end,
            "history": [],
        },
    )
    assert chat_resp.status_code in {502, 503}


def test_cross_tenant_rca_blocked(client: TestClient) -> None:
    _, rest_id, _, _ = _create_user_and_sr_restaurant(client)
    other = client.post(
        "/api/v1/auth/register",
        json={"email": "outsider-rca@example.com", "password": "StrongPassword123!"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    resp = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/root-cause",
        headers=other_headers,
        params={"start_date": "2026-12-01", "end_date": "2026-12-10"},
    )
    assert resp.status_code == 404
    _ = PaymentTransaction, UTC, datetime
