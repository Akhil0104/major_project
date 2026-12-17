from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123"},
    )
    assert resp.status_code == 201
    return resp.json()


def _headers(auth_body: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_body['access_token']}"}


def test_inventory_alerts_thresholds_dedup_escalation_replenish_and_rbac(
    client: TestClient,
) -> None:
    owner_auth = _register(client, "alert-owner@example.com")
    mgr_auth = _register(client, "alert-mgr@example.com")
    analyst_auth = _register(client, "alert-analyst@example.com")
    outsider_auth = _register(client, "alert-outsider@example.com")

    rest = client.post(
        "/api/v1/restaurants",
        headers=_headers(owner_auth),
        json={"name": "Alert Kitchen", "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    rest_id = rest.json()["id"]

    b1 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=_headers(owner_auth),
        json={"name": "Branch One", "timezone": "UTC"},
    )
    b2 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=_headers(owner_auth),
        json={"name": "Branch Two", "timezone": "UTC"},
    )
    b1_id = b1.json()["id"]
    b2_id = b2.json()["id"]

    # Assign Manager scoped to Branch One, and Analyst
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/memberships",
            headers=_headers(owner_auth),
            json={"email": "alert-mgr@example.com", "role": "manager", "branch_id": b1_id},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/memberships",
            headers=_headers(owner_auth),
            json={"email": "alert-analyst@example.com", "role": "analyst"},
        ).status_code
        == 201
    )

    ing = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        headers=_headers(owner_auth),
        json={"name": "Olive Oil", "unit": "l", "unit_cost": "10.00", "current_stock": "0.00"},
    )
    assert ing.status_code == 201
    ing_id = ing.json()["id"]

    def _adjust(branch_id: str, delta: str) -> None:
        r = client.post(
            f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
            headers=_headers(owner_auth),
            json={
                "branch_id": branch_id,
                "ingredient_id": ing_id,
                "movement_type": "adjustment",
                "quantity_delta": delta,
                "note": "test movement",
            },
        )
        assert r.status_code == 201

    # Start with 6 units in Branch One -> no alert
    _adjust(b1_id, "6")
    alerts_resp = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    )
    assert alerts_resp.status_code == 200
    assert alerts_resp.json()["open_count"] == 0

    # Drop to 5 units -> LOW_STOCK_WARNING
    _adjust(b1_id, "-1")
    alerts_resp = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    )
    body = alerts_resp.json()
    assert body["open_count"] == 1
    assert body["unread_count"] == 1
    assert body["items"][0]["alert_level"] == "LOW_STOCK_WARNING"
    assert body["items"][0]["severity"] == "warning"
    assert body["items"][0]["unit"] == "l"
    alert_id = body["items"][0]["id"]

    # Mark as read
    read_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts/{alert_id}/read",
        headers=_headers(mgr_auth),
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["is_read"] is True

    # Drop to 3 units -> still LOW_STOCK_WARNING, no duplicate alert created
    _adjust(b1_id, "-2")
    body = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    ).json()
    assert body["open_count"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["alert_level"] == "LOW_STOCK_WARNING"

    # Drop to 2 units -> escalates to CRITICAL_STOCK and resets unread
    _adjust(b1_id, "-1")
    body = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    ).json()
    assert body["open_count"] == 1
    assert body["unread_count"] == 1
    assert body["items"][0]["alert_level"] == "CRITICAL_STOCK"
    assert body["items"][0]["severity"] == "critical"

    # Drop to 0 units -> escalates to OUT_OF_STOCK
    _adjust(b1_id, "-2")
    body = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    ).json()
    assert body["open_count"] == 1
    assert body["items"][0]["alert_level"] == "OUT_OF_STOCK"

    # Branch Two low stock -> visible to Owner, NOT visible to Branch-One-scoped Manager
    _adjust(b2_id, "2")
    owner_all = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(owner_auth)
    ).json()
    mgr_only = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(mgr_auth)
    ).json()
    assert owner_all["open_count"] == 2
    assert mgr_only["open_count"] == 1
    assert mgr_only["items"][0]["branch_id"] == b1_id

    # Replenish Branch One above threshold (+10) -> resolves Branch One alert, preserves history
    _adjust(b1_id, "10")
    after_replenish = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(mgr_auth)
    ).json()
    assert after_replenish["open_count"] == 0
    assert after_replenish["items"][0]["status"] == "resolved"
    assert after_replenish["items"][0]["resolved_at"] is not None

    # Analyst gets 403 Forbidden; cross-tenant outsider gets 404
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(analyst_auth)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/inventory-alerts/{alert_id}/read",
            headers=_headers(analyst_auth),
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/inventory-alerts", headers=_headers(outsider_auth)
        ).status_code
        == 404
    )
