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


def create_restaurant(client: TestClient, token: str, name: str = "Category Bistro") -> dict:
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "timezone": "UTC", "currency": "USD"},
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


def test_menu_categories_require_authentication(client: TestClient) -> None:
    restaurant_id = str(uuid4())
    category_id = str(uuid4())

    assert client.get(f"/api/v1/restaurants/{restaurant_id}/menu-categories").status_code == 401
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories",
            json={"name": "Desserts"},
        ).status_code
        == 401
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories/{category_id}"
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories/{category_id}",
            json={"name": "Sweets"},
        ).status_code
        == 401
    )


def test_menu_category_crud_ordering_filtering_and_activation(client: TestClient) -> None:
    owner = register(client, "cat-owner@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    restaurant = create_restaurant(client, owner["access_token"])
    restaurant_id = restaurant["id"]

    empty = client.get(f"/api/v1/restaurants/{restaurant_id}/menu-categories", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"items": []}

    mains = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Mains", "description": "Hot entrees", "display_order": 20},
    )
    assert mains.status_code == 201
    mains_body = mains.json()
    assert mains_body["restaurant_id"] == restaurant_id
    assert mains_body["display_order"] == 20
    assert mains_body["is_active"] is True

    starters = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Starters", "display_order": 10},
    )
    assert starters.status_code == 201
    starters_body = starters.json()

    # Listed in display_order ascending
    listed = client.get(f"/api/v1/restaurants/{restaurant_id}/menu-categories", headers=headers)
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()["items"]] == ["Starters", "Mains"]

    # Retrieve detail
    detail = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories/{mains_body['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["description"] == "Hot entrees"

    # Partial update preserves omitted fields and supports reordering & clearing description
    reordered = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories/{mains_body['id']}",
        headers=headers,
        json={"display_order": 5, "description": None},
    )
    assert reordered.status_code == 200
    assert reordered.json()["name"] == "Mains"
    assert reordered.json()["display_order"] == 5
    assert reordered.json()["description"] is None
    assert reordered.json()["is_active"] is True

    after_reorder = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
    )
    assert [item["name"] for item in after_reorder.json()["items"]] == ["Mains", "Starters"]

    # Deactivate and filter by active/inactive and search
    deactivated = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories/{starters_body['id']}",
        headers=headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    active_only = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        params={"is_active": "true"},
    )
    assert [item["name"] for item in active_only.json()["items"]] == ["Mains"]

    inactive_only = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        params={"is_active": "false"},
    )
    assert [item["name"] for item in inactive_only.json()["items"]] == ["Starters"]

    searched = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        params={"search": "start"},
    )
    assert [item["name"] for item in searched.json()["items"]] == ["Starters"]


def test_menu_category_validation_and_duplicate_conflicts(client: TestClient) -> None:
    owner = register(client, "cat-val@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    restaurant = create_restaurant(client, owner["access_token"], "Validation Cafe")
    restaurant_id = restaurant["id"]

    # Invalid display_order, blank name, extra field
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories",
            headers=headers,
            json={"name": "Drinks", "display_order": -1},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories",
            headers=headers,
            json={"name": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories",
            headers=headers,
            json={"name": "Drinks", "restaurant_id": str(uuid4())},
        ).status_code
        == 422
    )

    first = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Beverages"},
    )
    assert first.status_code == 201
    second = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Sides"},
    )
    assert second.status_code == 201

    # Duplicate case-insensitive name on create and update -> 409
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories",
            headers=headers,
            json={"name": "beverages"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/menu-categories/{second.json()['id']}",
            headers=headers,
            json={"name": "BEVERAGES"},
        ).status_code
        == 409
    )

    # Explicit null and invalid fields on PATCH -> 422
    category_id = first.json()["id"]
    for bad_patch in (
        {},
        {"name": None},
        {"display_order": None},
        {"is_active": None},
        {"display_order": -5},
        {"extra": "nope"},
    ):
        assert (
            client.patch(
                f"/api/v1/restaurants/{restaurant_id}/menu-categories/{category_id}",
                headers=headers,
                json=bad_patch,
            ).status_code
            == 422
        )


def test_menu_category_authorization_and_cross_restaurant_isolation(client: TestClient) -> None:
    owner_a = register(client, "cat-owner-a@example.com")
    headers_a = {"Authorization": f"Bearer {owner_a['access_token']}"}
    restaurant_a = create_restaurant(client, owner_a["access_token"], "Rest A")

    owner_b = register(client, "cat-owner-b@example.com")
    headers_b = {"Authorization": f"Bearer {owner_b['access_token']}"}
    restaurant_b = create_restaurant(client, owner_b["access_token"], "Rest B")

    cat_a = client.post(
        f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories",
        headers=headers_a,
        json={"name": "Mains"},
    ).json()
    cat_b = client.post(
        f"/api/v1/restaurants/{restaurant_b['id']}/menu-categories",
        headers=headers_b,
        json={"name": "Mains"},
    ).json()

    manager = register(client, "cat-manager@example.com")
    analyst = register(client, "cat-analyst@example.com")
    add_membership(manager["user"]["id"], restaurant_a["id"], "manager")
    add_membership(analyst["user"]["id"], restaurant_a["id"], "analyst")
    manager_headers = {"Authorization": f"Bearer {manager['access_token']}"}
    analyst_headers = {"Authorization": f"Bearer {analyst['access_token']}"}

    # Manager can create and update
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories",
            headers=manager_headers,
            json={"name": "Desserts"},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories/{cat_a['id']}",
            headers=manager_headers,
            json={"display_order": 1},
        ).status_code
        == 200
    )

    # Analyst can list & read, receives 403 on writes
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories/{cat_a['id']}",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories",
            headers=analyst_headers,
            json={"name": "Blocked"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories/{cat_a['id']}",
            headers=analyst_headers,
            json={"name": "Blocked"},
        ).status_code
        == 403
    )

    # Cross-restaurant isolation -> 404
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_b['id']}/menu-categories",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories/{cat_b['id']}",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_a['id']}/menu-categories/{cat_b['id']}",
            headers=headers_a,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
