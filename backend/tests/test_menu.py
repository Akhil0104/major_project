from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient


def create_restaurant(client: TestClient) -> tuple[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": "menu-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = registration["access_token"]
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Menu Restaurant", "timezone": "UTC", "currency": "USD"},
    )
    assert response.status_code == 201
    return token, response.json()["id"]


def create_recipe(client: TestClient, token: str, restaurant_id: str) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    ingredient = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={
            "name": "Flour",
            "unit": "kg",
            "unit_cost": "2",
            "current_stock": "1",
        },
    )
    assert ingredient.status_code == 201
    item = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Bread",
            "selling_price": "10",
            "recipe": [{"ingredient_id": ingredient.json()["id"], "quantity": "0.5"}],
        },
    )
    assert item.status_code == 201


def test_menu_profitability_uses_recipe_cost_and_real_sales(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    create_recipe(client, token, restaurant_id)
    headers = {"Authorization": f"Bearer {token}"}
    business_date = date.today().isoformat()
    sale = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "business_date": business_date,
            "item_name": "Bread",
            "quantity": "3",
            "unit_price": "10",
        },
    )
    assert sale.status_code == 201

    response = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu/profitability",
        headers=headers,
        params={"start_date": business_date, "end_date": business_date},
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["recipe_complete"] is True
    assert Decimal(item["ingredient_cost_per_unit"]) == Decimal("1.0000")
    assert Decimal(item["contribution_per_unit"]) == Decimal("9.0000")
    assert Decimal(item["estimated_ingredient_cost"]) == Decimal("3.0000")
    assert Decimal(item["estimated_contribution"]) == Decimal("27.0000")


def test_ingredient_names_are_unique_without_case_sensitivity(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "name": "Olive Oil",
        "unit": "l",
        "unit_cost": "5",
        "current_stock": "1",
    }

    created = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json=payload,
    )
    duplicate = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={**payload, "name": "olive oil"},
    )

    assert created.status_code == 201
    assert duplicate.status_code == 409


def test_ingredient_plan_uses_latest_sufficient_forecast(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    create_recipe(client, token, restaurant_id)
    headers = {"Authorization": f"Bearer {token}"}

    for offset in range(24):
        response = client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": (date.today() - timedelta(days=offset)).isoformat(),
                "item_name": "Bread",
                "quantity": "2",
                "unit_price": "10",
            },
        )
        assert response.status_code == 201

    forecast = client.post(
        f"/api/v1/restaurants/{restaurant_id}/forecast/demand",
        headers=headers,
        json={"horizon_days": 2},
    )
    assert forecast.status_code == 200
    plan = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ingredient-plan",
        headers=headers,
    )

    assert plan.status_code == 200
    result = plan.json()
    assert result["horizon_days"] == 2
    assert result["menu_items_without_recipe"] == []
    assert Decimal(result["items"][0]["forecast_requirement"]) == Decimal("1.7143")
    assert Decimal(result["items"][0]["suggested_purchase_quantity"]) == Decimal("0.7143")


def _register_and_add_membership(
    client: TestClient,
    email: str,
    restaurant_id: str,
    role: str,
) -> str:
    from uuid import UUID

    from app.db.models import RestaurantMembership
    from app.db.session import get_db
    from app.main import app

    user = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    ).json()
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        session.add(
            RestaurantMembership(
                user_id=UUID(user["user"]["id"]),
                restaurant_id=UUID(restaurant_id),
                role=role,
            )
        )
        session.commit()
    finally:
        session_gen.close()
    return user["access_token"]


