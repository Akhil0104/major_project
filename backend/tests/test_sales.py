from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.sales import calculate_total


def create_restaurant(client: TestClient) -> tuple[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={"email": "sales-owner@example.com", "password": "a-secure-test-password"},
    ).json()
    token = registration["access_token"]
    response = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Test Restaurant", "timezone": "UTC", "currency": "USD"},
    )
    assert response.status_code == 201
    return token, response.json()["id"]


def test_csv_preview_import_and_database_backed_summary(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    business_date = date.today().isoformat()
    content = (
        "business_date,item_name,quantity,unit_price\n"
        f"{business_date},Latte,2,4.50\n"
        f"{business_date},Muffin,1,6.00\n"
    )
    files = {"file": ("sales.csv", content.encode(), "text/csv")}

    preview = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports/preview",
        headers=headers,
        files=files,
    )
    assert preview.status_code == 200
    assert preview.json() == {"valid": True, "row_count": 2, "issues": []}

    imported = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        files=files,
    )
    assert imported.status_code == 201
    assert imported.json()["row_count"] == 2

    summary = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/summary",
        headers=headers,
        params={"start_date": business_date, "end_date": business_date},
    )
    assert summary.status_code == 200
    assert Decimal(summary.json()["revenue"]) == Decimal("15.0000")
    assert Decimal(summary.json()["units_sold"]) == Decimal("3.0000")
    assert summary.json()["sales_line_count"] == 2
    assert summary.json()["latest_business_date"] == business_date


def test_invalid_csv_is_rejected_without_persisting_rows(client: TestClient) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    business_date = date.today().isoformat()
    files = {
        "file": (
            "sales.csv",
            (
                "business_date,item_name,quantity,unit_price\n"
                f"{business_date},Latte,-2,4.50\n"
            ).encode(),
            "text/csv",
        )
    }

    preview = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports/preview",
        headers=headers,
        files=files,
    )
    assert preview.status_code == 200
    assert preview.json()["valid"] is False

    imported = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        files=files,
    )
    assert imported.status_code == 422

    summary = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/summary",
        headers=headers,
        params={"start_date": business_date, "end_date": business_date},
    )
    assert summary.status_code == 200
    assert summary.json()["sales_line_count"] == 0
    assert Decimal(summary.json()["revenue"]) == Decimal("0")


def test_sales_summary_cannot_be_read_by_another_user(client: TestClient) -> None:
    _, restaurant_id = create_restaurant(client)
    outsider = client.post(
        "/api/v1/auth/register",
        json={"email": "outsider@example.com", "password": "a-secure-test-password"},
    ).json()

    response = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/summary",
        headers={"Authorization": f"Bearer {outsider['access_token']}"},
        params={"start_date": date.today().isoformat(), "end_date": date.today().isoformat()},
    )

    assert response.status_code == 404


def test_sales_total_uses_explicit_four_decimal_rounding() -> None:
    assert calculate_total(Decimal("1.2345"), Decimal("1.2345")) == Decimal("1.5240")


