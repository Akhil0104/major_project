import csv
import os
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.db.models import SaleLine
from app.db.session import get_db
from app.main import app


def _parse_csv_rows(csv_text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(csv_text)))


def _register_and_create_restaurant(
    client: TestClient, email: str, restaurant_name: str
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    rest = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": restaurant_name, "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return headers, rest.json()["id"]


def test_end_to_end_orders_sales_analytics_and_branch_filtered_csv_export(
    client: TestClient,
) -> None:
    headers, rest_id = _register_and_create_restaurant(
        client, "e2e-orders-sales@example.com", "Harbor Kitchen"
    )

    branch_north = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "North", "timezone": "UTC"},
    ).json()
    branch_south = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "South", "timezone": "UTC"},
    ).json()

    mains = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-categories",
        headers=headers,
        json={"name": "Mains"},
    ).json()
    pasta = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Pasta", "selling_price": "15.00", "category_id": mains["id"]},
    ).json()
    salad = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Salad", "selling_price": "8.00", "category_id": mains["id"]},
    ).json()
    client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Unused Soup", "selling_price": "6.00", "category_id": mains["id"]},
    )

    customer = client.post(
        f"/api/v1/restaurants/{rest_id}/customers",
        headers=headers,
        json={"name": "Jordan Lee", "email": "jordan@example.com"},
    )
    assert customer.status_code == 201
    customer_id = customer.json()["id"]

    # Duplicate customer email in same restaurant returns 409
    dup_customer = client.post(
        f"/api/v1/restaurants/{rest_id}/customers",
        headers=headers,
        json={"name": "Jordan Duplicate", "email": "JORDAN@example.com"},
    )
    assert dup_customer.status_code == 409

    # Customer listing returns created customer
    customers_list = client.get(
        f"/api/v1/restaurants/{rest_id}/customers", headers=headers
    )
    assert customers_list.status_code == 200
    assert [c["id"] for c in customers_list.json()["items"]] == [customer_id]

    target_date = date(2026, 12, 10)
    out_of_range_date = date(2026, 11, 20)

    # 1. Create open order on North, update header via PATCH, add & remove item, then complete
    created_order = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_north["id"],
            "order_number": "ORD-TEMP",
            "source": "pos",
            "business_date": target_date.isoformat(),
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
    assert created_order.status_code == 201
    order_id = created_order.json()["id"]

    patched_order = client.patch(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}",
        headers=headers,
        json={"customer_id": customer_id, "order_number": "ORD-100"},
    )
    assert patched_order.status_code == 200
    assert patched_order.json()["customer_id"] == customer_id
    assert patched_order.json()["customer_name"] == "Jordan Lee"
    assert patched_order.json()["order_number"] == "ORD-100"

    with_salad = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}/items",
        headers=headers,
        json={"menu_item_id": salad["id"], "quantity": "1"},
    )
    assert with_salad.status_code == 201
    salad_line_id = next(
        line["id"] for line in with_salad.json()["items"] if line["menu_item_id"] == salad["id"]
    )
    removed_salad = client.delete(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}/items/{salad_line_id}",
        headers=headers,
    )
    assert removed_salad.status_code == 200
    assert len(removed_salad.json()["items"]) == 1

    completed = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{order_id}/complete",
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    # Duplicate completion returns 409 and does not duplicate SaleLine
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/orders/{order_id}/complete",
            headers=headers,
        ).status_code
        == 409
    )

    # 2. Cancelled order on South emits 0 sales
    cancelled_order = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_south["id"],
            "order_number": "ORD-CANCEL",
            "source": "online",
            "business_date": target_date.isoformat(),
            "items": [{"menu_item_id": salad["id"], "quantity": "3"}],
        },
    ).json()
    cancel_resp = client.post(
        f"/api/v1/restaurants/{rest_id}/orders/{cancelled_order['id']}/cancel",
        headers=headers,
        json={"reason": "Customer changed mind"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    # 3. Manual sale on South ($10), CSV import on North ($8), unassigned CSV ($5)
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales",
            headers=headers,
            json={
                "branch_id": branch_south["id"],
                "business_date": target_date.isoformat(),
                "item_name": "Iced Tea",
                "quantity": "2",
                "unit_price": "5.00",
            },
        ).status_code
        == 201
    )

    north_csv = (
        f"business_date,item_name,quantity,unit_price\n{target_date.isoformat()},Salad,1,8.00\n"
    ).encode()
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales/imports",
            headers=headers,
            params={"branch_id": branch_north["id"]},
            files={"file": ("north.csv", north_csv, "text/csv")},
        ).status_code
        == 201
    )

    unassigned_csv = (
        f"business_date,item_name,quantity,unit_price\n"
        f"{target_date.isoformat()},Legacy Cookie,1,5.00\n"
        f"{out_of_range_date.isoformat()},Old Cookie,1,99.00\n"
    ).encode()
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales/imports",
            headers=headers,
            files={"file": ("legacy.csv", unassigned_csv, "text/csv")},
        ).status_code
        == 201
    )

    # Reconciliation across summary, analytics, and orders/summary for Dec 10..10
    # North: $28.00 (order net) + $8.00 (import) = $36.00
    # South: $10.00 (manual)
    # Unassigned: $5.00 (import); out-of-range $99.00 excluded
    # Total in range: $51.00 across 4 sales lines
    date_params = {
        "start_date": target_date.isoformat(),
        "end_date": target_date.isoformat(),
    }
    all_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/summary",
        headers=headers,
        params=date_params,
    ).json()
    all_analytics = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={**date_params, "item_limit": 2},
    ).json()
    assert Decimal(all_summary["revenue"]) == Decimal("51.0000")
    assert Decimal(all_analytics["total_revenue"]) == Decimal("51.0000")
    assert all_analytics["total_sales_line_count"] == 4
    assert all_analytics["completed_orders"] == 1
    assert Decimal(all_analytics["completed_revenue"]) == Decimal("29.5000")
    assert len(all_analytics["top_items"]) == 2
    assert len(all_analytics["low_items"]) == 2
    assert [b["branch_name"] for b in all_analytics["branch_comparison"]] == [
        "North",
        "South",
        "Unassigned / Historical",
    ]

    # Branch-filtered analytics & CSV export for North only ($36.00)
    north_analytics = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={**date_params, "branch_id": branch_north["id"]},
    ).json()
    assert Decimal(north_analytics["total_revenue"]) == Decimal("36.0000")
    assert [b["branch_name"] for b in north_analytics["branch_comparison"]] == ["North"]

    # Side-by-side reconciliation with orders/summary, GET /sales, and South-only analytics
    orders_summary = client.get(
        f"/api/v1/restaurants/{rest_id}/orders/summary",
        headers=headers,
        params=date_params,
    ).json()
    assert orders_summary["completed_orders"] == 1
    assert orders_summary["cancelled_orders"] == 1
    assert Decimal(orders_summary["net_revenue"]) == Decimal("28.0000")
    assert Decimal(orders_summary["completed_revenue"]) == Decimal("29.5000")

    north_sales_lines = client.get(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        params={**date_params, "branch_id": branch_north["id"]},
    ).json()["items"]
    assert len(north_sales_lines) == 2
    assert sum((Decimal(r["total_amount"]) for r in north_sales_lines), Decimal("0")) == Decimal(
        "36.0000"
    )

    south_analytics = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={**date_params, "branch_id": branch_south["id"]},
    ).json()
    assert Decimal(south_analytics["total_revenue"]) == Decimal("10.0000")
    assert [b["branch_name"] for b in south_analytics["branch_comparison"]] == ["South"]

    # Parse and verify all 5 report types under North branch filter
    north_export_lines = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={**date_params, "report_type": "sales_lines", "branch_id": branch_north["id"]},
    )
    assert north_export_lines.status_code == 200
    line_rows = _parse_csv_rows(north_export_lines.text)
    assert len(line_rows) == 2
    assert {r["item_name"] for r in line_rows} == {"Pasta", "Salad"}
    assert all(r["branch_name"] == "North" for r in line_rows)
    assert sum((Decimal(r["total_amount"]) for r in line_rows), Decimal("0")) == Decimal("36.0000")

    north_export_branches = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={
            **date_params,
            "report_type": "branch_comparison",
            "branch_id": branch_north["id"],
        },
    )
    assert north_export_branches.status_code == 200
    branch_rows = _parse_csv_rows(north_export_branches.text)
    assert len(branch_rows) == 1
    assert branch_rows[0]["branch_name"] == "North"
    assert Decimal(branch_rows[0]["revenue"]) == Decimal("36.0000")

    north_export_daily = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={
            **date_params,
            "report_type": "daily_summary",
            "branch_id": branch_north["id"],
        },
    )
    assert north_export_daily.status_code == 200
    daily_rows = _parse_csv_rows(north_export_daily.text)
    assert len(daily_rows) == 1
    assert Decimal(daily_rows[0]["revenue"]) == Decimal("36.0000")
    assert int(daily_rows[0]["completed_orders"]) == 1

    north_export_items = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={
            **date_params,
            "report_type": "item_performance",
            "branch_id": branch_north["id"],
        },
    )
    assert north_export_items.status_code == 200
    item_rows = _parse_csv_rows(north_export_items.text)
    assert {r["item_name"] for r in item_rows} == {"Pasta", "Salad"}
    assert sum((Decimal(r["revenue"]) for r in item_rows), Decimal("0")) == Decimal("36.0000")

    north_export_cats = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={
            **date_params,
            "report_type": "category_performance",
            "branch_id": branch_north["id"],
        },
    )
    assert north_export_cats.status_code == 200
    cat_rows = _parse_csv_rows(north_export_cats.text)
    assert len(cat_rows) == 1
    assert cat_rows[0]["category_name"] == "Mains"
    assert Decimal(cat_rows[0]["revenue"]) == Decimal("36.0000")

    # Unfiltered sales_lines export includes Unassigned label for historical line
    all_export_lines = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={**date_params, "report_type": "sales_lines"},
    )
    assert all_export_lines.status_code == 200
    assert "Legacy Cookie" in all_export_lines.text
    assert "Unassigned" in all_export_lines.text
    assert "Old Cookie" not in all_export_lines.text