def test_menu_item_crud_category_assignment_search_and_filtering(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}

    starters = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Starters", "display_order": 1},
    ).json()
    mains = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Mains", "display_order": 2},
    ).json()

    # Empty listing
    empty = client.get(f"/api/v1/restaurants/{restaurant_id}/menu-items", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"items": []}

    # Create categorized item with recipe & uncategorized item without recipe
    soup = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Tomato Soup",
            "selling_price": "7.50",
            "category_id": starters["id"],
        },
    )
    assert soup.status_code == 201
    soup_body = soup.json()
    assert soup_body["category_id"] == starters["id"]
    assert soup_body["category_name"] == "Starters"
    assert Decimal(soup_body["selling_price"]) == Decimal("7.5000")

    bread = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={"name": "Garlic Bread", "selling_price": "4.25"},
    )
    assert bread.status_code == 201
    bread_body = bread.json()
    assert bread_body["category_id"] is None

    # List all, filter by category_id, filter uncategorized, search by name
    listed = client.get(f"/api/v1/restaurants/{restaurant_id}/menu-items", headers=headers)
    assert [item["name"] for item in listed.json()["items"]] == ["Garlic Bread", "Tomato Soup"]

    by_cat = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        params={"category_id": starters["id"]},
    )
    assert [item["name"] for item in by_cat.json()["items"]] == ["Tomato Soup"]

    uncat = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        params={"uncategorized": "true"},
    )
    assert [item["name"] for item in uncat.json()["items"]] == ["Garlic Bread"]

    searched = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        params={"search": "garlic"},
    )
    assert [item["name"] for item in searched.json()["items"]] == ["Garlic Bread"]

    # Retrieve detail
    detail = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup_body['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["category_name"] == "Starters"

    # Update price, name, category_id, and uncategorize
    reassigned = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup_body['id']}",
        headers=headers,
        json={
            "name": "Roasted Tomato Soup",
            "selling_price": "8.75",
            "category_id": mains["id"],
        },
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["name"] == "Roasted Tomato Soup"
    assert Decimal(reassigned.json()["selling_price"]) == Decimal("8.7500")
    assert reassigned.json()["category_id"] == mains["id"]
    assert reassigned.json()["category_name"] == "Mains"

    uncategorized_patch = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup_body['id']}",
        headers=headers,
        json={"category_id": None},
    )
    assert uncategorized_patch.status_code == 200
    assert uncategorized_patch.json()["category_id"] is None
    assert uncategorized_patch.json()["category_name"] is None
    assert Decimal(uncategorized_patch.json()["selling_price"]) == Decimal("8.7500")


