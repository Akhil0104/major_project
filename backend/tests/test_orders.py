from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


def _setup_restaurant_context(client: TestClient, email: str = "orders-owner@example.com"):
    token = _register(client, email)
    headers = {"Authorization": f"Bearer {token}"}
    restaurant = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Bistro Central", "timezone": "UTC", "currency": "USD"},
    ).json()
    rest_id = restaurant["id"]

    branch_a = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Main Hall", "timezone": "UTC"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Patio", "timezone": "UTC"},
    ).json()
    cat_mains = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-categories",
        headers=headers,
        json={"name": "Mains"},
    ).json()
    pasta = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Pasta", "selling_price": "15.00", "category_id": cat_mains["id"]},
    ).json()
    salad = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Garden Salad", "selling_price": "8.00"},
    ).json()
    return headers, rest_id, branch_a, branch_b, pasta, salad


def test_order_lifecycle_server_pricing_totals_completion_and_immutability(
    client: TestClient,
) -> None:
    headers, rest_id, branch_a, branch_b, pasta, salad = _setup_restaurant_context(client)
    today = date.today().isoformat()

    customer = client.post(
        f"/api/v1/restaurants/{rest_id}/customers",
        headers=headers,
        json={"name": "Alice Mercer", "email": "alice@example.com"},
    )
    assert customer.status_code == 201
    cust_id = customer.json()["id"]

    # Create open order: 2 x Pasta ($15) with $2 discount + $1.50 tax = $29.50
    created = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "customer_id": cust_id,
            "order_number": "POS-1001",
            "source": "pos",
            "business_date": today,
            "items": [
                {
                    "menu_item_id": pasta["id"],
                    "quantity": "2",
                    "discount_amount": "2.00",
                    "tax_amount": "1.50",
                }
            ],
        },
    )
    assert created.status_code == 201
    order = created.json()
    assert order["status"] == "open"
    assert order["completed_at"] is None
    assert order["branch_name"] == "Main Hall"
    assert order["customer_name"] == "Alice Mercer"
    assert Decimal(order["items"][0]["unit_price"]) == Decimal("15.0000")
    assert Decimal(order["subtotal"]) == Decimal("30.0000")
    assert Decimal(order["discount_total"]) == Decimal("2.0000")
    assert Decimal(order["tax_total"]) == Decimal("1.5000")
    assert Decimal(order["total_amount"]) == Decimal("29.5000")

    # Menu item price changes later do NOT mutate existing order snapshot
    client.patch(
        f"/api/v1/restaurants/{rest_id}/menu-items/{pasta['id']}",
        headers=headers,
        json={"selling_price": "20.00"},
    )
    refetched = client.get(f"/api/v1/restaurants/{rest_id}/orders/{order['id']}", headers=headers)
    assert Decimal(refetched.json()["items"][0]["unit_price"]) == Decimal("15.0000")

    # Add second item (Garden Salad @ $8.00) -> subtotal 38.00, total 37.50
    added_line = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/items",
        headers=headers,
        json={"menu_item_id": salad["id"], "quantity": "1"},
    )
    assert added_line.status_code == 201
    assert len(added_line.json()["items"]) == 2
    assert Decimal(added_line.json()["subtotal"]) == Decimal("38.0000")
    salad_line_id = next(
        line["id"] for line in added_line.json()["items"] if line["menu_item_id"] == salad["id"]
    )

    # Update salad quantity to 2 -> subtotal 46.00, total 45.50
    updated_line = client.patch(
        f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/items/{salad_line_id}",
        headers=headers,
        json={"quantity": "2"},
    )
    assert updated_line.status_code == 200
    assert Decimal(updated_line.json()["subtotal"]) == Decimal("46.0000")
    assert Decimal(updated_line.json()["total_amount"]) == Decimal("45.5000")

    # Complete order -> records SaleLines atomically for Branch A & freezes order
    completed = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete",
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None

    # Double-completion or post-completion edits are blocked (409)
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete",
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/cancel",
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}",
            headers=headers,
            json={"order_number": "POS-9999"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/items",
            headers=headers,
            json={"menu_item_id": salad["id"], "quantity": "1"},
        ).status_code
        == 409
    )

    # Verify branch-scoped SalesSummary reflects completed order (net 28 + 16 = 44.00)
    sales_branch_a = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    ).json()
    assert Decimal(sales_branch_a["revenue"]) == Decimal("44.0000")
    assert Decimal(sales_branch_a["units_sold"]) == Decimal("4.0000")

    # Branch B has 0 sales
    sales_branch_b = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_b["id"]},
    ).json()
    assert Decimal(sales_branch_b["revenue"]) == Decimal("0")

    # Orders summary includes daily counts & real category distribution
    summary = client.get(
        f"/api/v1/restaurants/{rest_id}/orders/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    )
    assert summary.status_code == 200
    body = summary.json()
    assert body["completed_orders"] == 1
    assert Decimal(body["completed_revenue"]) == Decimal("45.5000")
    assert Decimal(body["average_order_value"]) == Decimal("45.5000")
    assert len(body["daily_counts"]) == 1
    assert {c["category_name"]: Decimal(c["revenue"]) for c in body["category_sales"]} == {
        "Mains": Decimal("29.5000"),
        "Uncategorized": Decimal("16.0000"),
    }


def test_order_cancellation_validation_and_filtering(client: TestClient) -> None:
    headers, rest_id, branch_a, branch_b, pasta, salad = _setup_restaurant_context(
        client, "orders-cancel@example.com"
    )
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    order = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "order_number": "MAN-01",
            "source": "manual",
            "business_date": today,
            "items": [{"menu_item_id": pasta["id"], "quantity": "1"}],
        },
    ).json()

    # Cannot delete last remaining item
    assert (
        client.delete(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/items/{order['items'][0]['id']}",
            headers=headers,
        ).status_code
        == 422
    )

    # Discount exceeding subtotal rejected (1 * 15 = 15 < 20)
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders",
            headers=headers,
            json={
                "branch_id": branch_a["id"],
                "business_date": today,
                "items": [
                    {"menu_item_id": pasta["id"], "quantity": "1", "discount_amount": "20"}
                ],
            },
        ).status_code
        == 422
    )

    # Duplicate order_number on same branch -> 409; same order_number on Branch B -> 201
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders",
            headers=headers,
            json={
                "branch_id": branch_a["id"],
                "order_number": "MAN-01",
                "business_date": today,
                "items": [{"menu_item_id": salad["id"], "quantity": "1"}],
            },
        ).status_code
        == 409
    )
    order_b = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_b["id"],
            "order_number": "MAN-01",
            "source": "online",
            "business_date": yesterday,
            "items": [{"menu_item_id": salad["id"], "quantity": "2"}],
        },
    )
    assert order_b.status_code == 201

    cancelled = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/cancel",
        headers=headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["completed_at"] is None

    # Cancelled order cannot be edited and emits 0 sales
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete",
            headers=headers,
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/sales/summary",
            headers=headers,
            params={"start_date": yesterday, "end_date": today},
        ).json()["sales_line_count"]
        == 0
    )

    # Filtering by branch & status
    filtered = client.get(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        params={"branch_id": branch_b["id"], "status_filter": "open"},
    )
    assert filtered.status_code == 200
    assert [entry["id"] for entry in filtered.json()["items"]] == [order_b.json()["id"]]