def test_orders_and_sales_validation_price_manipulation_and_cross_tenant_isolation(
    client: TestClient,
) -> None:
    headers_a, rest_a = _register_and_create_restaurant(
        client, "iso-a@example.com", "Tenant Alpha"
    )
    headers_b, rest_b = _register_and_create_restaurant(
        client, "iso-b@example.com", "Tenant Beta"
    )
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    branch_a = client.post(
        f"/api/v1/restaurants/{rest_a}/branches",
        headers=headers_a,
        json={"name": "Alpha Main", "timezone": "UTC"},
    ).json()
    inactive_branch = client.post(
        f"/api/v1/restaurants/{rest_a}/branches",
        headers=headers_a,
        json={"name": "Alpha Closed", "timezone": "UTC"},
    ).json()
    client.patch(
        f"/api/v1/restaurants/{rest_a}/branches/{inactive_branch['id']}",
        headers=headers_a,
        json={"is_active": False},
    )

    pasta_a = client.post(
        f"/api/v1/restaurants/{rest_a}/menu-items",
        headers=headers_a,
        json={"name": "Alpha Pasta", "selling_price": "14.00"},
    ).json()
    customer_b = client.post(
        f"/api/v1/restaurants/{rest_b}/customers",
        headers=headers_b,
        json={"name": "Beta Customer"},
    ).json()

    # Inactive branch rejected on POST /orders
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": inactive_branch["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
            },
        ).status_code
        == 422
    )

    # Non-existent random menu_item_id rejected with 422
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": branch_a["id"],
                "business_date": today,
                "items": [{"menu_item_id": str(uuid4()), "quantity": "1"}],
            },
        ).status_code
        == 422
    )

    # Cross-restaurant customer_id rejected with 422
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": branch_a["id"],
                "customer_id": customer_b["id"],
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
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
    line_a_id = order_a["items"][0]["id"]

    # Price manipulation rejected on POST /items and PATCH /items/{id}
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/items",
            headers=headers_a,
            json={"menu_item_id": pasta_a["id"], "quantity": "1", "unit_price": "0.01"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/items/{line_a_id}",
            headers=headers_a,
            json={"unit_price": "0.01"},
        ).status_code
        == 422
    )

    # Cross-restaurant customer_id rejected on PATCH /orders/{id}
    assert (
        client.patch(
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}",
            headers=headers_a,
            json={"customer_id": customer_b["id"]},
        ).status_code
        == 422
    )

    # Cross-restaurant isolation across customer, order item, lifecycle, and sales endpoints -> 404
    for method, url, payload in (
        ("GET", f"/api/v1/restaurants/{rest_a}/customers", None),
        ("POST", f"/api/v1/restaurants/{rest_a}/customers", {"name": "Intruder"}),
        ("PATCH", f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}", {"order_number": "X"}),
        (
            "POST",
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/items",
            {"menu_item_id": pasta_a["id"], "quantity": "1"},
        ),
        (
            "PATCH",
            f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/items/{line_a_id}",
            {"quantity": "2"},
        ),
        ("DELETE", f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/items/{line_a_id}", None),
        ("POST", f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/complete", None),
        ("POST", f"/api/v1/restaurants/{rest_a}/orders/{order_a['id']}/cancel", None),
        ("GET", f"/api/v1/restaurants/{rest_a}/sales", None),
        (
            "POST",
            f"/api/v1/restaurants/{rest_a}/sales",
            {"business_date": today, "item_name": "X", "quantity": "1", "unit_price": "5"},
        ),
    ):
        resp = client.request(method, url, headers=headers_b, json=payload)
        assert resp.status_code == 404, f"{method} {url} returned {resp.status_code}"

    # Analytics & export validation (start_date > end_date, invalid granularity / report_type)
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/analytics",
            headers=headers_a,
            params={"start_date": tomorrow, "end_date": today},
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/reports/export",
            headers=headers_a,
            params={"start_date": tomorrow, "end_date": today},
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/analytics",
            headers=headers_a,
            params={"start_date": today, "end_date": today, "granularity": "hourly"},
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/reports/export",
            headers=headers_a,
            params={"start_date": today, "end_date": today, "report_type": "unknown"},
        ).status_code
        == 422
    )

    # Non-existent branch_id returns 404 across orders, analytics, and export
    missing_branch_id = str(uuid4())
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_a}/orders",
            headers=headers_a,
            json={
                "branch_id": missing_branch_id,
                "business_date": today,
                "items": [{"menu_item_id": pasta_a["id"], "quantity": "1"}],
            },
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/analytics",
            headers=headers_a,
            params={"start_date": today, "end_date": today, "branch_id": missing_branch_id},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/sales/reports/export",
            headers=headers_a,
            params={"start_date": today, "end_date": today, "branch_id": missing_branch_id},
        ).status_code
        == 404
    )


