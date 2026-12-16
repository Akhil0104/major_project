from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient


def _setup_inventory_context(client: TestClient, email: str = "inv-owner@example.com"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    rest = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Inventory Kitchen", "timezone": "UTC", "currency": "USD"},
    ).json()
    rest_id = rest["id"]

    branch_a = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Patio", "timezone": "UTC"},
    ).json()
    flour = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=headers,
        json={"name": "Flour", "unit": "kg", "unit_cost": "2.50", "current_stock": "0"},
    ).json()
    sugar = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=headers,
        json={"name": "Sugar", "unit": "kg", "unit_cost": "3.00", "current_stock": "0"},
    ).json()
    return headers, rest_id, branch_a, branch_b, flour, sugar


def test_branch_inventory_adjustments_counts_thresholds_and_transfers(
    client: TestClient,
) -> None:
    headers, rest_id, branch_a, branch_b, flour, sugar = _setup_inventory_context(client)

    # Initial branch inventory for Main shows 0 stock
    initial = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    )
    assert initial.status_code == 200
    assert initial.json()["total_items"] == 2
    assert Decimal(initial.json()["total_stock_value"]) == Decimal("0.0000")

    # Positive adjustment on Main (+10 kg Flour)
    adj = client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "ingredient_id": flour["id"],
            "quantity_delta": "10",
            "note": "Opening stock",
        },
    )
    assert adj.status_code == 201
    assert adj.json()["movement_type"] == "adjustment"
    assert Decimal(adj.json()["quantity_delta"]) == Decimal("10.0000")

    # Over-deduction rejected (cannot go below 0)
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
            headers=headers,
            json={
                "branch_id": branch_a["id"],
                "ingredient_id": flour["id"],
                "quantity_delta": "-15",
            },
        ).status_code
        == 422
    )

    # Set low-stock threshold (12) and reorder level (15) -> triggers low stock on Main
    thresh = client.patch(
        f"/api/v1/restaurants/{rest_id}/inventory/branches/{branch_a['id']}/ingredients/{flour['id']}/thresholds",
        headers=headers,
        json={"low_stock_threshold": "12", "reorder_level": "15"},
    )
    assert thresh.status_code == 200
    assert thresh.json()["is_low_stock"] is True
    assert thresh.json()["needs_reorder"] is True

    low_only = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch_a["id"], "low_stock_only": True},
    ).json()
    assert low_only["total_items"] == 1
    assert low_only["items"][0]["ingredient_name"] == "Flour"

    # Physical stock count to 8 kg -> records -2 adjustment
    counted = client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/counts",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "ingredient_id": flour["id"],
            "counted_quantity": "8",
        },
    )
    assert counted.status_code == 201
    assert Decimal(counted.json()["quantity_delta"]) == Decimal("-2.0000")

    # Transfer 3 kg Flour from Main to Patio
    transfer = client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/transfers",
        headers=headers,
        json={
            "from_branch_id": branch_a["id"],
            "to_branch_id": branch_b["id"],
            "ingredient_id": flour["id"],
            "quantity": "3",
            "note": "Evening prep",
        },
    )
    assert transfer.status_code == 201
    body = transfer.json()
    assert body["out_transaction"]["movement_type"] == "transfer_out"
    assert Decimal(body["out_transaction"]["quantity_delta"]) == Decimal("-3.0000")
    assert body["in_transaction"]["movement_type"] == "transfer_in"
    assert Decimal(body["in_transaction"]["quantity_delta"]) == Decimal("3.0000")
    assert (
        body["out_transaction"]["transfer_group_id"]
        == body["in_transaction"]["transfer_group_id"]
    )

    # Self-transfer and insufficient-stock transfer rejected
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/inventory/transfers",
            headers=headers,
            json={
                "from_branch_id": branch_a["id"],
                "to_branch_id": branch_a["id"],
                "ingredient_id": flour["id"],
                "quantity": "1",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/inventory/transfers",
            headers=headers,
            json={
                "from_branch_id": branch_a["id"],
                "to_branch_id": branch_b["id"],
                "ingredient_id": flour["id"],
                "quantity": "99",
            },
        ).status_code
        == 422
    )

    # Branch balances reconcile: Main has 5 kg ($12.50), Patio has 3 kg ($7.50)
    main_inv = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    ).json()
    patio_inv = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch_b["id"]},
    ).json()
    assert Decimal(main_inv["total_stock_value"]) == Decimal("12.5000")
    assert Decimal(patio_inv["total_stock_value"]) == Decimal("7.5000")

    # Branch-scoped transaction history
    patio_txs = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory/transactions",
        headers=headers,
        params={"branch_id": branch_b["id"]},
    ).json()["items"]
    assert len(patio_txs) == 1
    assert patio_txs[0]["movement_type"] == "transfer_in"


