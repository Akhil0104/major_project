"""Integration tests for refresh sessions, 2FA recovery, GP/FoodCost/Waste, POs, and Copilot."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agents.copilot import build_deterministic_copilot_answer
from app.core.config import Settings
from app.db.models import User


def _register_and_create_restaurant(
    client: TestClient,
    email: str = "owner.ops@example.com",
    password: str = "StrongOpsPass!1234",
) -> tuple[dict[str, str], str, str]:
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    rest = client.post(
        "/api/v1/restaurants",
        json={"name": "Spice Garden Test", "timezone": "Asia/Kolkata", "currency": "INR"},
        headers=headers,
    )
    assert rest.status_code == 201
    rest_id = rest.json()["id"]
    br = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        json={"name": "Main Kitchen"},
        headers=headers,
    )
    assert br.status_code == 201
    return headers, rest_id, br.json()["id"]


def test_refresh_token_rotation_reuse_and_logout(client: TestClient) -> None:
    email = "refresh.user@example.com"
    password = "RefreshUser!Pass123"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    assert "bizmind_refresh_token" in client.cookies

    first_cookie = client.cookies["bizmind_refresh_token"]
    ref1 = client.post("/api/v1/auth/refresh")
    assert ref1.status_code == 200
    body1 = ref1.json()
    assert body1["access_token"]
    assert body1["user"]["email"] == email
    rotated_cookie = client.cookies["bizmind_refresh_token"]
    assert rotated_cookie != first_cookie

    # Reuse of revoked refresh token must fail and revoke active sessions
    client.cookies.clear()
    reuse = client.post(
        "/api/v1/auth/refresh",
        cookies={"bizmind_refresh_token": first_cookie},
    )
    assert reuse.status_code == 401

    # Re-login and logout cleanly clears session
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert login.cookies.get("bizmind_refresh_token")
    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    after_logout = client.post("/api/v1/auth/refresh")
    assert after_logout.status_code == 401


def test_two_factor_recovery_codes_single_use_and_regenerate(
    client: TestClient,
) -> None:
    from pydantic import SecretStr

    from app.api.dependencies import get_db, get_settings

    email = "twofa.ops@example.com"
    password = "TwoFactorPass!1234"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert reg.json()["user"]["smtp_configured"] is False

    # Verify email flag directly in test DB
    override = client.app.dependency_overrides[get_db]  # type: ignore[attr-defined]
    gen = override()
    db_sess = next(gen)
    try:
        user = db_sess.query(User).filter(User.email == email).one()
        user.email_verified = True
        db_sess.commit()
    finally:
        next(gen, None)

    # Cannot enable 2SV while SMTP is unconfigured
    blocked = client.post("/api/v1/auth/two-factor/enable", headers=headers)
    assert blocked.status_code == 503

    # Configure SMTP in settings and enable 2SV
    prev_settings_override = client.app.dependency_overrides[get_settings]  # type: ignore[attr-defined]
    client.app.dependency_overrides[get_settings] = lambda: Settings(  # type: ignore[attr-defined]
        _env_file=None,
        jwt_secret=SecretStr("unit-test-signing-key-that-is-not-for-production"),
        smtp_host="smtp.test.local",
        smtp_from="no-reply@bizmind.local",
    )
    enabled = client.post("/api/v1/auth/two-factor/enable", headers=headers)
    assert enabled.status_code == 200
    data = enabled.json()
    assert data["two_factor_enabled"] is True
    assert data["smtp_configured"] is True
    codes = data["recovery_codes"]
    assert len(codes) == 8

    # Regenerate recovery codes invalidates the previous batch
    regen = client.post("/api/v1/auth/two-factor/recovery-codes", headers=headers)
    assert regen.status_code == 200
    new_codes = regen.json()["recovery_codes"]
    assert len(new_codes) == 8
    assert new_codes != codes

    with patch("app.services.auth_otp.deliver_email"):
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        challenge_token = login.json()["challenge_token"]

        # Verify login with backup recovery code
        ok = client.post(
            "/api/v1/auth/two-factor/verify",
            json={"challenge_token": challenge_token, "code": new_codes[0]},
        )
        assert ok.status_code == 200
        assert ok.json()["access_token"]

        # Same recovery code cannot be reused on next challenge
        login2 = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        ch2 = login2.json()["challenge_token"]
        reused = client.post(
            "/api/v1/auth/two-factor/verify",
            json={"challenge_token": ch2, "code": new_codes[0]},
        )
        assert reused.status_code == 401

        # Fresh code works
        ok2 = client.post(
            "/api/v1/auth/two-factor/verify",
            json={"challenge_token": ch2, "code": new_codes[1]},
        )
        assert ok2.status_code == 200

    # If SMTP is later unavailable, login with saved recovery codes still succeeds
    client.app.dependency_overrides[get_settings] = prev_settings_override  # type: ignore[attr-defined]
    login_no_smtp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login_no_smtp.status_code == 200
    assert login_no_smtp.json()["delivery_channel"] == "recovery_code_only"
    ok_no_smtp = client.post(
        "/api/v1/auth/two-factor/verify",
        json={"challenge_token": login_no_smtp.json()["challenge_token"], "code": new_codes[2]},
    )
    assert ok_no_smtp.status_code == 200
    assert ok_no_smtp.json()["access_token"]


def test_gp_food_cost_waste_category_po_lifecycle_and_copilot(client: TestClient) -> None:
    headers, rest_id, branch_id = _register_and_create_restaurant(client)

    # Create ingredient & recipe-linked menu item
    ing = client.post(
        f"/api/v1/restaurants/{rest_id}/ingredients",
        json={
            "name": "Basmati Rice",
            "unit": "kg",
            "unit_cost": "100.00",
            "current_stock": "20.00",
        },
        headers=headers,
    )
    assert ing.status_code == 201
    ing_id = ing.json()["id"]

    cat = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-categories",
        json={"name": "Biryani"},
        headers=headers,
    )
    assert cat.status_code == 201

    mi = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        json={
            "name": "Veg Biryani",
            "category_id": cat.json()["id"],
            "selling_price": "200.00",
            "recipe": [{"ingredient_id": ing_id, "quantity": "0.50"}],
        },
        headers=headers,
    )
    assert mi.status_code == 201

    # Seed initial branch stock and verify waste deducts once with category
    adj = client.post(
        f"/api/v1/restaurants/{rest_id}/inventory/adjustments",
        json={
            "branch_id": branch_id,
            "ingredient_id": ing_id,
            "quantity_delta": "15.00",
            "note": "Initial opening stock",
        },
        headers=headers,
    )
    assert adj.status_code == 201

    today = date.today()
    waste_res = client.post(
        f"/api/v1/restaurants/{rest_id}/waste",
        json={
            "business_date": today.isoformat(),
            "branch_id": branch_id,
            "ingredient_id": ing_id,
            "item_name": "Basmati Rice",
            "quantity": "1.00",
            "unit": "kg",
            "reason": "Sack torn",
            "waste_category": "damaged",
        },
        headers=headers,
    )
    assert waste_res.status_code == 201
    assert waste_res.json()["waste_category"] == "damaged"

    inv_after_waste = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        params={"branch_id": branch_id},
        headers=headers,
    )
    assert Decimal(inv_after_waste.json()["items"][0]["current_stock"]) == Decimal("14.0000")

    # Record sale of 10 Veg Biryani => Revenue 2000, COGS 500, GP 1500, Food Cost 25% (healthy)
    sale = client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        json={
            "business_date": today.isoformat(),
            "branch_id": branch_id,
            "item_name": "Veg Biryani",
            "quantity": "10",
            "unit_price": "200.00",
        },
        headers=headers,
    )
    assert sale.status_code == 201

    # Voided sale should NOT distort BI metrics or forecast
    voided_sale = client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        json={
            "business_date": today.isoformat(),
            "branch_id": branch_id,
            "item_name": "Veg Biryani",
            "quantity": "50",
            "unit_price": "200.00",
        },
        headers=headers,
    )
    assert voided_sale.status_code == 201
    void_res = client.post(
        f"/api/v1/restaurants/{rest_id}/sales/{voided_sale.json()['id']}/void",
        json={"reason": "Test entry error"},
        headers=headers,
    )
    assert void_res.status_code == 200

    bi = client.get(
        f"/api/v1/restaurants/{rest_id}/analytics/bi-dashboard",
        params={
            "start_date": (today - timedelta(days=7)).isoformat(),
            "end_date": today.isoformat(),
            "branch_id": branch_id,
        },
        headers=headers,
    )
    assert bi.status_code == 200
    kpis = bi.json()["kpis"]
    assert Decimal(kpis["total_revenue"]) == Decimal("2000.00")
    assert Decimal(kpis["cogs"]) == Decimal("500.00")
    assert Decimal(kpis["gross_profit"]) == Decimal("1500.00")
    assert Decimal(kpis["food_cost_percentage"]) == Decimal("25.00")
    assert kpis["food_cost_status"] == "healthy"
    assert Decimal(kpis["waste_percentage"]) == Decimal("5.00")
    assert bi.json()["waste_by_category"][0]["category"] == "damaged"

    # PO lifecycle: create -> request_approval -> approve -> submit -> partial/full receive -> pay
    sup = client.post(
        f"/api/v1/restaurants/{rest_id}/suppliers",
        json={"name": "Deccan Grain"},
        headers=headers,
    )
    assert sup.status_code == 201
    po = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        json={
            "branch_id": branch_id,
            "supplier_id": sup.json()["id"],
            "tax_amount": "50.00",
            "payment_status": "unpaid",
            "items": [
                {"ingredient_id": ing_id, "quantity_ordered": "10.00", "unit_cost": "100.00"}
            ],
        },
        headers=headers,
    )
    assert po.status_code == 201
    po_id = po.json()["id"]
    po_item_id = po.json()["items"][0]["id"]
    assert Decimal(po.json()["total_amount"]) == Decimal("1050.0000")

    req_app = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/request-approval",
        headers=headers,
    )
    assert req_app.status_code == 200
    assert req_app.json()["status"] == "pending_approval"

    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/approve", headers=headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/submit", headers=headers
        ).status_code
        == 200
    )

    # Receive 6 kg now, 4 kg later
    r1 = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "6.00"}]},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "partially_received"

    r2 = client.post(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}/receive",
        json={"items": [{"purchase_order_item_id": po_item_id, "quantity_received": "4.00"}]},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "received"

    paid = client.patch(
        f"/api/v1/restaurants/{rest_id}/purchase-orders/{po_id}",
        json={"payment_status": "paid"},
        headers=headers,
    )
    assert paid.status_code == 200
    assert paid.json()["payment_status"] == "paid"

    inv_after_po = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        params={"branch_id": branch_id},
        headers=headers,
    )
    assert Decimal(inv_after_po.json()["items"][0]["current_stock"]) == Decimal("24.0000")

    # Verify expense was recorded from PO receipts
    exp_list = client.get(f"/api/v1/restaurants/{rest_id}/expenses", headers=headers)
    assert exp_list.status_code == 200
    assert any(e["category"] == "Ingredients & Procurement" for e in exp_list.json()["items"])

    # Verify deterministic copilot uses GP, food cost %, waste category, and procurement evidence
    from app.api.dependencies import get_db

    override = client.app.dependency_overrides[get_db]  # type: ignore[attr-defined]
    gen = override()
    db_sess = next(gen)
    try:
        from uuid import UUID

        det = build_deterministic_copilot_answer(
            db_sess,
            UUID(rest_id),
            "What is my gross profit, food cost %, food waste %, and supplier purchase spend?",
            today - timedelta(days=7),
            today,
        )
        ans = det["answer"]
        assert "1500.00" in ans
        assert "25.00%" in ans
        assert "damaged" in ans
        assert "Deccan Grain" in ans
    finally:
        next(gen, None)
        _ = Settings  # keep symbol lint clean


def test_supplier_list_serializes_reserved_local_email_without_500(client: TestClient) -> None:
    from uuid import UUID

    from app.api.dependencies import get_db
    from app.db.models import Supplier

    headers, rest_id, _branch_id = _register_and_create_restaurant(
        client, email="supplier.local@example.com"
    )
    override = client.app.dependency_overrides[get_db]  # type: ignore[attr-defined]
    gen = override()
    db_sess = next(gen)
    try:
        db_sess.add(
            Supplier(
                restaurant_id=UUID(rest_id),
                name="Deccan Spice Co",
                email="orders@deccanspice.local",
                is_active=True,
            )
        )
        db_sess.commit()
    finally:
        next(gen, None)

    res = client.get(f"/api/v1/restaurants/{rest_id}/suppliers", headers=headers)
    assert res.status_code == 200
    assert res.json()["items"][0]["email"] == "orders@deccanspice.local"


def test_rag_faq_retriever_respects_roles_and_returns_actions(client: TestClient) -> None:
    from app.agents.rag import retrieve_faq_context

    owner_rag = retrieve_faq_context(
        "How do I manage user roles and settings?", role="owner"
    )
    owner_paths = {a["path"] for a in owner_rag["recommended_actions"]}
    assert "/users" in owner_paths or "/settings" in owner_paths

    analyst_rag = retrieve_faq_context(
        "How do I manage user roles, settings, and sales imports?", role="analyst"
    )
    analyst_paths = {a["path"] for a in analyst_rag["recommended_actions"]}
    assert "/users" not in analyst_paths
    assert "/settings" not in analyst_paths
    assert "/data" not in analyst_paths

    headers, rest_id, _ = _register_and_create_restaurant(
        client, email="rag.copilot@example.com"
    )
    insights_res = client.post(
        f"/api/v1/restaurants/{rest_id}/copilot/insights",
        json={
            "question": "Which ingredients are running low and where do I view alerts?",
            "start_date": (date.today() - timedelta(days=7)).isoformat(),
            "end_date": date.today().isoformat(),
            "current_page": "Dashboard",
        },
        headers=headers,
    )
    assert insights_res.status_code == 200
    body = insights_res.json()
    assert body["faq_sources"]
    assert any(a["path"] in {"/inventory", "/notifications"} for a in body["actions"])
