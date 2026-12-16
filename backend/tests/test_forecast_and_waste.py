from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient


def create_restaurant(client: TestClient) -> tuple[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": "forecast-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = registration["access_token"]
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Forecast Restaurant", "timezone": "UTC", "currency": "USD"},
    )
    assert response.status_code == 201
    return token, response.json()["id"]


def test_demand_forecast_withholds_results_when_history_is_sparse(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers={"Authorization": f"Bearer {token}"},
        json={"horizon_days": 3},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_data"
    assert response.json()["points"] == []
    assert response.json()["coverage_days"] == 0


def test_demand_forecast_uses_only_recorded_sales(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    for offset in range(24):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": (date.today() - timedelta(days=offset)).isoformat(),
                "item_name": "Soup",
                "quantity": "2",
                "unit_price": "5.00",
            },
        )
        assert response.status_code == 201

    forecast = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers=headers,
        json={"horizon_days": 2},
    )

    assert forecast.status_code == 200
    payload = forecast.json()
    assert payload["status"] == "ready"
    assert payload["coverage_days"] == 24
    assert payload["model_version"] == "daily-average-baseline-v1"
    assert len(payload["points"]) == 2
    assert Decimal(payload["points"][0]["expected_quantity"]) == Decimal("1.7143")
    assert "not confidence intervals" in payload["explanation"]


def test_waste_summary_aggregates_only_the_selected_restaurant(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    business_date = date.today().isoformat()
    record = client.post(
        f"/api/v1/restaurants/{restaurant_id}/waste",
        headers=headers,
        json={
            "business_date": business_date,
            "item_name": "Tomato",
            "quantity": "1.25",
            "unit": "kg",
            "reason": "spoilage",
        },
    )
    assert record.status_code == 201

    response = client.get(
        f"/api/v1/restaurants/{restaurant_id}/waste/summary",
        headers=headers,
        params={"start_date": business_date, "end_date": business_date},
    )
    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "item_name": "Tomato",
            "unit": "kg",
            "wasted_quantity": "1.2500",
            "record_count": 1,
        }
    ]


def test_branch_scoped_day_of_week_forecast_accuracy_latest_and_ingredient_plan(
    client: TestClient,
) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}

    branch_main = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()
    branch_patio = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Patio", "timezone": "UTC"},
    ).json()
    flour = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={"name": "Flour", "unit": "kg", "unit_cost": "2.00", "current_stock": "0"},
    ).json()
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Bread",
            "selling_price": "6.00",
            "recipe": [{"ingredient_id": flour["id"], "quantity": "0.5"}],
        },
    )
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/inventory/adjustments",
        headers=headers,
        json={
            "branch_id": branch_main["id"],
            "ingredient_id": flour["id"],
            "quantity_delta": "5",
        },
    )

    # Seed 28 days of Bread sales in Main (varying by weekday) and 1 day in Patio
    for offset in range(28):
        b_date = date.today() - timedelta(days=offset)
        qty = "4" if b_date.weekday() in (4, 5) else "2"
        assert (
            client.post(
                f"/api/v1/restaurants/{restaurant_id}/sales",
                headers=headers,
                json={
                    "branch_id": branch_main["id"],
                    "business_date": b_date.isoformat(),
                    "item_name": "Bread",
                    "quantity": qty,
                    "unit_price": "6.00",
                },
            ).status_code
            == 201
        )
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_patio["id"],
            "business_date": date.today().isoformat(),
            "item_name": "Bread",
            "quantity": "1",
            "unit_price": "6.00",
        },
    )

    # Run branch-scoped day-of-week forecast for Main
    main_fc = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers=headers,
        json={"horizon_days": 7, "branch_id": branch_main["id"], "method": "day_of_week"},
    )
    assert main_fc.status_code == 200
    body = main_fc.json()
    assert body["status"] == "ready"
    assert body["branch_id"] == branch_main["id"]
    assert body["model_version"] == "day-of-week-baseline-v1"
    assert body["mae"] is not None
    assert body["rmse"] is not None
    assert len(body["points"]) == 7

    # GET /forecast/latest returns the saved branch forecast
    latest = client.get(
        f"/api/v1/restaurants/{restaurant_id}/forecast/latest",
        headers=headers,
        params={"branch_id": branch_main["id"]},
    )
    assert latest.status_code == 200
    assert latest.json()["run_id"] == body["run_id"]

    # Patio has only 1 day -> insufficient_data
    patio_fc = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers=headers,
        json={"horizon_days": 7, "branch_id": branch_patio["id"]},
    )
    assert patio_fc.status_code == 200
    assert patio_fc.json()["status"] == "insufficient_data"

    # Branch-scoped ingredient plan uses Main's BranchIngredientStock (5.0000 kg)
    plan = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ingredient-plan",
        headers=headers,
        params={"branch_id": branch_main["id"]},
    )
    assert plan.status_code == 200
    assert len(plan.json()["items"]) == 1
    assert Decimal(plan.json()["items"][0]["current_stock"]) == Decimal("5.0000")

    # Cross-restaurant branch_id returns 404
    outsider = client.post(
        "/api/v1/auth/register",
        json={"email": "fc-outsider@example.com", "password": "a-secure-test-password"},
    ).json()
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}
    other_rest = client.post(
        "/api/v1/restaurants",
        headers=outsider_headers,
        json={"name": "Other Forecast", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    assert (
        client.post(
            f"/api/v1/restaurants/{other_rest}/forecast/demand",
            headers=outsider_headers,
            json={"horizon_days": 7, "branch_id": branch_main["id"]},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{other_rest}/forecast/latest",
            headers=outsider_headers,
            params={"branch_id": branch_main["id"]},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{other_rest}/ingredient-plan",
            headers=outsider_headers,
            params={"branch_id": branch_main["id"]},
        ).status_code
        == 404
    )