def test_suppliers_purchase_orders_and_controlled_receiving(client: TestClient) -> None:
    headers, rest_id, branch_a, _, flour, _ = _setup_inventory_context(
        client, "po-owner@example.com"
    )

    supplier = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers",
        headers=headers,
        json={"name": "Fresh Mills", "email": "orders@freshmills.example"},
    )
    assert supplier.status_code == 201
    sup_id = supplier.json()["id"]

    # Duplicate supplier name (case-insensitive) -> 409
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/suppliers",
            headers=headers,
            json={"name": "fresh mills"},
        ).status_code
        == 409
    )

    # Create draft PO for 10 kg Flour -> stock MUST remain 0
    po = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "supplier_id": sup_id,
            "items": [
                {"ingredient_id": flour["id"], "quantity_ordered": "10", "unit_cost": "2.40"}
            ],
        },
    )
    assert po.status_code == 201
    po_id = po.json()["id"]
    po_item_id = po.json()["items"][0]["id"]
    assert po.json()["status"] == "draft"
    assert (
        Decimal(
            client.get(
                f"/api/v1/restaurants/{rest_id}/inventory",
                headers=headers,
                params={"branch_id": branch_a["id"]},
            ).json()["total_stock_value"]
        )
        == Decimal("0.0000")
    )

    # Cannot receive draft PO before submission
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
            headers=headers,
            json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "4"}]},
        ).status_code
        == 409
    )

    # Submit PO -> stock MUST still remain 0
    submitted = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"
    assert (
        len(
            client.get(
                f"/api/v1/restaurants/{rest_id}/inventory/transactions",
                headers=headers,
            ).json()["items"]
        )
        == 0
    )

    # Partial receive 4 kg -> status partially_received, stock +4
    partial = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
        headers=headers,
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "4"}]},
    )
    assert partial.status_code == 200
    assert partial.json()["status"] == "partially_received"
    assert Decimal(partial.json()["items"][0]["quantity_received"]) == Decimal("4.0000")
    assert Decimal(partial.json()["items"][0]["remaining_quantity"]) == Decimal("6.0000")

    # Over-receiving 7 kg (> 6 remaining) rejected with 422
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
            headers=headers,
            json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "7"}]},
        ).status_code
        == 422
    )

    # Confirm remaining 6 kg -> status received, total stock 10 kg ($25.00)
    full = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
        headers=headers,
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "6"}]},
    )
    assert full.status_code == 200
    assert full.json()["status"] == "received"
    assert full.json()["received_at"] is not None

    # Cannot receive or cancel an already-received PO
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
            headers=headers,
            json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "1"}]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/cancel",
            headers=headers,
        ).status_code
        == 409
    )

    # Draft PO cancellation leaves stock untouched
    draft_po = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "supplier_id": sup_id,
            "items": [{"ingredient_id": flour["id"], "quantity_ordered": "5", "unit_cost": "2.40"}],
        },
    ).json()
    cancelled = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft_po['id']}/cancel",
        headers=headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_inventory_and_procurement_security_roles_and_isolation(client: TestClient) -> None:
    headers_a, rest_a, branch_a, branch_b, flour_a, _ = _setup_inventory_context(
        client, "sec-inv-a@example.com"
    )
    headers_b, rest_b, _, _, _, _ = _setup_inventory_context(client, "sec-inv-b@example.com")

    # Cross-restaurant reads & writes return 404
    for method, url, payload in (
        ("GET", f"/api/v1/restaurants/{rest_a}/inventory", None),
        ("GET", f"/api/v1/restaurants/{rest_a}/inventory/transactions", None),
        (
            "POST",
            f"/api/v1/restaurants/{rest_a}/inventory/adjustments",
            {"branch_id": branch_a["id"], "ingredient_id": flour_a["id"], "quantity_delta": "1"},
        ),
        ("GET", f"/api/v1/restaurants/{rest_a}/suppliers", None),
        ("POST", f"/api/v1/restaurants/{rest_a}/suppliers", {"name": "Intruder"}),
        ("GET", f"/api/v1/restaurants/{rest_a}/purchase-orders", None),
    ):
        resp = client.request(method, url, headers=headers_b, json=payload)
        assert resp.status_code == 404, f"{method} {url} returned {resp.status_code}"

    # Analyst has read-only access
    from app.db.models import RestaurantMembership
    from app.db.session import get_db
    from app.main import app

    analyst = client.post(
        "/api/v1/auth/register",
        json={"email": "inv-analyst@example.com", "password": "a-secure-test-password"},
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
        client.get(
            f"/api/v1/restaurants/{rest_a}/inventory", headers=analyst_headers
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/suppliers", headers=analyst_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/inventory/adjustments",
            headers=analyst_headers,
            json={
                "branch_id": branch_a["id"],
                "ingredient_id": flour_a["id"],
                "quantity_delta": "1",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/suppliers",
            headers=analyst_headers,
            json={"name": "Blocked"},
        ).status_code
        == 403
    )



def test_supplier_catalog_draft_edit_approval_audit_analytics_and_reorders(
    client: TestClient,
) -> None:
    headers, rest_id, branch_a, _, flour, sugar = _setup_inventory_context(
        client, "m13-owner@example.com"
    )
    headers_b, _, _, _, _, _ = _setup_inventory_context(client, "m13-other@example.com")

    sup_a = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers",
        headers=headers,
        json={"name": "Alpha Grain"},
    ).json()
    sup_b = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers",
        headers=headers,
        json={"name": "Beta Foods"},
    ).json()

    # Supplier catalog CRUD & multi-supplier comparison
    cat_a = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers/{sup_a['id']}/ingredients",
        headers=headers,
        json={
            "ingredient_id": flour["id"],
            "supplier_sku": "FL-100",
            "purchase_unit": "kg",
            "unit_price": "2.20",
            "min_order_quantity": "5",
            "lead_time_days": 2,
            "is_preferred": True,
        },
    )
    assert cat_a.status_code == 201
    assert Decimal(cat_a.json()["unit_price"]) == Decimal("2.2000")

    cat_b = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers/{sup_b['id']}/ingredients",
        headers=headers,
        json={
            "ingredient_id": flour["id"],
            "unit_price": "2.60",
            "min_order_quantity": "1",
            "lead_time_days": 1,
            "is_preferred": False,
        },
    )
    assert cat_b.status_code == 201

    compare = client.get(
        f"/api/v1/restaurants/{rest_id}/ingredients/{flour['id']}/suppliers",
        headers=headers,
    ).json()["items"]
    assert len(compare) == 2
    assert compare[0]["supplier_name"] == "Alpha Grain"
    assert compare[0]["is_preferred"] is True

    # Set reorder level of 20 kg Flour on branch_a (current stock is 0)
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/inventory/branches/{branch_a['id']}/ingredients/{flour['id']}/thresholds",
            headers=headers,
            json={"low_stock_threshold": "10", "reorder_level": "20"},
        ).status_code
        == 200
    )

    # Create draft PO, edit draft PO, approve, submit, and receive
    draft = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "supplier_id": sup_a["id"],
            "items": [
                {"ingredient_id": flour["id"], "quantity_ordered": "8", "unit_cost": "2.20"}
            ],
        },
    ).json()
    edited = client.patch(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}",
        headers=headers,
        json={
            "notes": "Urgent restock",
            "items": [
                {"ingredient_id": flour["id"], "quantity_ordered": "12", "unit_cost": "2.20"}
            ],
        },
    )
    assert edited.status_code == 200
    assert Decimal(edited.json()["total_ordered_cost"]) == Decimal("26.4000")

    approved = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}/approve",
        headers=headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    submitted = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"

    # Reorder suggestion subtracts 12 kg on-order from 20 kg reorder_level -> suggests 8 kg
    suggestions = client.get(
        f"/api/v1/restaurants/{rest_id}/procurement/reorder-suggestions",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    ).json()["items"]
    assert len(suggestions) == 1
    assert Decimal(suggestions[0]["on_order_quantity"]) == Decimal("12.0000")
    assert Decimal(suggestions[0]["suggested_quantity"]) == Decimal("8.0000")
    assert suggestions[0]["preferred_supplier_id"] == sup_a["id"]

    # Receive full 12 kg -> stock increases, receipts & audit populated
    po_item_id = submitted.json()["items"][0]["id"]
    received = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}/receive",
        headers=headers,
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "12"}]},
    )
    assert received.status_code == 200
    assert received.json()["status"] == "received"

    audit = client.get(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}/audit",
        headers=headers,
    ).json()["items"]
    assert [ev["action"] for ev in audit] == ["create", "update", "approve", "submit", "receive"]

    receipts = client.get(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{draft['id']}/receipts",
        headers=headers,
    ).json()["items"]
    assert len(receipts) == 1
    assert Decimal(receipts[0]["quantity_delta"]) == Decimal("12.0000")

    # Rejecting a draft PO
    reject_po = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "supplier_id": sup_b["id"],
            "items": [
                {"ingredient_id": sugar["id"], "quantity_ordered": "5", "unit_cost": "3.00"}
            ],
        },
    ).json()
    rejected = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{reject_po['id']}/reject",
        headers=headers,
        json={"reason": "Over budget"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["rejection_reason"] == "Over budget"

    # Procurement analytics excludes rejected PO and aggregates Alpha Grain
    analytics = client.get(
        f"/api/v1/restaurants/{rest_id}/procurement/analytics",
        headers=headers,
    ).json()
    assert analytics["total_po_count"] == 1
    assert analytics["received_po_count"] == 1
    assert Decimal(analytics["total_ordered_spend"]) == Decimal("26.4000")
    assert Decimal(analytics["total_received_spend"]) == Decimal("26.4000")

    # Cross-tenant isolation -> 404
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/procurement/analytics",
            headers=headers_b,
        ).status_code
        == 404
    )
