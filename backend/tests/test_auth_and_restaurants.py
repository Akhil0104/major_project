from uuid import UUID

from fastapi.testclient import TestClient

from app.db.models import Branch, MenuCategory, MenuItem, Restaurant, RestaurantMembership, Supplier
from app.db.session import get_db
from app.main import app


def register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert response.status_code == 201
    return response.json()


def add_membership(user_id: str, restaurant_id: str, role: str) -> None:
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        session.add(
            RestaurantMembership(
                user_id=UUID(user_id),
                restaurant_id=UUID(restaurant_id),
                role=role,
            )
        )
        session.commit()
    finally:
        session_gen.close()


def test_registration_login_and_restaurant_isolation(client: TestClient) -> None:
    owner = register(client, "Owner@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}

    created = client.post(
        "/api/v1/restaurants",
        headers=owner_headers,
        json={"name": "North Cafe", "timezone": "America/New_York", "currency": "USD"},
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["role"] == "owner"
    assert created_body["name"] == "North Cafe"
    assert created_body["created_at"] is not None

    detail = client.get(
        f"/api/v1/restaurants/{created_body['id']}",
        headers=owner_headers,
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == created_body["id"]
    assert detail.json()["timezone"] == "America/New_York"

    second_user = register(client, "other@example.com")
    second_headers = {"Authorization": f"Bearer {second_user['access_token']}"}
    restaurants = client.get("/api/v1/restaurants", headers=second_headers)
    assert restaurants.status_code == 200
    assert restaurants.json() == []

    forbidden_detail = client.get(
        f"/api/v1/restaurants/{created_body['id']}",
        headers=second_headers,
    )
    assert forbidden_detail.status_code == 404

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "a-secure-test-password"},
    )
    assert login.status_code == 200


def test_restaurants_require_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/restaurants").status_code == 401
    assert client.post(
        "/api/v1/restaurants",
        json={"name": "Cafe", "timezone": "UTC", "currency": "USD"},
    ).status_code == 401
    assert client.get("/api/v1/restaurants/00000000-0000-0000-0000-000000000001").status_code == 401
    assert (
        client.patch(
            "/api/v1/restaurants/00000000-0000-0000-0000-000000000001",
            json={"name": "New Name"},
        ).status_code
        == 401
    )


def test_restaurant_update_authorization_and_validation(client: TestClient) -> None:
    owner = register(client, "owner2@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    created = client.post(
        "/api/v1/restaurants",
        headers=owner_headers,
        json={"name": "Harbor Bistro", "timezone": "UTC", "currency": "USD"},
    )
    assert created.status_code == 201
    restaurant_id = created.json()["id"]

    manager = register(client, "manager@example.com")
    analyst = register(client, "analyst@example.com")
    outsider = register(client, "outsider@example.com")
    add_membership(manager["user"]["id"], restaurant_id, "manager")
    add_membership(analyst["user"]["id"], restaurant_id, "analyst")

    # Manager and analyst can read detail, outsider gets 404
    for member in (manager, analyst):
        res = client.get(
            f"/api/v1/restaurants/{restaurant_id}",
            headers={"Authorization": f"Bearer {member['access_token']}"},
        )
        assert res.status_code == 200
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_id}",
            headers={"Authorization": f"Bearer {outsider['access_token']}"},
        ).status_code
        == 404
    )

    # Manager and analyst cannot update restaurant settings (403); outsider gets 404
    for member in (manager, analyst):
        res = client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers={"Authorization": f"Bearer {member['access_token']}"},
            json={"name": "Renamed"},
        )
        assert res.status_code == 403

    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers={"Authorization": f"Bearer {outsider['access_token']}"},
            json={"name": "Renamed"},
        ).status_code
        == 404
    )

    # Owner updates supported fields
    updated = client.patch(
        f"/api/v1/restaurants/{restaurant_id}",
        headers=owner_headers,
        json={"name": "Harbor Kitchen", "timezone": "Europe/London", "currency": "GBP"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "Harbor Kitchen"
    assert body["timezone"] == "Europe/London"
    assert body["currency"] == "GBP"
    assert body["role"] == "owner"
    assert body["updated_at"] is not None

    # Validation errors: empty update, null field, invalid timezone, invalid currency, extra field
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
            json={},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
            json={"name": None},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
            json={"timezone": "Invalid/Timezone"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
            json={"currency": "usd"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
            json={"name": "Valid", "role": "analyst"},
        ).status_code
        == 422
    )


def test_restaurant_delete_authorization_and_complete_cascade(client: TestClient) -> None:
    owner = register(client, "del-owner@example.com")
    manager = register(client, "del-manager@example.com")
    analyst = register(client, "del-analyst@example.com")
    outsider = register(client, "del-outsider@example.com")

    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    created = client.post(
        "/api/v1/restaurants",
        headers=owner_headers,
        json={"name": "Delete Me Bistro", "timezone": "Asia/Kolkata", "currency": "INR"},
    )
    assert created.status_code == 201
    restaurant_id = created.json()["id"]

    add_membership(manager["user"]["id"], restaurant_id, "manager")
    add_membership(analyst["user"]["id"], restaurant_id, "analyst")

    # Seed related records with RESTRICT FKs (branch, category, item, supplier)
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        rid = UUID(restaurant_id)
        session.add(Branch(restaurant_id=rid, name="Main Branch"))
        cat = MenuCategory(restaurant_id=rid, name="Mains")
        session.add(cat)
        session.flush()
        session.add(
            MenuItem(
                restaurant_id=rid,
                category_id=cat.id,
                name="Paneer Curry",
                selling_price="250.00",
            )
        )
        session.add(Supplier(restaurant_id=rid, name="Local Dairy"))
        session.commit()
    finally:
        session_gen.close()

    assert (
        client.delete(f"/api/v1/restaurants/{restaurant_id}").status_code == 401
    )
    for non_owner in (manager, analyst):
        assert (
            client.delete(
                f"/api/v1/restaurants/{restaurant_id}",
                headers={"Authorization": f"Bearer {non_owner['access_token']}"},
            ).status_code
            == 403
        )
    assert (
        client.delete(
            f"/api/v1/restaurants/{restaurant_id}",
            headers={"Authorization": f"Bearer {outsider['access_token']}"},
        ).status_code
        == 404
    )

    deleted = client.delete(
        f"/api/v1/restaurants/{restaurant_id}",
        headers=owner_headers,
    )
    assert deleted.status_code == 204

    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_id}",
            headers=owner_headers,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/restaurants", headers=owner_headers).json() == []
    assert (
        client.get(
            "/api/v1/restaurants",
            headers={"Authorization": f"Bearer {manager['access_token']}"},
        ).json()
        == []
    )

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        assert session.get(Restaurant, UUID(restaurant_id)) is None
    finally:
        session_gen.close()
