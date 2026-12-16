from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient


def create_restaurant(client: TestClient) -> tuple[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": "waste-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = registration["access_token"]
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Waste Restaurant", "timezone": "UTC", "currency": "USD"},
    )
    assert response.status_code == 201
    return token, response.json()["id"]


def add_sales_history(client: TestClient, token: str, restaurant_id: str) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    for offset in range(24):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": (date.today() - timedelta(days=offset)).isoformat(),
                "item_name": "Soup",
                "quantity": "2",
                "unit_price": "5",
            },
        )
        assert response.status_code == 201
    forecast = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers=headers,
        json={"horizon_days": 1},
    )
    assert forecast.status_code == 200
    assert forecast.json()["status"] == "ready"


def test_preparation_prediction_requires_daily_observations(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    add_sales_history(client, token, restaurant_id)

    for offset in range(14):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/waste/observations",
            headers=headers,
            json={
                "business_date": (date.today() - timedelta(days=offset)).isoformat(),
                "item_name": "Soup",
                "prepared_quantity": "3",
                "discarded_quantity": "1",
            },
        )
        assert response.status_code == 201

    prediction = client.post(
        f"/api/v1/restaurants/{restaurant_id}/waste/predictions",
        headers=headers,
    )
    assert prediction.status_code == 200
    suggestion = prediction.json()["suggestions"][0]
    assert suggestion["status"] == "ready"
    assert suggestion["observation_days"] == 14
    assert Decimal(suggestion["historical_waste_rate"]) == Decimal("0.3333")
    assert Decimal(suggestion["expected_demand"]) == Decimal("1.7143")
    assert Decimal(suggestion["suggested_preparation_quantity"]) == Decimal("2.5713")


def test_waste_observation_rejects_discarded_quantity_over_prepared(
    client: TestClient,
) -> None:
    token, restaurant_id = create_restaurant(client)
    response = client.post(
        f"/api/v1/restaurants/{restaurant_id}/waste/observations",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "business_date": date.today().isoformat(),
            "item_name": "Soup",
            "prepared_quantity": "1",
            "discarded_quantity": "2",
        },
    )

    assert response.status_code == 422
