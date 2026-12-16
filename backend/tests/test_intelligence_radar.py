from datetime import date

from fastapi.testclient import TestClient


def test_intelligence_radar_and_recommendations_synthesize_operational_signals(
    client: TestClient,
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "radar-owner@example.com", "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Radar Cafe", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()
    tomato = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=headers,
        json={"name": "Tomato", "unit": "kg", "unit_cost": "4.00", "current_stock": "0"},
    ).json()
    client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Soup", "selling_price": "8.00"},
    )

    today = date.today().isoformat()
    # Seed 5 kg, threshold 6 kg, waste 2 kg ($8), sale $50, expense $100 -> negative net
    client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
        headers=headers,
        json={"branch_id": branch["id"], "ingredient_id": tomato["id"], "quantity_delta": "5"},
    )
    client.patch(
        f"/api/v1/restaurants/{rest_id}/inventory/branches/{branch['id']}/ingredients/{tomato['id']}/thresholds",
        headers=headers,
        json={"low_stock_threshold": "6"},
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/waste",
        headers=headers,
        json={
            "business_date": today,
            "branch_id": branch["id"],
            "ingredient_id": tomato["id"],
            "item_name": "Tomato",
            "quantity": "2",
            "unit": "kg",
            "reason": "spoilage",
        },
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch["id"],
            "business_date": today,
            "item_name": "Soup",
            "quantity": "5",
            "unit_price": "10.00",
        },
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/expenses",
        headers=headers,
        json={
            "branch_id": branch["id"],
            "category": "Rent",
            "amount": "100.00",
            "expense_date": today,
        },
    )

    radar = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/radar",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch["id"]},
    )
    assert radar.status_code == 200
    body = radar.json()
    signal_ids = {s["id"] for s in body["signals"]}
    assert "inventory-low-stock" in signal_ids
    assert "finance-negative-net" in signal_ids
    assert "waste-cost" in signal_ids
    assert "menu-uncosted" in signal_ids
    assert "forecast-unready" in signal_ids
    assert body["critical_count"] == 2

    recs = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/recommendations",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch["id"]},
    )
    assert recs.status_code == 200
    rec_ids = {r["id"] for r in recs.json()["recommendations"]}
    assert {
        "rec-reorder-stock",
        "rec-review-expenses",
        "rec-reduce-waste",
        "rec-complete-recipes",
        "rec-import-history",
    }.issubset(rec_ids)

    # Cross-restaurant isolation returns 404
    outsider = client.post(
        "/api/v1/auth/register",
        json={"email": "radar-outsider@example.com", "password": "a-secure-test-password"},
    ).json()
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/intelligence/radar",
            headers=outsider_headers,
            params={"start_date": today, "end_date": today},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/intelligence/recommendations",
            headers=outsider_headers,
            params={"start_date": today, "end_date": today},
        ).status_code
        == 404
    )



def test_intelligence_radar_branch_scoped_forecast_overdue_pos_and_isolation(
    client: TestClient,
) -> None:
    from datetime import UTC, datetime, timedelta

    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "radar-branch@example.com", "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    other = client.post(
        "/api/v1/auth/register",
        json={"email": "radar-other@example.com", "password": "a-secure-test-password"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Branch Radar Bistro", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_a = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "North", "timezone": "UTC"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "South", "timezone": "UTC"},
    ).json()
    flour = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=headers,
        json={"name": "Flour", "unit": "kg", "unit_cost": "2.00", "current_stock": "0"},
    ).json()
    supplier = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers",
        headers=headers,
        json={"name": "Mill Co"},
    ).json()

    # Seed 25 days of sales for Branch A only and run Branch A forecast -> ready
    today_date = date.today()
    for i in range(1, 26):
        d = (today_date - timedelta(days=i)).isoformat()
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales",
            headers=headers,
            json={
                "branch_id": branch_a["id"],
                "business_date": d,
                "item_name": "Bread",
                "quantity": "4",
                "unit_price": "5.00",
            },
        )
    fc = client.post(
        f"/api/v1/restaurants/{rest_id}/forecast/demand",
        headers=headers,
        json={"branch_id": branch_a["id"], "horizon_days": 7, "method": "daily_average"},
    )
    assert fc.status_code == 200
    assert fc.json()["status"] == "ready"

    # Create and submit an overdue PO for Branch A only
    yesterday_iso = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    po = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "supplier_id": supplier["id"],
            "expected_at": yesterday_iso,
            "items": [
                {"ingredient_id": flour["id"], "quantity_ordered": "10", "unit_cost": "2.00"}
            ],
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po['id']}/submit",
            headers=headers,
        ).status_code
        == 200
    )

    today_str = today_date.isoformat()
    radar_a = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/radar",
        headers=headers,
        params={"start_date": today_str, "end_date": today_str, "branch_id": branch_a["id"]},
    )
    assert radar_a.status_code == 200
    ids_a = [s["id"] for s in radar_a.json()["signals"]]
    assert len(ids_a) == len(set(ids_a))
    assert "forecast-unready" not in ids_a
    assert "procurement-overdue-pos" in ids_a

    # Branch B should still report forecast-unready and NOT report Branch A's overdue PO
    radar_b = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/radar",
        headers=headers,
        params={"start_date": today_str, "end_date": today_str, "branch_id": branch_b["id"]},
    )
    assert radar_b.status_code == 200
    ids_b = {s["id"] for s in radar_b.json()["signals"]}
    assert "forecast-unready" in ids_b
    assert "procurement-overdue-pos" not in ids_b

    recs_a = client.get(
        f"/api/v1/restaurants/{rest_id}/intelligence/recommendations",
        headers=headers,
        params={"start_date": today_str, "end_date": today_str, "branch_id": branch_a["id"]},
    )
    assert recs_a.status_code == 200
    assert any(r["id"] == "rec-follow-up-overdue-pos" for r in recs_a.json()["recommendations"])

    # Cross-tenant access rejected
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/intelligence/radar",
            headers=other_headers,
            params={"start_date": today_str, "end_date": today_str},
        ).status_code
        == 404
    )