def test_menu_item_security_validation_and_cross_restaurant_category_rejection(
    client: TestClient,
) -> None:
    from uuid import uuid4

    token_a, rest_a = create_restaurant(client)
    headers_a = {"Authorization": f"Bearer {token_a}"}

    other_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "menu-other@example.com", "password": "a-secure-test-password"},
    ).json()
    token_b = other_reg["access_token"]
    rest_b = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"name": "Other Rest", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    cat_b = client.post(
        f"/api/v1/restaurants/{rest_b}/menu-categories",
        headers=headers_b,
        json={"name": "Foreign Category"},
    ).json()
    inactive_cat_a = client.post(
        f"/api/v1/restaurants/{rest_a}/menu-categories",
        headers=headers_a,
        json={"name": "Archived Category"},
    ).json()
    client.patch(
        f"/api/v1/restaurants/{rest_a}/menu-categories/{inactive_cat_a['id']}",
        headers=headers_a,
        json={"is_active": False},
    )

    # Reject unknown, inactive, and cross-restaurant category_id on POST -> 422
    for bad_cat_id in (str(uuid4()), inactive_cat_a["id"], cat_b["id"]):
        assert (
            client.post(
                f"/api/v1/restaurants/{rest_a}/menu-items",
                headers=headers_a,
                json={"name": "Pasta", "selling_price": "10", "category_id": bad_cat_id},
            ).status_code
            == 422
        )

    item_a = client.post(
        f"/api/v1/restaurants/{rest_a}/menu-items",
        headers=headers_a,
        json={"name": "Pasta", "selling_price": "10"},
    ).json()
    item_b = client.post(
        f"/api/v1/restaurants/{rest_b}/menu-items",
        headers=headers_b,
        json={"name": "Pizza", "selling_price": "12"},
    ).json()

    # Duplicate name on create and patch -> 409
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/menu-items",
            headers=headers_a,
            json={"name": "pasta", "selling_price": "11"},
        ).status_code
        == 409
    )
    second_a = client.post(
        f"/api/v1/restaurants/{rest_a}/menu-items",
        headers=headers_a,
        json={"name": "Salad", "selling_price": "8"},
    ).json()
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/menu-items/{second_a['id']}",
            headers=headers_a,
            json={"name": "PASTA"},
        ).status_code
        == 409
    )

    # Explicit null and negative price on PATCH -> 422
    for bad_patch in (
        {},
        {"name": None},
        {"selling_price": None},
        {"selling_price": "-1"},
        {"category_id": cat_b["id"]},
        {"category_id": str(uuid4())},
        {"category_id": inactive_cat_a["id"]},
    ):
        assert (
            client.patch(
                f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}",
                headers=headers_a,
                json=bad_patch,
            ).status_code
            == 422
        )

    # Cross-restaurant item detail/update -> 404
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_b['id']}",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_b['id']}",
            headers=headers_a,
            json={"selling_price": "1"},
        ).status_code
        == 404
    )

    # Analyst can list & read, receives 403 on POST/PATCH; unauthenticated gets 401
    analyst_token = _register_and_add_membership(
        client, "menu-analyst@example.com", rest_a, "analyst"
    )
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/menu-items",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/menu-items",
            headers=analyst_headers,
            json={"name": "Blocked", "selling_price": "5"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}",
            headers=analyst_headers,
            json={"selling_price": "5"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/restaurants/{rest_a}/menu-items").status_code == 401


def test_recipe_crud_ingredient_updates_and_yield_costing(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}

    tomato = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={"name": "Tomato", "unit": "kg", "unit_cost": "3", "current_stock": "10"},
    ).json()
    cheese = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={"name": "Cheese", "unit": "kg", "unit_cost": "4", "current_stock": "5"},
    ).json()
    soup = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={"name": "Tomato Soup", "selling_price": "10.00"},
    ).json()

    initial_recipe = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe",
        headers=headers,
    )
    assert initial_recipe.status_code == 200
    assert initial_recipe.json()["recipe_complete"] is False
    assert initial_recipe.json()["ingredients"] == []

    added_tomato = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe/ingredients",
        headers=headers,
        json={"ingredient_id": tomato["id"], "quantity": "2"},
    )
    assert added_tomato.status_code == 201
    assert Decimal(added_tomato.json()["total_recipe_cost"]) == Decimal("6.0000")
    assert Decimal(added_tomato.json()["cost_per_serving"]) == Decimal("6.0000")
    assert Decimal(added_tomato.json()["food_cost_percentage"]) == Decimal("60.00")

    # Duplicate ingredient in same recipe -> 409
    dup_line = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe/ingredients",
        headers=headers,
        json={"ingredient_id": tomato["id"], "quantity": "1"},
    )
    assert dup_line.status_code == 409

    # Update yield to 4 portions -> cost_per_serving = 6 / 4 = 1.5000
    updated_header = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe",
        headers=headers,
        json={
            "yield_quantity": "4",
            "yield_unit": "bowl",
            "instructions": "Simmer 20 minutes",
        },
    )
    assert updated_header.status_code == 200
    assert Decimal(updated_header.json()["cost_per_serving"]) == Decimal("1.5000")
    assert Decimal(updated_header.json()["food_cost_percentage"]) == Decimal("15.00")
    assert updated_header.json()["instructions"] == "Simmer 20 minutes"

    # Explicit null rejection on non-nullable fields
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe",
            headers=headers,
            json={"yield_quantity": None},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{restaurant_id}/ingredients/{tomato['id']}",
            headers=headers,
            json={"unit_cost": None},
        ).status_code
        == 422
    )

    # Clear nullable instructions
    cleared = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe",
        headers=headers,
        json={"instructions": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["instructions"] is None

    # Add cheese (0.5 kg * 4 = 2.00) -> total 8.00 / 4 = 2.00 per serving
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe/ingredients",
        headers=headers,
        json={"ingredient_id": cheese["id"], "quantity": "0.5"},
    )

    # Update Cheese unit_cost from 4 to 8 via PATCH /ingredients/{id}
    dup_ing = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/ingredients/{cheese['id']}",
        headers=headers,
        json={"name": "tomato"},
    )
    assert dup_ing.status_code == 409

    patched_cheese = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/ingredients/{cheese['id']}",
        headers=headers,
        json={"unit_cost": "8.00"},
    )
    assert patched_cheese.status_code == 200
    assert Decimal(patched_cheese.json()["unit_cost"]) == Decimal("8.0000")

    recalculated = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe",
        headers=headers,
    ).json()
    # Tomato (2*3=6) + Cheese (0.5*8=4) = 10 / 4 servings = 2.5000
    assert Decimal(recalculated["total_recipe_cost"]) == Decimal("10.0000")
    assert Decimal(recalculated["cost_per_serving"]) == Decimal("2.5000")
    assert Decimal(recalculated["contribution_per_unit"]) == Decimal("7.5000")

    # Update Cheese quantity to 1.0 -> 6 + 8 = 14 / 4 = 3.5000
    updated_line = client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe/ingredients/{cheese['id']}",
        headers=headers,
        json={"quantity": "1"},
    )
    assert updated_line.status_code == 200
    assert Decimal(updated_line.json()["cost_per_serving"]) == Decimal("3.5000")

    # Delete Cheese line -> back to Tomato only (6 / 4 = 1.5000)
    removed_line = client.delete(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{soup['id']}/recipe/ingredients/{cheese['id']}",
        headers=headers,
    )
    assert removed_line.status_code == 200
    assert len(removed_line.json()["ingredients"]) == 1
    assert Decimal(removed_line.json()["cost_per_serving"]) == Decimal("1.5000")


