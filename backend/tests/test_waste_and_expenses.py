from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient


def _setup_context(client: TestClient, email: str = "we-owner@example.com"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Waste & Finance Bistro", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_main = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()
    branch_patio = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Patio", "timezone": "UTC"},
    ).json()
    tomato = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=headers,
        json={"name": "Tomato", "unit": "kg", "unit_cost": "2.00", "current_stock": "0"},
    ).json()
    return headers, rest_id, branch_main, branch_patio, tomato


def test_branch_aware_waste_inventory_deduction_and_cost_valuation(
    client: TestClient,
) -> None:
    headers, rest_id, branch_main, branch_patio, tomato = _setup_context(client)
    today = date.today().isoformat()

    # Seed 10 kg Tomato in Main
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
            headers=headers,
            json={
                "branch_id": branch_main["id"],
                "ingredient_id": tomato["id"],
                "quantity_delta": "10",
                "note": "Opening stock",
            },
        ).status_code
        == 201
    )

    # Unit mismatch rejected (422)
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/waste",
            headers=headers,
            json={
                "business_date": today,
                "branch_id": branch_main["id"],
                "ingredient_id": tomato["id"],
                "item_name": "Tomato",
                "quantity": "1",
                "unit": "g",
                "reason": "spoilage",
            },
        ).status_code
        == 422
    )

    # Over-deduction (> 10 kg) rejected (422) without creating waste record
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/waste",
            headers=headers,
            json={
                "business_date": today,
                "branch_id": branch_main["id"],
                "ingredient_id": tomato["id"],
                "item_name": "Tomato",
                "quantity": "15",
                "unit": "kg",
                "reason": "spoilage",
            },
        ).status_code
        == 422
    )

    # Record valid branch + ingredient waste (2.5 kg @ $2.00 = $5.00)
    waste_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/waste",
        headers=headers,
        json={
            "business_date": today,
            "branch_id": branch_main["id"],
            "ingredient_id": tomato["id"],
            "item_name": "Tomato",
            "quantity": "2.5",
            "unit": "kg",
            "reason": "spoilage",
        },
    )
    assert waste_resp.status_code == 201
    body = waste_resp.json()
    assert body["branch_name"] == "Main"
    assert body["ingredient_name"] == "Tomato"
    assert Decimal(body["estimated_cost"]) == Decimal("5.0000")

    # Main branch stock reduced from 10 to 7.5 kg & waste InventoryTransaction created
    main_inv = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch_main["id"]},
    ).json()
    assert Decimal(main_inv["items"][0]["current_stock"]) == Decimal("7.5000")

    waste_txs = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory/transactions",
        headers=headers,
        params={"branch_id": branch_main["id"], "movement_type": "waste"},
    ).json()["items"]
    assert len(waste_txs) == 1
    assert Decimal(waste_txs[0]["quantity_delta"]) == Decimal("-2.5000")
    assert waste_txs[0]["waste_record_id"] == body["id"]

    # Branch-filtered waste summary & history
    main_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/waste/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_main["id"]},
    ).json()
    assert Decimal(main_summary["total_waste_cost"]) == Decimal("5.0000")
    patio_records = client.get(
        f"/api/v1/restaurants/{rest_id}/waste",
        headers=headers,
        params={"branch_id": branch_patio["id"]},
    ).json()["items"]
    assert patio_records == []


