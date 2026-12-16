from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import UUID

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook


def _make_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        assert ws is not None
        if first:
            ws.title = name
            first = False
        for row in rows:
            ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_templates_multi_sheet_preview_validation_commit_and_security(
    client: TestClient,
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "excel-owner@example.com", "password": "a-secure-test-password"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    other = client.post(
        "/api/v1/auth/register",
        json={"email": "excel-other@example.com", "password": "a-secure-test-password"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    rest_id = client.post(
        "/api/v1/restaurants",
        headers=headers,
        json={"name": "Excel Bistro", "timezone": "UTC", "currency": "USD"},
    ).json()["id"]
    branch = client.post(
        f"/api/v1/restaurants/{rest_id}/branches",
        headers=headers,
        json={"name": "Main", "timezone": "UTC"},
    ).json()

    # 1. Template download for all 5 dataset types
    for ds in ("sales", "inventory", "expenses", "purchases", "customers"):
        tpl = client.get(
            f"/api/v1/restaurants/{rest_id}/data-import/templates/{ds}",
            headers=headers,
        )
        assert tpl.status_code == 200
        wb = load_workbook(BytesIO(tpl.content))
        assert len(wb.sheetnames) == 1

    # 2. Invalid file extension rejected (422)
    bad = client.post(
        f"/api/v1/restaurants/{rest_id}/data-import/preview",
        headers=headers,
        files={"file": ("payload.exe", b"MZ...", "application/octet-stream")},
        data={"dataset_type": "sales"},
    )
    assert bad.status_code == 422

    # 3. Multi-sheet workbook preview with invalid row detection
    bad_xlsx = _make_xlsx_bytes(
        {
            "SalesSheet": [
                ["Date", "Product", "Qty", "Price"],
                ["2026-12-01", "Latte", 5, "4.50"],
                ["not-a-date", "Latte", -1, "4.50"],
            ],
            "ExpensesSheet": [
                ["expense_date", "category", "amount", "description"],
                ["2026-12-01", "Utilities", "120.00", "Power"],
            ],
        }
    )
    prev_bad = client.post(
        f"/api/v1/restaurants/{rest_id}/data-import/preview",
        headers=headers,
        files={
            "file": (
                "multi.xlsx",
                bad_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"dataset_type": "sales", "branch_id": branch["id"]},
    )
    assert prev_bad.status_code == 200
    body_bad = prev_bad.json()
    assert body_bad["sheets"] == ["SalesSheet", "ExpensesSheet"]
    assert body_bad["selected_sheet"] == "SalesSheet"
    assert body_bad["total_rows"] == 2
    assert body_bad["valid_rows"] == 1
    assert body_bad["rejected_rows"] == 1
    assert body_bad["can_import"] is False

    # 4. Valid multi-sheet workbook commits Sales, Expenses, Inventory, Purchases & Customers
    today = date.today().isoformat()
    good_xlsx = _make_xlsx_bytes(
        {
            "Sales": [
                ["Date", "Product", "Qty", "Price"],
                [today, "Latte", 10, "4.50"],
                [today, "Muffin", 4, "3.00"],
            ],
            "Inventory": [
                ["ingredient_name", "unit", "quantity_delta", "unit_cost"],
                ["Coffee Beans", "kg", 15, "12.00"],
            ],
            "Expenses": [
                ["expense_date", "category", "amount", "description"],
                [today, "Rent", "30.00", "=CMD()"],
            ],
            "Purchases": [
                ["supplier_name", "ingredient_name", "quantity_ordered", "unit_cost", "unit"],
                ["Bean Roasters", "Coffee Beans", 10, "11.00", "kg"],
            ],
            "Customers": [
                ["name", "email", "phone"],
                ["Jane Doe", "jane@example.com", "555-0100"],
            ],
        }
    )
    for ds, sheet in (
        ("sales", "Sales"),
        ("inventory", "Inventory"),
        ("expenses", "Expenses"),
        ("purchases", "Purchases"),
        ("customers", "Customers"),
    ):
        prev = client.post(
            f"/api/v1/restaurants/{rest_id}/data-import/preview",
            headers=headers,
            files={
                "file": (
                    "biz.xlsx",
                    good_xlsx,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"dataset_type": ds, "sheet_name": sheet, "branch_id": branch["id"]},
        )
        assert prev.status_code == 200
        assert prev.json()["can_import"] is True

        commit = client.post(
            f"/api/v1/restaurants/{rest_id}/data-import/commit",
            headers=headers,
            files={
                "file": (
                    "biz.xlsx",
                    good_xlsx,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"dataset_type": ds, "sheet_name": sheet, "branch_id": branch["id"]},
        )
        assert commit.status_code == 201, f"{ds}: {commit.text}"

    # Duplicate commit of same sheet blocked with 409
    dup_commit = client.post(
        f"/api/v1/restaurants/{rest_id}/data-import/commit",
        headers=headers,
        files={
            "file": (
                "biz.xlsx",
                good_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"dataset_type": "sales", "sheet_name": "Sales", "branch_id": branch["id"]},
    )
    assert dup_commit.status_code == 409

    # Verify inventory updated (15 kg) and purchases created as draft (not auto-received)
    inv = client.get(
        f"/api/v1/restaurants/{rest_id}/inventory",
        headers=headers,
        params={"branch_id": branch["id"]},
    ).json()
    assert Decimal(inv["items"][0]["current_stock"]) == Decimal("15.0000")
    pos = client.get(
        f"/api/v1/restaurants/{rest_id}/purchase-orders",
        headers=headers,
        params={"branch_id": branch["id"]},
    ).json()["items"]
    assert len(pos) == 1
    assert pos[0]["status"] == "draft"

    # 5. Structured PostgreSQL chart generation & AI report + formula-safe Excel export
    charts = client.get(
        f"/api/v1/restaurants/{rest_id}/analytics/charts",
        headers=headers,
        params={"start_date": today, "end_date": today, "branch_id": branch["id"]},
    )
    assert charts.status_code == 200
    chart_ids = {c["id"] for c in charts.json()["charts"]}
    assert {"sales-trend", "revenue-profit-summary", "expense-breakdown"} <= chart_ids

    report = client.post(
        f"/api/v1/restaurants/{rest_id}/analytics/ai-report",
        headers=headers,
        json={
            "question": "=SUM(1,2) Why did revenue change?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch["id"],
        },
    )
    assert report.status_code == 200
    assert report.json()["currency"] == "USD"
    assert len(report.json()["key_metrics"]) >= 5

    exported = client.post(
        f"/api/v1/restaurants/{rest_id}/analytics/ai-report/export",
        headers=headers,
        json={
            "question": "=SUM(1,2) Why did revenue change?",
            "start_date": today,
            "end_date": today,
            "branch_id": branch["id"],
        },
    )
    assert exported.status_code == 200
    wb_out = load_workbook(BytesIO(exported.content))
    assert "Executive Summary" in wb_out.sheetnames
    assert "Charts" in wb_out.sheetnames
    # Formula injection escaped with leading apostrophe
    assert wb_out["Executive Summary"]["B4"].value == "'=SUM(1,2) Why did revenue change?"

    # 6. Cross-tenant isolation (404) & Analyst write block (403)
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_id}/analytics/charts",
            headers=other_headers,
            params={"start_date": today, "end_date": today},
        ).status_code
        == 404
    )

    from app.db.models import RestaurantMembership
    from app.db.session import get_db
    from app.main import app

    analyst = client.post(
        "/api/v1/auth/register",
        json={"email": "excel-analyst@example.com", "password": "a-secure-test-password"},
    ).json()
    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    try:
        session.add(
            RestaurantMembership(
                user_id=UUID(analyst["user"]["id"]),
                restaurant_id=UUID(rest_id),
                role="analyst",
            )
        )
        session.commit()
    finally:
        session_gen.close()
    analyst_headers = {"Authorization": f"Bearer {analyst['access_token']}"}
    assert (
        client.post(
            f"/api/v1/restaurants/{rest_id}/data-import/commit",
            headers=analyst_headers,
            files={"file": ("biz.xlsx", good_xlsx)},
            data={"dataset_type": "sales", "branch_id": branch["id"]},
        ).status_code
        == 403
    )