def test_menu_profitability_yield_and_menu_engineering_classification(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today().isoformat()

    cat_mains = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-categories",
        headers=headers,
        json={"name": "Mains"},
    ).json()
    base_ing = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingredients",
        headers=headers,
        json={"name": "Base Mix", "unit": "kg", "unit_cost": "10", "current_stock": "20"},
    ).json()

    # Create 4 costed items + 1 uncosted item:
    # Star: Steak price 12, batch 2 servings using 0.8kg (8.00 / 2 = 4.00) -> 8.00 margin, 20 sold
    steak = client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Steak",
            "selling_price": "12",
            "category_id": cat_mains["id"],
            "recipe": [{"ingredient_id": base_ing["id"], "quantity": "0.8"}],
        },
    ).json()
    client.patch(
        f"/api/v1/restaurants/{restaurant_id}/menu-items/{steak['id']}/recipe",
        headers=headers,
        json={"yield_quantity": "2", "yield_unit": "plate"},
    )
    # Plowhorse: Fries price 4, cost 2.00 -> contrib 2.00, 20 sold
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Fries",
            "selling_price": "4",
            "recipe": [{"ingredient_id": base_ing["id"], "quantity": "0.2"}],
        },
    )
    # Puzzle: Lobster price 14, cost 5.00 -> contrib 9.00, 2 sold
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Lobster",
            "selling_price": "14",
            "category_id": cat_mains["id"],
            "recipe": [{"ingredient_id": base_ing["id"], "quantity": "0.5"}],
        },
    )
    # Dog: Toast price 2, cost 1.00 -> contrib 1.00, 2 sold
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={
            "name": "Toast",
            "selling_price": "2",
            "recipe": [{"ingredient_id": base_ing["id"], "quantity": "0.1"}],
        },
    )
    # Uncosted: Special Soda (no recipe), 5 sold
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/menu-items",
        headers=headers,
        json={"name": "Special Soda", "selling_price": "3"},
    )

    for item_name, qty, price in [
        ("Steak", "20", "12"),
        ("Fries", "20", "4"),
        ("Lobster", "2", "14"),
        ("Toast", "2", "2"),
        ("Special Soda", "5", "3"),
    ]:
        sale = client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": today,
                "item_name": item_name,
                "quantity": qty,
                "unit_price": price,
            },
        )
        assert sale.status_code == 201

    resp = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu/profitability",
        headers=headers,
        params={"start_date": today, "end_date": today},
    )
    assert resp.status_code == 200
    body = resp.json()
    by_name = {entry["name"]: entry for entry in body["items"]}

    # Weighted avg contribution: (8*20 + 2*20 + 9*2 + 1*2) / 44 = 220 / 44 = 5.0000
    assert Decimal(body["average_contribution_per_unit"]) == Decimal("5.0000")
    # Popularity threshold: (44 / 4) * 0.70 = 7.7000
    assert Decimal(body["popularity_threshold_units"]) == Decimal("7.7000")
    assert body["quadrant_counts"] == {
        "star": 1,
        "plowhorse": 1,
        "puzzle": 1,
        "dog": 1,
        "uncosted": 1,
        "unclassified": 0,
    }

    assert Decimal(by_name["Steak"]["total_recipe_cost"]) == Decimal("8.0000")
    assert Decimal(by_name["Steak"]["ingredient_cost_per_unit"]) == Decimal("4.0000")
    assert Decimal(by_name["Steak"]["food_cost_percentage"]) == Decimal("33.33")
    assert by_name["Steak"]["menu_engineering_quadrant"] == "star"
    assert by_name["Steak"]["profitability_rank"] == 1
    assert by_name["Fries"]["menu_engineering_quadrant"] == "plowhorse"
    assert by_name["Lobster"]["menu_engineering_quadrant"] == "puzzle"
    assert by_name["Toast"]["menu_engineering_quadrant"] == "dog"
    assert by_name["Special Soda"]["menu_engineering_quadrant"] == "uncosted"
    assert by_name["Special Soda"]["profitability_rank"] is None

    # Query filtering preserves restaurant-wide quadrant classification
    filtered_stars = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu/profitability",
        headers=headers,
        params={"start_date": today, "end_date": today, "quadrant": "star"},
    )
    assert filtered_stars.status_code == 200
    assert [i["name"] for i in filtered_stars.json()["items"]] == ["Steak"]

    filtered_mains = client.get(
        f"/api/v1/restaurants/{restaurant_id}/menu/profitability",
        headers=headers,
        params={"start_date": today, "end_date": today, "category_id": cat_mains["id"]},
    )
    assert [i["name"] for i in filtered_mains.json()["items"]] == ["Lobster", "Steak"]


