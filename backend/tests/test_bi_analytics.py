from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.db.models import BusinessAnomaly, Expense, Ingredient, SaleLine, WasteRecord
from app.main import app


def _register_and_create_restaurant(
    client: TestClient, email: str, name: str
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    rest = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return token, rest.json()["id"]


def test_bi_dashboard_empty_and_populated_filters_and_isolation(client: TestClient) -> None:
    token_a, rest_a = _register_and_create_restaurant(client, "bi-a@example.com", "BI Bistro")
    token_b, _ = _register_and_create_restaurant(client, "bi-b@example.com", "BI Other")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Empty state returns zeroes/nulls, never fabricated numbers
    empty_resp = client.get(
        f"/api/v1/restaurants/{rest_a}/analytics/bi-dashboard",
        headers=headers_a,
        params={"start_date": "2026-12-01", "end_date": "2026-12-10"},
    )
    assert empty_resp.status_code == 200
    assert Decimal(empty_resp.json()["kpis"]["total_revenue"]) == Decimal("0")
    assert empty_resp.json()["kpis"]["gross_profit"] is None
    assert empty_resp.json()["payment_distribution"] == []

    # Cross-tenant isolation
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/analytics/bi-dashboard",
            headers=headers_b,
            params={"start_date": "2026-12-01", "end_date": "2026-12-10"},
        ).status_code
        == 404
    )

    # Create branch & seed real data
    branch_resp = client.post(
        f"/api/v1/restaurants/{rest_a}/branches",
        headers=headers_a,
        json={"name": "Downtown"},
    )
    assert branch_resp.status_code == 201
    branch_id = UUID(branch_resp.json()["id"])

    me = client.get("/api/v1/auth/me", headers=headers_a)
    user_id = UUID(me.json()["id"])

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    session.add(
        SaleLine(
            restaurant_id=UUID(rest_a),
            branch_id=branch_id,
            business_date=date(2026, 12, 5),
            item_name="Truffle Burger",
            quantity=Decimal("4"),
            unit_price=Decimal("15.00"),
            total_amount=Decimal("60.00"),
            source="manual",
        )
    )
    session.add(
        Expense(
            restaurant_id=UUID(rest_a),
            branch_id=branch_id,
            expense_date=date(2026, 12, 5),
            category="Utilities",
            amount=Decimal("20.00"),
            currency="USD",
            created_by_id=user_id,
        )
    )
    ing = Ingredient(
        restaurant_id=UUID(rest_a),
        name="Beef Patty",
        unit="portion",
        unit_cost=Decimal("6.00"),
        current_stock=Decimal("10"),
    )
    session.add(ing)
    session.flush()
    session.add(
        WasteRecord(
            restaurant_id=UUID(rest_a),
            branch_id=branch_id,
            ingredient_id=ing.id,
            created_by=user_id,
            business_date=date(2026, 12, 5),
            item_name="Truffle Burger",
            quantity=Decimal("1"),
            unit="portion",
            reason="overprep",
        )
    )
    session.add(
        BusinessAnomaly(
            restaurant_id=UUID(rest_a),
            branch_id=branch_id,
            anomaly_type="revenue_anomaly",
            metric_name="daily_net_revenue",
            observed_value=Decimal("60.00"),
            expected_value=Decimal("120.00"),
            anomaly_score=Decimal("0.75"),
            severity="medium",
            explanation="Drop detected on 2026-12-05.",
        )
    )
    session.commit()
    session_gen.close()

    pop_resp = client.get(
        f"/api/v1/restaurants/{rest_a}/analytics/bi-dashboard",
        headers=headers_a,
        params={
            "start_date": "2026-12-01",
            "end_date": "2026-12-10",
            "branch_id": str(branch_id),
            "granularity": "weekly",
        },
    )
    assert pop_resp.status_code == 200
    body = pop_resp.json()
    assert Decimal(body["kpis"]["total_revenue"]) == Decimal("60.00")
    assert Decimal(body["kpis"]["waste_percentage"]) == Decimal("10.00")
    assert len(body["revenue_trend"]) == 1
    assert len(body["expense_categories"]) == 1
    assert len(body["anomalies"]) == 1