def test_expenses_crud_voiding_summaries_and_financial_reconciliation(
    client: TestClient,
) -> None:
    headers, rest_id, branch_main, _, tomato = _setup_context(client, "exp-owner@example.com")
    exp_date = date(2026, 12, 10).isoformat()

    # Seed 10 kg Tomato and record 5 kg waste ($10.00) on Main
    client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
        headers=headers,
        json={
            "branch_id": branch_main["id"],
            "ingredient_id": tomato["id"],
            "quantity_delta": "10",
        },
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/waste",
        headers=headers,
        json={
            "business_date": exp_date,
            "branch_id": branch_main["id"],
            "ingredient_id": tomato["id"],
            "item_name": "Tomato",
            "quantity": "5",
            "unit": "kg",
            "reason": "spoilage",
        },
    )

    # Record $1000 sale on Main
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_main["id"],
            "business_date": exp_date,
            "item_name": "Pasta",
            "quantity": "50",
            "unit_price": "20.00",
        },
    )

    # Create branch expense ($120), restaurant-wide expense ($500), and voided expense ($50)
    exp_util = client.post(
        f"/api/v1/restaurants/{rest_id}/expenses",
        headers=headers,
        json={
            "branch_id": branch_main["id"],
            "category": "Utilities",
            "amount": "120.00",
            "expense_date": exp_date,
            "description": "Power",
        },
    )
    assert exp_util.status_code == 201
    assert exp_util.json()["branch_name"] == "Main"

    exp_rent = client.post(
        f"/api/v1/restaurants/{rest_id}/expenses",
        headers=headers,
        json={
            "category": "Rent",
            "amount": "500.00",
            "expense_date": exp_date,
        },
    )
    assert exp_rent.status_code == 201
    assert exp_rent.json()["branch_id"] is None

    exp_void = client.post(
        f"/api/v1/restaurants/{rest_id}/expenses",
        headers=headers,
        json={
            "branch_id": branch_main["id"],
            "category": "Supplies",
            "amount": "50.00",
            "expense_date": exp_date,
        },
    ).json()

    # Edit Utilities description
    updated = client.patch(
        f"/api/v1/restaurants/{rest_id}/expenses/{exp_util.json()['id']}",
        headers=headers,
        json={"description": "Power & Water", "receipt_reference": "INV-100"},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Power & Water"

    # Void Supplies expense; re-voiding or editing voided returns 409
    voided = client.post(
        f"/api/v1/restaurants/{rest_id}/expenses/{exp_void['id']}/void",
        headers=headers,
    )
    assert voided.status_code == 200
    assert voided.json()["voided_at"] is not None
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/expenses/{exp_void['id']}/void",
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/expenses/{exp_void['id']}",
            headers=headers,
            json={"description": "Blocked"},
        ).status_code
        == 409
    )

    # Restaurant-wide summary: $620 expenses, $1000 sales, $10 waste -> $370 net operating result
    summary = client.get(
        f"/api/v1/restaurants/{rest_id}/expenses/summary",
        headers=headers,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    ).json()
    assert Decimal(summary["total_expenses"]) == Decimal("620.0000")
    assert summary["expense_count"] == 2
    assert summary["voided_count"] == 1
    assert Decimal(summary["sales_revenue"]) == Decimal("1000.0000")
    assert Decimal(summary["waste_cost"]) == Decimal("10.0000")
    assert Decimal(summary["net_operating_result"]) == Decimal("370.0000")
    assert [c["category"] for c in summary["by_category"]] == ["Rent", "Utilities"]
    assert [b["branch_name"] for b in summary["by_branch"]] == [
        "Restaurant-wide / Unassigned",
        "Main",
    ]
    assert summary["by_month"] == [
        {"month": "2026-12", "total_amount": "620.0000", "record_count": 2}
    ]

    # Branch-filtered summary (Main only): $120 expenses, $1000 sales, $10 waste -> $870 net
    main_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/expenses/summary",
        headers=headers,
        params={
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
            "branch_id": branch_main["id"],
        },
    ).json()
    assert Decimal(main_summary["total_expenses"]) == Decimal("120.0000")
    assert Decimal(main_summary["net_operating_result"]) == Decimal("870.0000")


def test_waste_and_expenses_security_roles_and_cross_tenant_isolation(
    client: TestClient,
) -> None:
    headers_a, rest_a, branch_a, _, _ = _setup_context(client, "we-sec-a@example.com")
    headers_b, _, _, _, _ = _setup_context(client, "we-sec-b@example.com")
    today = date.today().isoformat()

    exp_a = client.post(
        f"/api/v1/restaurants/{rest_a}/expenses",
        headers=headers_a,
        json={
            "branch_id": branch_a["id"],
            "category": "Rent",
            "amount": "100.00",
            "expense_date": today,
        },
    ).json()

    for method, url, payload in (
        ("GET", f"/api/v1/restaurants/{rest_a}/waste", None),
        (
            "POST",
            f"/api/v1/restaurants/{rest_a}/waste",
            {
                "business_date": today,
                "item_name": "X",
                "quantity": "1",
                "unit": "kg",
                "reason": "spoilage",
            },
        ),
        ("GET", f"/api/v1/restaurants/{rest_a}/expenses", None),
        (
            "POST",
            f"/api/v1/restaurants/{rest_a}/expenses",
            {"category": "Rent", "amount": "10", "expense_date": today},
        ),
        ("PATCH", f"/api/v1/restaurants/{rest_a}/expenses/{exp_a['id']}", {"description": "X"}),
        ("POST", f"/api/v1/restaurants/{rest_a}/expenses/{exp_a['id']}/void", None),
    ):
        resp = client.request(method, url, headers=headers_b, json=payload)
        assert resp.status_code == 404, f"{method} {url} returned {resp.status_code}"

    # Analyst read-only enforcement
    from app.db.models import RestaurantMembership
    from app.db.session import get_db
    from app.main import app

    analyst = client.post(
        "/api/v1/auth/register",
        json={"email": "we-analyst@example.com", "password": "a-secure-test-password"},
    ).json()
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        session.add(
            RestaurantMembership(
                user_id=UUID(analyst["user"]["id"]),
                restaurant_id=UUID(rest_a),
                role="analyst",
            )
        )
        session.commit()
    finally:
        session_gen.close()
    analyst_headers = {"Authorization": f"Bearer {analyst['access_token']}"}

    assert (
        client.get(f"/api/v1/restaurants/{rest_a}/expenses", headers=analyst_headers).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/restaurants/{rest_a}/waste", headers=analyst_headers).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/expenses",
            headers=analyst_headers,
            json={"category": "Rent", "amount": "10", "expense_date": today},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/expenses/{exp_a['id']}/void",
            headers=analyst_headers,
        ).status_code
        == 403
    )
