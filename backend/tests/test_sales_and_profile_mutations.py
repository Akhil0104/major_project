from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.dependencies import get_db
from app.db.models import RestaurantMembership, SaleLine
from app.main import app


def _register_and_create_restaurant(
    client: TestClient, email: str, name: str
) -> tuple[str, str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]
    rest = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return token, rest.json()["id"], user_id


def test_sales_edit_void_permissions_and_order_protection(client: TestClient) -> None:
    token_owner, rest_id, _ = _register_and_create_restaurant(
        client, "sales-owner@example.com", "Sales Bistro"
    )
    token_other, _, _ = _register_and_create_restaurant(
        client, "sales-other@example.com", "Other Bistro"
    )
    reg_analyst = client.post(
        "/api/v1/auth/register",
        json={"email": "sales-analyst@example.com", "password": "StrongPassword123!"},
    )
    token_analyst = reg_analyst.json()["access_token"]
    analyst_id = UUID(reg_analyst.json()["user"]["id"])

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    session.add(
        RestaurantMembership(
            user_id=analyst_id,
            restaurant_id=UUID(rest_id),
            role="analyst",
        )
    )
    session.commit()

    headers_owner = {"Authorization": f"Bearer {token_owner}"}
    headers_analyst = {"Authorization": f"Bearer {token_analyst}"}
    headers_other = {"Authorization": f"Bearer {token_other}"}

    created = client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers_owner,
        json={
            "business_date": "2026-12-10",
            "item_name": "Margherita Pizza",
            "quantity": "2",
            "unit_price": "15.00",
        },
    )
    assert created.status_code == 201
    sale_id = created.json()["id"]

    # Analyst cannot edit or void
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/sales/{sale_id}",
            headers=headers_analyst,
            json={"quantity": "5"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales/{sale_id}/void",
            headers=headers_analyst,
        ).status_code
        == 403
    )

    # Cross-tenant cannot access
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/sales/{sale_id}",
            headers=headers_other,
            json={"quantity": "5"},
        ).status_code
        == 404
    )

    # Invalid negative price / zero quantity rejected
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/sales/{sale_id}",
            headers=headers_owner,
            json={"quantity": "0", "unit_price": "-1"},
        ).status_code
        == 422
    )

    # Valid edit updates total_amount
    updated = client.patch(
        f"/api/v1/restaurants/{rest_id}/sales/{sale_id}",
        headers=headers_owner,
        json={"item_name": "Truffle Pizza", "quantity": "3", "unit_price": "16.00"},
    )
    assert updated.status_code == 200
    assert updated.json()["item_name"] == "Truffle Pizza"
    assert Decimal(updated.json()["total_amount"]) == Decimal("48.0000")

    # Void soft-deletes and excludes from list & summary while keeping DB record
    voided = client.post(
        f"/api/v1/restaurants/{rest_id}/sales/{sale_id}/void",
        headers=headers_owner,
        json={"reason": "Entered twice"},
    )
    assert voided.status_code == 200
    assert voided.json()["voided_at"] is not None
    assert voided.json()["void_reason"] == "Entered twice"

    listed = client.get(f"/api/v1/restaurants/{rest_id}/sales", headers=headers_owner)
    assert listed.status_code == 200
    assert listed.json()["items"] == []

    summary = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/summary",
        headers=headers_owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-15"},
    )
    assert Decimal(summary.json()["revenue"]) == Decimal("0")

    # Record still exists in PostgreSQL/SQLite for audit
    db_row = session.scalar(select(SaleLine).where(SaleLine.id == UUID(sale_id)))
    assert db_row is not None and db_row.voided_at is not None

    # Settled order line cannot be edited or voided directly
    order_sale = SaleLine(
        restaurant_id=UUID(rest_id),
        business_date=date(2026, 12, 10),
        item_name="Order Pasta",
        quantity=Decimal("1"),
        unit_price=Decimal("20"),
        total_amount=Decimal("20"),
        source="order",
    )
    session.add(order_sale)
    session.commit()
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_id}/sales/{order_sale.id}",
            headers=headers_owner,
            json={"quantity": "2"},
        ).status_code
        == 409
    )
    session_gen.close()


def test_profile_update_validation_and_security(client: TestClient) -> None:
    token, _, _ = _register_and_create_restaurant(
        client, "profile-user@example.com", "Profile Cafe"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Unauthenticated rejected
    assert client.patch("/api/v1/auth/me", json={"full_name": "Test"}).status_code == 401

    # Invalid short name / phone rejected
    assert (
        client.patch("/api/v1/auth/me", headers=headers, json={"full_name": "A"}).status_code
        == 422
    )
    assert (
        client.patch("/api/v1/auth/me", headers=headers, json={"phone": "123"}).status_code
        == 422
    )

    # Cannot escalate role or modify id/email_verified
    assert (
        client.patch(
            "/api/v1/auth/me",
            headers=headers,
            json={"role": "owner", "email_verified": True},
        ).status_code
        == 422
    )

    # Valid update persists and is returned by GET /auth/me
    updated = client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"full_name": "Akhil Salendra", "phone": "+91-9876543210"},
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Akhil Salendra"
    assert updated.json()["phone"] == "+91-9876543210"

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Akhil Salendra"
    assert me.json()["phone"] == "+91-9876543210"