def test_branch_aware_sales_creation_listing_import_and_summary_filtering(
    client: TestClient,
) -> None:
    token, restaurant_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    today = date.today().isoformat()

    branch_a = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Downtown", "timezone": "UTC"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "Airport", "timezone": "UTC"},
    ).json()
    client.patch(
        f"/api/v1/restaurants/{restaurant_id}/branches/{branch_b['id']}",
        headers=headers,
        json={"is_active": False},
    )

    # Active branch sale succeeds and shows branch metadata
    sale_a = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "business_date": today,
            "branch_id": branch_a["id"],
            "item_name": "Espresso",
            "quantity": "3",
            "unit_price": "4.00",
        },
    )
    assert sale_a.status_code == 201
    assert sale_a.json()["branch_id"] == branch_a["id"]
    assert sale_a.json()["branch_name"] == "Downtown"

    # Unbranched legacy sale also works
    sale_legacy = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "business_date": today,
            "item_name": "Croissant",
            "quantity": "2",
            "unit_price": "5.00",
        },
    )
    assert sale_legacy.status_code == 201
    assert sale_legacy.json()["branch_id"] is None

    # Inactive branch rejected
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": today,
                "branch_id": branch_b["id"],
                "item_name": "Tea",
                "quantity": "1",
                "unit_price": "3.00",
            },
        ).status_code
        == 422
    )

    # Extra protected field rejected on SaleEntry
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/sales",
            headers=headers,
            json={
                "business_date": today,
                "restaurant_id": restaurant_id,
                "item_name": "Tea",
                "quantity": "1",
                "unit_price": "3.00",
            },
        ).status_code
        == 422
    )

    # Branch-scoped CSV import
    csv_bytes = (
        "business_date,item_name,quantity,unit_price\n"
        f"{today},Bagel,2,3.50\n"
    ).encode()
    imported = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        params={"branch_id": branch_a["id"]},
        files={"file": ("branch_sales.csv", csv_bytes, "text/csv")},
    )
    assert imported.status_code == 201

    # Restaurant-wide summary includes all 3 lines (12 + 10 + 7 = 29)
    all_summary = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/summary",
        headers=headers,
        params={"start_date": today, "end_date": today},
    )
    assert Decimal(all_summary.json()["revenue"]) == Decimal("29.0000")
    assert all_summary.json()["sales_line_count"] == 3

    # Branch A summary includes only Downtown lines (12 + 7 = 19)
    branch_summary = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/summary",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
    )
    assert Decimal(branch_summary.json()["revenue"]) == Decimal("19.0000")
    assert branch_summary.json()["sales_line_count"] == 2

    # Listing filtered by branch and search
    listed = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        params={"branch_id": branch_a["id"], "search": "bagel"},
    )
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["item_name"] == "Bagel"
    assert listed.json()["items"][0]["branch_name"] == "Downtown"

    # Cross-restaurant branch rejected cleanly
    other_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "other-branch@example.com", "password": "a-secure-test-password"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other_reg['access_token']}"}
    other_rest = client.post(
        "/api/v1/restaurants",
        headers=other_headers,
        json={"name": "Other Rest", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    assert (
        client.get(
            f"/api/v1/restaurants/{other_rest}/sales/summary",
            headers=other_headers,
            params={"start_date": today, "end_date": today, "branch_id": branch_a["id"]},
        ).status_code
        == 404
    )


def test_duplicate_csv_import_detection_and_import_batch_history(client: TestClient) -> None:
    register = client.post(
        "/api/v1/auth/register",
        json={"email": "sales-dup@example.com", "password": "a-secure-test-password"},
    )
    headers = {"Authorization": f"Bearer {register.json()['access_token']}"}
    restaurant_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Dup Bakery", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_a = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "North"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{restaurant_id}/branches",
        headers=headers,
        json={"name": "South"},
    ).json()

    today = date.today().isoformat()
    csv_bytes = (
        "business_date,item_name,quantity,unit_price\n"
        f"{today},Latte,3,4.50\n"
    ).encode()

    first = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        params={"branch_id": branch_a["id"]},
        files={"file": ("morning.csv", csv_bytes, "text/csv")},
    )
    assert first.status_code == 201

    preview_dup = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports/preview",
        headers=headers,
        params={"branch_id": branch_a["id"]},
        files={"file": ("morning.csv", csv_bytes, "text/csv")},
    )
    assert preview_dup.status_code == 200
    assert preview_dup.json()["valid"] is False
    assert preview_dup.json()["issues"][0]["row"] == 0

    import_dup = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        params={"branch_id": branch_a["id"]},
        files={"file": ("morning.csv", csv_bytes, "text/csv")},
    )
    assert import_dup.status_code == 409

    # Different branch scope allows importing the file
    other_branch = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        params={"branch_id": branch_b["id"]},
        files={"file": ("morning.csv", csv_bytes, "text/csv")},
    )
    assert other_branch.status_code == 201

    manual = client.post(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "business_date": today,
            "item_name": "Muffin",
            "quantity": "1",
            "unit_price": "3.25",
        },
    )
    assert manual.status_code == 201
    assert manual.json()["source"] == "manual"

    history = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
    )
    assert history.status_code == 200
    assert len(history.json()["items"]) == 2
    branch_only = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales/imports",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    )
    assert len(branch_only.json()["items"]) == 1
    assert branch_only.json()["items"][0]["branch_name"] == "North"
    assert len(branch_only.json()["items"][0]["file_sha256"]) == 64

    lines = client.get(
        f"/api/v1/restaurants/{restaurant_id}/sales",
        headers=headers,
        params={"branch_id": branch_a["id"]},
    ).json()["items"]
    assert {row["item_name"]: row["source"] for row in lines} == {
        "Latte": "import",
        "Muffin": "manual",
    }


