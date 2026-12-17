from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_db
from app.db.models import SaleLine, TrainingInventoryDaily, TrainingSalesDaily
from app.main import app


def _register_and_create_restaurant(
    client: TestClient, email: str, restaurant_name: str
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    rest = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": restaurant_name, "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return token, rest.json()["id"]


def _create_source(
    client: TestClient,
    token: str,
    restaurant_id: str,
    *,
    source_name: str = "Main CSV Upload",
    source_type: str = "csv_upload",
    is_synthetic: bool = False,
) -> str:
    resp = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/sources",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "source_name": source_name,
            "source_type": source_type,
            "description": "Test ingestion source",
            "configuration_metadata": {"format": "standard"},
            "is_synthetic": is_synthetic,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _make_xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        assert ws is not None
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_valid_csv_sales_ingestion_lifecycle(client: TestClient) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ingest-csv@example.com", "CSV Bistro"
    )
    headers = {"Authorization": f"Bearer {token}"}
    source_id = _create_source(client, token, restaurant_id)

    csv_bytes = (
        b"sale_date,product,qty,rate,category\n"
        b"2026-12-01,Margherita Pizza,5,14.00,Mains\n"
        b"2026-12-02,Caesar Salad,3,9.50,Starters\n"
    )

    upload = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("sales_dec.csv", csv_bytes, "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    import_id = upload.json()["id"]
    assert upload.json()["status"] == "uploaded"

    preview = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/preview",
        headers=headers,
    )
    assert preview.status_code == 200
    assert preview.json()["total_rows"] == 2
    assert preview.json()["suggested_mapping"]["business_date"] == "sale_date"

    validate = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/validate",
        headers=headers,
    )
    assert validate.status_code == 200
    assert validate.json()["accepted_rows"] == 2
    assert validate.json()["rejected_rows"] == 0
    assert validate.json()["can_confirm"] is True

    # Confirm=false must be rejected
    bad_confirm = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/confirm",
        headers=headers,
        json={"confirm": False},
    )
    assert bad_confirm.status_code == 400

    confirm = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/confirm",
        headers=headers,
        json={"confirm": True},
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["status"] == "completed"
    assert confirm.json()["training_records_created"] == 2
    assert confirm.json()["operational_records_created"] == 2

    summary = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/training-datasets",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["sales_daily_count"] == 2
    assert summary.json()["synthetic_sales_count"] == 0


def test_valid_xlsx_inventory_with_sheet_selection_and_invalid_sheet(client: TestClient) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ingest-xlsx@example.com", "XLSX Kitchen"
    )
    headers = {"Authorization": f"Bearer {token}"}
    source_id = _create_source(
        client, token, restaurant_id, source_name="Excel Inv", source_type="excel_upload"
    )

    xlsx_bytes = _make_xlsx(
        {
            "Notes": [["info"], ["ignore"]],
            "Inventory": [
                ["business_date", "ingredient_name", "unit", "closing_quantity", "unit_cost"],
                ["2026-12-01", "Mozzarella", "kg", 12.5, 8.25],
            ],
        }
    )

    bad_sheet = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={
            "data_source_id": source_id,
            "dataset_type": "inventory",
            "selected_sheet": "MissingSheet",
        },
        files={
            "file": (
                "inv.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_sheet.status_code == 422
    assert "Inventory" in bad_sheet.json()["detail"]

    upload = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={
            "data_source_id": source_id,
            "dataset_type": "inventory",
            "selected_sheet": "Inventory",
        },
        files={
            "file": (
                "inv.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert upload.status_code == 201
    import_id = upload.json()["id"]

    client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/validate",
        headers=headers,
    )
    confirm = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{import_id}/confirm",
        headers=headers,
        json={"confirm": True},
    )
    assert confirm.status_code == 200
    assert confirm.json()["training_records_created"] == 1

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    inv_rows = session.scalars(select(TrainingInventoryDaily)).all()
    assert len(inv_rows) == 1
    assert inv_rows[0].ingredient_name == "Mozzarella"
    session_gen.close()


def test_validation_catches_missing_columns_bad_dates_bad_numbers_and_duplicates(
    client: TestClient,
) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ingest-errors@example.com", "Validation Grill"
    )
    headers = {"Authorization": f"Bearer {token}"}
    source_id = _create_source(client, token, restaurant_id)

    # Missing unit_price column
    missing_col_csv = b"business_date,item_name,quantity\n2026-12-01,Burger,2\n"
    up1 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("missing_col.csv", missing_col_csv, "text/csv")},
    )
    imp1 = up1.json()["id"]
    val1 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp1}/validate",
        headers=headers,
    )
    assert val1.status_code == 200
    assert val1.json()["can_confirm"] is False
    assert any(e["error_code"] == "MISSING_COLUMN" for e in val1.json()["errors"])

    # Bad date, negative number, duplicate row, plus 1 valid row
    mixed_csv = (
        b"business_date,item_name,quantity,unit_price\n"
        b"not-a-date,Burger,2,10.00\n"
        b"2026-12-01,Burger,-5,10.00\n"
        b"2026-12-01,Burger,2,10.00\n"
        b"2026-12-01,Burger,2,10.00\n"
    )
    up2 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("mixed.csv", mixed_csv, "text/csv")},
    )
    imp2 = up2.json()["id"]
    val2 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp2}/validate",
        headers=headers,
    )
    assert val2.status_code == 200
    assert val2.json()["accepted_rows"] == 1
    assert val2.json()["rejected_rows"] == 3
    codes = {e["error_code"] for e in val2.json()["errors"]}
    assert {"INVALID_DATE", "INVALID_NUMBER", "DUPLICATE_RECORD"}.issubset(codes)

    errors_resp = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp2}/errors",
        headers=headers,
    )
    assert errors_resp.status_code == 200
    assert len(errors_resp.json()) >= 3