TEST_DATABASE_URL = os.environ.get("BIZMIND_TEST_DATABASE_URL")


@pytest.mark.postgres
@pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set BIZMIND_TEST_DATABASE_URL to run PostgreSQL order/sales integration tests.",
)
def test_postgresql_order_completion_locking_and_unique_sale_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert TEST_DATABASE_URL is not None
    base_url = make_url(TEST_DATABASE_URL)
    schema = f"bizmind_orders_int_{uuid4().hex}"
    admin_engine = create_engine(base_url)
    pg_engine = None
    try:
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))

        schema_url = base_url.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", schema_url.render_as_string(hide_password=False))
        get_settings.cache_clear()

        alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        command.upgrade(alembic_cfg, "head")

        pg_engine = create_engine(schema_url)
        pg_session_factory = sessionmaker(bind=pg_engine, expire_on_commit=False)

        def override_get_db():
            with pg_session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_settings] = lambda: Settings(
            _env_file=None,
            database_url=schema_url.render_as_string(hide_password=False),
            jwt_secret="unit-test-signing-key-that-is-not-for-production",
        )
        with TestClient(app) as pg_client:
            headers, rest_id = _register_and_create_restaurant(
                pg_client, "pg-orders@example.com", "PG Bistro"
            )
            branch = pg_client.post(
                f"/api/v1/restaurants/{rest_id}/branches",
                headers=headers,
                json={"name": "PG Main", "timezone": "UTC"},
            ).json()
            item = pg_client.post(
                f"/api/v1/restaurants/{rest_id}/menu-items",
                headers=headers,
                json={"name": "PG Steak", "selling_price": "22.00"},
            ).json()
            order = pg_client.post(
                f"/api/v1/restaurants/{rest_id}/orders",
                headers=headers,
                json={
                    "branch_id": branch["id"],
                    "business_date": date.today().isoformat(),
                    "items": [{"menu_item_id": item["id"], "quantity": "1"}],
                },
            ).json()

            first = pg_client.post(
                f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete",
                headers=headers,
            )
            assert first.status_code == 200
            second = pg_client.post(
                f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete",
                headers=headers,
            )
            assert second.status_code == 409

            with pg_session_factory() as check_session:
                lines = list(
                    check_session.scalars(
                        select(SaleLine).where(SaleLine.order_item_id == order["items"][0]["id"])
                    ).all()
                )
                assert len(lines) == 1
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        if pg_engine is not None:
            pg_engine.dispose()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()