def test_sales_analytics_granularities_branch_comparison_and_rankings(
    client: TestClient,
) -> None:
    register = client.post(
        "/api/v1/auth/register",
        json={"email": "analytics@example.com", "password": "a-secure-test-password"},
    )
    headers = {"Authorization": f"Bearer {register.json()['access_token']}"}
    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Metrics Diner", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch_a = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Flagship"},
    ).json()
    branch_b = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Express"},
    ).json()

    mains = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-categories",
        headers=headers,
        json={"name": "Mains"},
    ).json()
    burger = client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Burger", "selling_price": "12.00", "category_id": mains["id"]},
    ).json()
    client.post(
        f"/api/v1/restaurants/{rest_id}/menu-items",
        headers=headers,
        json={"name": "Soup of Day", "selling_price": "6.00", "category_id": mains["id"]},
    )

    # Previous period sale (Dec 1-7): $20
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "business_date": "2026-12-03",
            "item_name": "Burger",
            "quantity": "2",
            "unit_price": "10.00",
        },
    )

    # Current period (Dec 8-14):
    # 1. Completed POS order in Flagship on Dec 10 ($24 net, 2 Burgers)
    order = client.post(
        f"/api/v1/restaurants/{rest_id}/orders",
        headers=headers,
        json={
            "branch_id": branch_a["id"],
            "source": "pos",
            "business_date": "2026-12-10",
            "items": [{"menu_item_id": burger["id"], "quantity": "2", "tax_amount": "2.00"}],
        },
    ).json()
    client.post(f"/api/v1/restaurants/{rest_id}/orders/{order['id']}/complete", headers=headers)

    # 2. Manual Express sale on Dec 12 ($10)
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        json={
            "branch_id": branch_b["id"],
            "business_date": "2026-12-12",
            "item_name": "Iced Tea",
            "quantity": "2",
            "unit_price": "5.00",
        },
    )

    # 3. Historical unassigned CSV import on Dec 13 ($6)
    csv_bytes = (
        b"business_date,item_name,quantity,unit_price\n"
        b"2026-12-13,=PromoRoll,1,6.00\n"
    )
    client.post(
        f"/api/v1/restaurants/{rest_id}/sales/imports",
        headers=headers,
        files={"file": ("legacy.csv", csv_bytes, "text/csv")},
    )

    # Daily analytics across Dec 8-14
    resp = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={"start_date": "2026-12-08", "end_date": "2026-12-14", "granularity": "daily"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert Decimal(body["total_revenue"]) == Decimal("40.0000")
    assert Decimal(body["total_units_sold"]) == Decimal("5.0000")
    assert body["total_sales_line_count"] == 3
    assert body["completed_orders"] == 1
    assert Decimal(body["completed_revenue"]) == Decimal("26.0000")
    assert Decimal(body["average_order_value"]) == Decimal("26.0000")
    assert len(body["time_series"]) == 7

    # Growth vs Dec 1-7 ($20 -> $40 = +100.00%)
    assert body["comparison"]["previous_start_date"] == "2026-12-01"
    assert Decimal(body["comparison"]["previous_revenue"]) == Decimal("20.0000")
    assert Decimal(body["comparison"]["revenue_change_pct"]) == Decimal("100.00")

    # Source breakdown reconciles
    sources = {row["source"]: row for row in body["source_breakdown"]}
    assert Decimal(sources["order"]["revenue"]) == Decimal("24.0000")
    assert Decimal(sources["manual"]["revenue"]) == Decimal("10.0000")
    assert Decimal(sources["import"]["revenue"]) == Decimal("6.0000")

    # Branch comparison includes both branches + Unassigned / Historical
    branch_names = [row["branch_name"] for row in body["branch_comparison"]]
    assert branch_names == ["Flagship", "Express", "Unassigned / Historical"]
    assert Decimal(body["branch_comparison"][0]["revenue"]) == Decimal("24.0000")
    assert Decimal(body["branch_comparison"][2]["revenue"]) == Decimal("6.0000")

    # Top & low items (Soup of Day has 0 units so appears first in low_items)
    assert body["top_items"][0]["item_name"] == "Burger"
    assert body["low_items"][0]["item_name"] == "Soup of Day"
    assert Decimal(body["low_items"][0]["units_sold"]) == Decimal("0.0000")

    # Categories reconcile to $40.0000
    cat_map = {row["category_name"]: Decimal(row["revenue"]) for row in body["category_breakdown"]}
    assert cat_map == {"Mains": Decimal("24.0000"), "Unlinked / Other": Decimal("16.0000")}

    # Weekly & monthly buckets work (Dec 1-14 spans 3 ISO weeks: Dec 1-6, 7-13, 14)
    weekly = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={"start_date": "2026-12-01", "end_date": "2026-12-14", "granularity": "weekly"},
    )
    assert weekly.status_code == 200
    assert len(weekly.json()["time_series"]) == 3
    monthly = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={"start_date": "2026-12-01", "end_date": "2026-12-14", "granularity": "monthly"},
    )
    assert monthly.status_code == 200
    assert len(monthly.json()["time_series"]) == 1

    # Single-branch filter excludes other branches & Unassigned / Historical
    branch_only = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={
            "start_date": "2026-12-08",
            "end_date": "2026-12-14",
            "branch_id": branch_a["id"],
        },
    ).json()
    assert Decimal(branch_only["total_revenue"]) == Decimal("24.0000")
    assert [row["branch_name"] for row in branch_only["branch_comparison"]] == ["Flagship"]

    # CSV exports include formula-injection neutralization and download headers
    export_lines = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/reports/export",
        headers=headers,
        params={
            "report_type": "sales_lines",
            "start_date": "2026-12-08",
            "end_date": "2026-12-14",
        },
    )
    assert export_lines.status_code == 200
    assert export_lines.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=" in export_lines.headers["content-disposition"]
    assert "'=PromoRoll" in export_lines.text
    assert ",=PromoRoll," not in export_lines.text

    for rtype in ("daily_summary", "branch_comparison", "item_performance", "category_performance"):
        rep = client.get(
            f"/api/v1/restaurants/{rest_id}/sales/reports/export",
            headers=headers,
            params={
                "report_type": rtype,
                "start_date": "2026-12-08",
                "end_date": "2026-12-14",
            },
        )
        assert rep.status_code == 200
        assert len(rep.text.splitlines()) >= 2

    # Validation & cross-restaurant isolation
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/sales/analytics",
            headers=headers,
            params={"start_date": "2025-01-01", "end_date": "2026-12-31"},
        ).status_code
        == 422
    )
    outsider = client.post(
        "/api/v1/auth/register",
        json={"email": "outsider-analytics@example.com", "password": "a-secure-test-password"},
    ).json()
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/sales/analytics",
            headers=outsider_headers,
            params={"start_date": "2026-12-08", "end_date": "2026-12-14"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/sales/reports/export",
            headers=outsider_headers,
            params={
                "report_type": "daily_summary",
                "start_date": "2026-12-08",
                "end_date": "2026-12-14",
            },
        ).status_code
        == 404
    )


def test_sales_yearly_granularity_and_expanded_limit(client: TestClient) -> None:
    token, rest_id = create_restaurant(client)
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/sales",
            headers=headers,
            json={
                "business_date": "2026-11-15",
                "item_name": "Biryani",
                "quantity": "2",
                "unit_price": "250.00",
            },
        ).status_code
        == 201
    )

    sales_res = client.get(
        f"/api/v1/restaurants/{rest_id}/sales",
        headers=headers,
        params={"start_date": "2026-01-01", "end_date": "2026-12-31", "limit": 2000},
    )
    assert sales_res.status_code == 200
    assert len(sales_res.json()["items"]) == 1

    yearly_res = client.get(
        f"/api/v1/restaurants/{rest_id}/sales/analytics",
        headers=headers,
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "granularity": "yearly",
        },
    )
    assert yearly_res.status_code == 200
    series = yearly_res.json()["time_series"]
    assert len(series) == 1
    assert series[0]["label"] == "2026"
    assert Decimal(series[0]["revenue"]) == Decimal("500.0000")



