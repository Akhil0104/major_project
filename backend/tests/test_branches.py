from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.db.models import RestaurantMembership
from app.db.session import get_db
from app.main import app


def register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert response.status_code == 201
    return response.json()


def create_restaurant(client: TestClient, token: str, name: str = "Main Bistro") -> dict:
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "timezone": "America/New_York", "currency": "USD"},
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


def test_branches_require_authentication(client: TestClient) -> None:
    restaurant_id = str(uuid4())
    branch_id = str(uuid4())

    assert client.get(f"/api/v1/restaurants/{restaurant_id}/branches").status_code == 401
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/branches",
            json={"name": "Downtown"},
        ).status_code
        == 401
    )
    assert (
        client.get(f"/api/v1/restaurants/{restaurant_id}/branches/{branch_id}").status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/branches/{branch_id}",
            json={"name": "Uptown"},
        ).status_code
        == 401
    )


def test_branch_crud_filtering_and_activation_lifecycle(client: TestClient) -> None:
    owner = register(client, "branch-owner@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    restaurant = create_restaurant(client, owner["access_token"], "Harbor Cafe")
    restaurant_id = restaurant["id"]

    # Initially empty
    empty_list = client.get(f"/api/v1/restaurants/{restaurant_id}/branches", headers=headers)
    assert empty_list.status_code == 200
    assert empty_list.json() == {"items": []}

    # Create two branches
    first = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={
            "name": "Downtown",
            "timezone": "America/New_York",
            "address": "100 Main St",
            "phone": "+1-555-0100",
        },
    )
    assert first.status_code == 201
    first_body = first.json()
    assert first_body["restaurant_id"] == restaurant_id
    assert first_body["name"] == "Downtown"
    assert first_body["is_active"] is True

    second = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Airport Kiosk"},
    )
    assert second.status_code == 201
    second_body = second.json()
    assert second_body["timezone"] is None
    assert second_body["is_active"] is True

    # Retrieve branch detail
    detail = client.get(
        f"/api/v1/restaurants/{restaurant_id}/branches/{first_body['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["address"] == "100 Main St"

    # Update details and clear optional timezone
    updated = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/branches/{first_body['id']}",
        headers=headers,
        json={
            "name": "Downtown Flagship",
            "timezone": None,
            "address": "200 Market St",
            "phone": "+1-555-0199",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Downtown Flagship"
    assert updated.json()["timezone"] is None
    assert updated.json()["address"] == "200 Market St"
    assert updated.json()["updated_at"] is not None

    # Deactivate second branch and filter by status/search
    deactivated = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/branches/{second_body['id']}",
        headers=headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    active_only = client.get(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        params={"is_active": "true"},
    )
    assert active_only.status_code == 200
    assert [item["name"] for item in active_only.json()["items"]] == ["Downtown Flagship"]

    inactive_only = client.get(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        params={"is_active": "false"},
    )
    assert [item["name"] for item in inactive_only.json()["items"]] == ["Airport Kiosk"]

    searched = client.get(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        params={"search": "market"},
    )
    assert [item["name"] for item in searched.json()["items"]] == ["Downtown Flagship"]

    # Reactivate
    reactivated = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/branches/{second_body['id']}",
        headers=headers,
        json={"is_active": True},
    )
    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True


def test_branch_role_permissions_and_cross_restaurant_isolation(client: TestClient) -> None:
    owner_a = register(client, "owner-a@example.com")
    headers_a = {"Authorization": f"Bearer {owner_a['access_token']}"}
    restaurant_a = create_restaurant(client, owner_a["access_token"], "Restaurant A")

    owner_b = register(client, "owner-b@example.com")
    headers_b = {"Authorization": f"Bearer {owner_b['access_token']}"}
    restaurant_b = create_restaurant(client, owner_b["access_token"], "Restaurant B")

    branch_a = client.post(
        f"/api/v1/restaurants/{restaurant_a['id']}/branches",
        headers=headers_a,
        json={"name": "North"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{restaurant_b['id']}/branches",
        headers=headers_b,
        json={"name": "North"},
    ).json()

    manager = register(client, "branch-manager@example.com")
    analyst = register(client, "branch-analyst@example.com")
    add_membership(manager["user"]["id"], restaurant_a["id"], "manager")
    add_membership(analyst["user"]["id"], restaurant_a["id"], "analyst")

    manager_headers = {"Authorization": f"Bearer {manager['access_token']}"}
    analyst_headers = {"Authorization": f"Bearer {analyst['access_token']}"}

    # Manager can create & update
    created_by_manager = client.post(
        f"/api/v1/restaurants/{restaurant_a['id']}/branches",
        headers=manager_headers,
        json={"name": "East"},
    )
    assert created_by_manager.status_code == 201

    updated_by_manager = client.patch(
        f"/api/v1/restaurants/{restaurant_a['id']}/branches/{branch_a['id']}",
        headers=manager_headers,
        json={"phone": "+1-555-0200"},
    )
    assert updated_by_manager.status_code == 200

    # Analyst can read list & detail, cannot create or update (403)
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches/{branch_a['id']}",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches",
            headers=analyst_headers,
            json={"name": "South"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches/{branch_a['id']}",
            headers=analyst_headers,
            json={"name": "Renamed"},
        ).status_code
        == 403
    )

    # Cross-restaurant isolation: owner_a cannot access restaurant_b or branch_b
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_b['id']}/branches",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches/{branch_b['id']}",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_a['id']}/branches/{branch_b['id']}",
            headers=headers_a,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{uuid4()}/branches",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/restaurants/not-a-uuid/branches",
            headers=headers_a,
        ).status_code
        == 422
    )


def test_branch_validation_and_duplicate_name_conflict(client: TestClient) -> None:
    owner = register(client, "branch-val@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    restaurant = create_restaurant(client, owner["access_token"], "Validation Cafe")
    restaurant_id = restaurant["id"]

    # Reject client-supplied restaurant_id, invalid timezone, blank name
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/branches",
            headers=headers,
            json={"name": "Central", "restaurant_id": str(uuid4())},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/branches",
            headers=headers,
            json={"name": "Central", "timezone": "Not/AZone"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/branches",
            headers=headers,
            json={"name": "   "},
        ).status_code
        == 422
    )

    first = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Central"},
    )
    assert first.status_code == 201
    second = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "West"},
    )
    assert second.status_code == 201

    # Duplicate case-insensitive name on create and update -> 409
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/branches",
            headers=headers,
            json={"name": "central"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/branches/{second.json()['id']}",
            headers=headers,
            json={"name": "CENTRAL"},
        ).status_code
        == 409
    )

    # Empty patch and explicit null on required fields -> 422
    branch_id = first.json()["id"]
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/branches/{branch_id}",
            headers=headers,
            json={},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/branches/{branch_id}",
            headers=headers,
            json={"name": None},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/branches/{branch_id}",
            headers=headers,
            json={"is_active": None},
        ).status_code
        == 422
    )