def test_recipe_and_ingredient_security_and_cross_restaurant_isolation(
    client: TestClient,
) -> None:
    token_a, rest_a = create_restaurant(client)
    headers_a = {"Authorization": f"Bearer {token_a}"}

    ing_a = client.post(
        f"/api/v1/restaurants/{rest_a}/ingredients",
        headers=headers_a,
        json={"name": "Salt", "unit": "kg", "unit_cost": "1", "current_stock": "5"},
    ).json()
    item_a = client.post(
        f"/api/v1/restaurants/{rest_a}/menu-items",
        headers=headers_a,
        json={"name": "Pretzel", "selling_price": "4"},
    ).json()

    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "rest-b-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token_b = reg_b["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}
    rest_b = client.post(
        "/api/v1/restaurants",
        headers=headers_b,
        json={"name": "Restaurant B", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    ing_b = client.post(
        f"/api/v1/restaurants/{rest_b}/ingredients",
        headers=headers_b,
        json={"name": "Foreign Spice", "unit": "kg", "unit_cost": "9", "current_stock": "2"},
    ).json()

    # Cannot link Restaurant B ingredient into Restaurant A recipe
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}/recipe/ingredients",
            headers=headers_a,
            json={"ingredient_id": ing_b["id"], "quantity": "1"},
        ).status_code
        == 422
    )
    # Cross-restaurant access blocked
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}/recipe",
            headers=headers_b,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_b}/menu-items/{item_a['id']}/recipe",
            headers=headers_b,
        ).status_code
        == 404
    )

    # Analyst cannot mutate recipes or ingredient costs
    analyst_token = _register_and_add_membership(
        client, "menu-recipe-analyst@example.com", rest_a, "analyst"
    )
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}/recipe",
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}/recipe",
            headers=analyst_headers,
            json={"yield_quantity": "2"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/menu-items/{item_a['id']}/recipe/ingredients",
            headers=analyst_headers,
            json={"ingredient_id": ing_a["id"], "quantity": "0.1"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/ingredients/{ing_a['id']}",
            headers=analyst_headers,
            json={"unit_cost": "2"},
        ).status_code
        == 403
    )


def test_menu_profitability_branch_filter_and_validation(client: TestClient) -> None:
    register = client.post(
        "/api/v1/auth/register",
        json={"email": "menu-branch@example.com", "password": "a-secure-test-password"},
    )
    headers = {"Authorization": f"Bearer {register.json()['access_token']}"}
    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Branch Bistro", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_a = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "East"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "West"},
    ).json()
    item = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Taco", "selling_price": "10.00"},
    ).json()

    today = date.today().isoformat()
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "business_date": today,
            "item_name": "Taco",
            "quantity": "4",
            "unit_price": "10.00",
        },
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_b["id"],
            "business_date": today,
            "item_name": "Taco",
            "quantity": "1",
            "unit_price": "10.00",
        },
    )

    resp_a = client.get(
        f"/api/v1/restaurants/{rest_id}/menu/profitability",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    )
    assert resp_a.status_code == 200
    assert resp_a.json()["branch_id"] == branch_a["id"]
    assert Decimal(resp_a.json()["total_units_sold"]) == Decimal("4")
    taco_row = next(
        entry for entry in resp_a.json()["items"] if entry["menu_item_id"] == item["id"]
    )
    assert Decimal(taco_row["sales_revenue"]) == Decimal("40.0000")

    bad_branch = client.get(
        f"/api/v1/restaurants/{rest_id}/menu/profitability",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": item["id"]},
    )
    assert bad_branch.status_code == 404