def test_orders_security_role_and_cross_restaurant_isolation(client: TestClient) -> None:
    headers_a, rest_a, branch_a, _, pasta_a, _ = _setup_restaurant_context(
        client, "sec-a@example.com"
    )
    headers_b, rest_b, branch_b, _, pasta_b, _ = _setup_restaurant_context(
        client, "sec-b@example.com"
    )
    today = date.today().isoformat()

    # Cross-restaurant branch rejected cleanly with 404
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": branch_b["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
            },
        ).status_code
        == 404
    )

    # Cross-restaurant menu item rejected cleanly with 422
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": branch_a["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_b["id"], "quantity": "1"}],
            },
        ).status_code
        == 422
    )

    # Client-supplied price or restaurant_id rejected with 422
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": branch_a["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1", "unit_price": "0.01"}],
            },
        ).status_code
        == 422
    )

    order_a = client.post(
        f"/api/v1/restaurants/{rest_a}/orders",
        headers=headers_a,
        json={
            "branch_id": branch_a["id"],
            "business_date": today,
            "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
        },
    ).json()

    # Cross-restaurant read/mutation returns 404
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}",
            headers=headers_b,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_b}/orders/{order_a['id']}",
            headers=headers_b,
        ).status_code
        == 404
    )

    # Analyst has read-only access
    from uuid import UUID

    from app.db.models import RestaurantMembership
    from app.db.session import get_db
    from app.main import app

    analyst_user = client.post(
        "/api/v1/auth/register",
        json={"email": "orders-analyst@example.com", "password": "a-secure-test-password"},
    ).json()
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        session.add(
            RestaurantMembership(
                user_id=UUID(analyst_user["user"]["id"]),
                restaurant_id=UUID(rest_a),
                role="analyst",
            )
        )
        session.commit()
    finally:
        session_gen.close()
    analyst_headers = {"Authorization": f"Bearer {analyst_user['access_token']}"}

    assert (
        client.get(f"/api/v1/restaurants/{rest_a}/orders", headers=analyst_headers).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=analyst_headers,
            json={
                "branch_id": branch_a["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/complete",
            headers=analyst_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/sales",
            headers=analyst_headers,
            json={
                "business_date": today,
                "item_name": "Pasta",
                "quantity": "1",
                "unit_price": "15",
            },
        ).status_code
        == 403
    )


def test_order_audit_trail_ci_order_number_cancellation_reason_and_reconciliation(
    client: TestClient,
) -> None:
    headers, rest_id, branch_a, branch_b, pasta, salad = _setup_restaurant_context(
        client, email="orders-73@example.com"
    )
    today = date.today().isoformat()

    created = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "order_number": "ORD-CI-100",
            "source": "pos",
            "business_date": today,
            "items": [
                {
                    "menu_item_id": pasta["id"],
                    "quantity": "2",
                    "discount_amount": "5.00",
                    "tax_amount": "2.50",
                }
            ],
        },
    )
    assert created.status_code == 201
    order_id = created.json()["id"]

    # Case-insensitive duplicate order_number in the same branch returns 409
    dup_ci = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "order_number": "ord-ci-100",
            "business_date": today,
            "items": [{"menu_item_id": salad["id"], "quantity": "1"}],
        },
    )
    assert dup_ci.status_code == 409

    # Same order_number in another branch is allowed
    other_branch_order = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_b["id"],
            "order_number": "ord-ci-100",
            "business_date": today,
            "items": [{"menu_item_id": salad["id"], "quantity": "1"}],
        },
    )
    assert other_branch_order.status_code == 201

    # Complete first order and verify order-to-sale traceability + reconciliation
    completed = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}/complete",
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    # Re-completing returns 409 and creates no extra sales lines
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order_id}/complete",
            headers=headers,
        ).status_code
        == 409
    )

    sales_lines = client.get(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    ).json()["items"]
    assert len(sales_lines) == 1
    assert sales_lines[0]["source"] == "order"
    assert sales_lines[0]["order_item_id"] == completed.json()["items"][0]["id"]
    assert Decimal(sales_lines[0]["total_amount"]) == Decimal("25.0000")

    order_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/orders/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    ).json()
    sales_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    ).json()
    assert Decimal(order_summary["net_revenue"]) == Decimal("25.0000")
    assert Decimal(order_summary["discount_total"]) == Decimal("5.0000")
    assert Decimal(order_summary["tax_total"]) == Decimal("2.5000")
    assert Decimal(order_summary["completed_revenue"]) == Decimal("27.5000")
    assert Decimal(order_summary["net_revenue"]) == Decimal(sales_summary["revenue"])

    # Cancel second order with reason
    cancelled = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{other_branch_order.json()['id']}/cancel",
        headers=headers,
        json={"reason": "Customer left before prep"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancelled_at"] is not None
    assert cancelled.json()["cancellation_reason"] == "Customer left before prep"

    audit_resp = client.get(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}/audit",
        headers=headers,
    )
    assert audit_resp.status_code == 200
    actions = [entry["action"] for entry in audit_resp.json()["items"]]
    assert actions == ["create", "complete"]
    assert audit_resp.json()["items"][0]["actor_email_snapshot"] == "orders-73@example.com"

    cancel_audit = client.get(
        f"/api/v1/restaurants/{rest_id}/orders/{other_branch_order.json()['id']}/audit",
        headers=headers,
    ).json()["items"]
    assert [entry["action"] for entry in cancel_audit] == ["create", "cancel"]
    assert cancel_audit[1]["changes"]["cancellation_reason"] == "Customer left before prep"

    # Cross-restaurant audit access rejected
    outsider_token = _register(client, "outsider-audit@example.com")
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/orders/{order_id}/audit",
            headers={"Authorization": f"Bearer {outsider_token}"},
        ).status_code
        == 404
    )

