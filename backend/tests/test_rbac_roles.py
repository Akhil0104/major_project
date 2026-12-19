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


def test_rbac_three_roles_escalation_branch_scope_and_isolation(client: TestClient) -> None:
    owner_auth = _register(client, "rbac-owner@example.com")
    manager_auth = _register(client, "rbac-manager@example.com")
    analyst_auth = _register(client, "rbac-analyst@example.com")
    outsider_auth = _register(client, "rbac-outsider@example.com")

    # Newly registered users have no workspace memberships until authorized or creating one
    assert client.get("/api/v1/restaurants", headers=_headers(manager_auth)).json() == []

    # Owner creates a restaurant and two branches
    rest = client.post(
        "/api/v1/restaurants",
        headers=_headers(owner_auth),
        json={"name": "RBAC Bistro", "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    rest_id = rest.json()["id"]
    assert rest.json()["role"] == "owner"

    b1 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=_headers(owner_auth),
        json={"name": "Main Branch", "timezone": "UTC"},
    )
    b2 = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=_headers(owner_auth),
        json={"name": "Airport Branch", "timezone": "UTC"},
    )
    assert b1.status_code == 201
    assert b2.status_code == 201
    b1_id = b1.json()["id"]
    b2_id = b2.json()["id"]

    # Owner assigns Manager (scoped to Main Branch) and Analyst (all branches)
    assign_mgr = client.post(
        f"/api/v1/restaurants/{rest_id}/memberships",
        headers=_headers(owner_auth),
        json={"email": "rbac-manager@example.com", "role": "manager", "branch_id": b1_id},
    )
    assert assign_mgr.status_code == 201
    assert assign_mgr.json()["role"] == "manager"
    assert assign_mgr.json()["branch_id"] == b1_id

    assign_ana = client.post(
        f"/api/v1/restaurants/{rest_id}/memberships",
        headers=_headers(owner_auth),
        json={"email": "rbac-analyst@example.com", "role": "analyst"},
    )
    assert assign_ana.status_code == 201
    assert assign_ana.json()["role"] == "analyst"

    # Manager: sees only assigned restaurant & branch, cannot access owner-only settings/memberships
    mgr_rests = client.get("/api/v1/restaurants", headers=_headers(manager_auth))
    assert mgr_rests.status_code == 200
    assert len(mgr_rests.json()) == 1
    assert mgr_rests.json()[0]["role"] == "manager"
    assert mgr_rests.json()[0]["assigned_branch_id"] == b1_id

    mgr_branches = client.get(
        f"/api/v1/restaurants/{rest_id}/branches", headers=_headers(manager_auth)
    )
    assert mgr_branches.status_code == 200
    assert [item["id"] for item in mgr_branches.json()["items"]] == [b1_id]

    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/branches/{b2_id}", headers=_headers(manager_auth)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/branches",
            headers=_headers(manager_auth),
            json={"name": "Unauthorized Branch", "timezone": "UTC"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}",
            headers=_headers(manager_auth),
            json={"name": "Hijacked Name"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/memberships", headers=_headers(manager_auth)
        ).status_code
        == 403
    )
    # Manager cannot self-promote to owner
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/memberships/{manager_auth['user']['id']}",
            headers=_headers(manager_auth),
            json={"role": "owner"},
        ).status_code
        == 403
    )

    # Manager can record daily operations (e.g., sale)
    sale_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=_headers(manager_auth),
        json={
            "branch_id": b1_id,
            "business_date": "2026-12-01",
            "item_name": "Espresso",
            "quantity": 2,
            "unit_price": "4.50",
        },
    )
    assert sale_resp.status_code == 201

    # Analyst: can view analytics, sales, forecasts, radar; blocked from mutations & user admin
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/sales", headers=_headers(analyst_auth)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/analytics/bi-dashboard?start_date=2026-12-01&end_date=2026-12-01",
            headers=_headers(analyst_auth),
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/analytics/charts?start_date=2026-12-01&end_date=2026-12-01",
            headers=_headers(analyst_auth),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/forecast/demand",
            headers=_headers(analyst_auth),
            json={"horizon_days": 7, "method": "day_of_week"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/intelligence/radar"
            "?start_date=2026-12-01&end_date=2026-12-01",
            headers=_headers(analyst_auth),
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/intelligence/recommendations"
            "?start_date=2026-12-01&end_date=2026-12-01",
            headers=_headers(analyst_auth),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/copilot/insights",
            headers=_headers(analyst_auth),
            json={
                "question": "What is happening with sales?",
                "start_date": "2026-12-01",
                "end_date": "2026-12-01",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/analytics/ai-report",
            headers=_headers(analyst_auth),
            json={
                "question": "Summarize the current sales performance.",
                "start_date": "2026-12-01",
                "end_date": "2026-12-01",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales",
            headers=_headers(analyst_auth),
            json={
                "branch_id": b1_id,
                "business_date": "2026-12-01",
                "item_name": "Tea",
                "quantity": 1,
                "unit_price": "3.00",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/ingredients",
            headers=_headers(analyst_auth),
            json={"name": "Milk", "unit": "l", "unit_cost": "1.20", "current_stock": "10.00"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/memberships/{analyst_auth['user']['id']}",
            headers=_headers(analyst_auth),
            json={"role": "owner"},
        ).status_code
        == 403
    )

    # Cross-tenant outsider gets 404
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/memberships", headers=_headers(outsider_auth)
        ).status_code
        == 404
    )

    # Owner cannot demote the last owner
    last_owner_demote = client.patch(
        f"/api/v1/restaurants/{rest_id}/memberships/{owner_auth['user']['id']}",
        headers=_headers(owner_auth),
        json={"role": "manager"},
    )
    assert last_owner_demote.status_code == 409

    # Owner can update analyst to manager and remove membership
    promote = client.patch(
        f"/api/v1/restaurants/{rest_id}/memberships/{analyst_auth['user']['id']}",
        headers=_headers(owner_auth),
        json={"role": "manager"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "manager"

    removed = client.delete(
        f"/api/v1/restaurants/{rest_id}/memberships/{analyst_auth['user']['id']}",
        headers=_headers(owner_auth),
    )
    assert removed.status_code == 204