def test_empty_file_large_file_and_duplicate_file_hash_rejected(client: TestClient) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ingest-limits@example.com", "Limits Cafe"
    )
    headers = {"Authorization": f"Bearer {token}"}
    source_id = _create_source(client, token, restaurant_id)

    empty = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty.status_code == 422

    too_large = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("huge.csv", b"a" * 10_000_001, "text/csv")},
    )
    assert too_large.status_code == 413

    valid_csv = b"business_date,item_name,quantity,unit_price\n2026-12-03,Latte,4,5.00\n"
    up1 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("latte.csv", valid_csv, "text/csv")},
    )
    imp1 = up1.json()["id"]
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp1}/validate",
        headers=headers,
    )
    assert (
        client.post(
            f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp1}/confirm",
            headers=headers,
            json={"confirm": True},
        ).status_code
        == 200
    )

    # Re-uploading and validating the exact same file flags is_duplicate_file
    up2 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("latte_copy.csv", valid_csv, "text/csv")},
    )
    imp2 = up2.json()["id"]
    val2 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp2}/validate",
        headers=headers,
    )
    assert val2.json()["is_duplicate_file"] is True
    assert val2.json()["can_confirm"] is False

    confirm2 = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp2}/confirm",
        headers=headers,
        json={"confirm": True},
    )
    assert confirm2.status_code == 409

    # Uncommitted duplicate import can be safely deleted, completed import cannot
    del_uncommitted = client.delete(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp2}",
        headers=headers,
    )
    assert del_uncommitted.status_code == 204
    del_completed = client.delete(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp1}",
        headers=headers,
    )
    assert del_completed.status_code == 409


def test_cross_restaurant_isolation_secret_rejection_and_synthetic_separation(
    client: TestClient,
) -> None:
    token_a, rest_a = _register_and_create_restaurant(
        client, "tenant-a@example.com", "Tenant A"
    )
    token_b, _ = _register_and_create_restaurant(client, "tenant-b@example.com", "Tenant B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Reject secret keys in source metadata
    secret_resp = client.post(
        f"/api/v1/restaurants/{rest_a}/ingestion/sources",
        headers=headers_a,
        json={
            "source_name": "Bad POS",
            "source_type": "external_pos_api",
            "configuration_metadata": {"api_key": "sk-secret"},
        },
    )
    assert secret_resp.status_code == 422

    # Synthetic source keeps records out of genuine SaleLine
    syn_source = _create_source(
        client,
        token_a,
        rest_a,
        source_name="Synthetic Demo",
        source_type="synthetic_demo",
        is_synthetic=True,
    )
    syn_csv = b"business_date,item_name,quantity,unit_price\n2026-12-04,Demo Dish,10,12.00\n"
    up = client.post(
        f"/api/v1/restaurants/{rest_a}/ingestion/imports/upload",
        headers=headers_a,
        data={"data_source_id": syn_source, "dataset_type": "sales"},
        files={"file": ("syn.csv", syn_csv, "text/csv")},
    )
    imp_id = up.json()["id"]

    # Tenant B cannot access Tenant A's import
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/ingestion/imports/{imp_id}",
            headers=headers_b,
        ).status_code
        == 404
    )

    client.post(
        f"/api/v1/restaurants/{rest_a}/ingestion/imports/{imp_id}/validate",
        headers=headers_a,
    )
    confirm = client.post(
        f"/api/v1/restaurants/{rest_a}/ingestion/imports/{imp_id}/confirm",
        headers=headers_a,
        json={"confirm": True},
    )
    assert confirm.status_code == 200
    assert confirm.json()["training_records_created"] == 1
    assert confirm.json()["operational_records_created"] == 0

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    assert session.scalars(select(SaleLine)).all() == []
    syn_rows = session.scalars(select(TrainingSalesDaily)).all()
    assert len(syn_rows) == 1
    assert syn_rows[0].is_synthetic is True
    session_gen.close()


def test_confirm_import_rolls_back_on_database_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ingest-rollback@example.com", "Rollback Diner"
    )
    headers = {"Authorization": f"Bearer {token}"}
    source_id = _create_source(client, token, restaurant_id)

    csv_bytes = b"business_date,item_name,quantity,unit_price\n2026-12-05,Tacos,3,8.00\n"
    up = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/upload",
        headers=headers,
        data={"data_source_id": source_id, "dataset_type": "sales"},
        files={"file": ("tacos.csv", csv_bytes, "text/csv")},
    )
    imp_id = up.json()["id"]
    client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp_id}/validate",
        headers=headers,
    )

    def fail_commit(_session):
        raise SQLAlchemyError("simulated db failure")

    monkeypatch.setattr("app.services.data_ingestion.commit_session", fail_commit)

    resp = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ingestion/imports/{imp_id}/confirm",
        headers=headers,
        json={"confirm": True},
    )
    assert resp.status_code == 503

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    assert session.scalars(select(TrainingSalesDaily)).all() == []
    assert session.scalars(select(SaleLine)).all() == []
    session_gen.close()
