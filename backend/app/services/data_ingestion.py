import csv
import hashlib
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import (
    Customer,
    DatasetImport,
    DatasetImportError,
    DataSource,
    Expense,
    Ingredient,
    MenuItem,
    Restaurant,
    SaleLine,
    TrainingInventoryDaily,
    TrainingSalesDaily,
)
from app.db.session import commit_session
from app.schemas.ingestion import (
    DatasetConfirmResponse,
    DatasetImportResponse,
    DatasetPreviewResponse,
    DatasetValidateResponse,
    DataSourceCreate,
    DataSourceResponse,
    ImportErrorResponse,
    ImportFileType,
    IngestionDatasetType,
    TrainingDatasetSummaryResponse,
)
from app.services.branches import get_restaurant_branch_or_404
from app.services.data_sources import get_data_source_adapter

logger = logging.getLogger(__name__)

MAX_INGESTION_BYTES = 10_000_000
MAX_INGESTION_ROWS = 20_000

INGESTION_FIELD_SPECS: dict[IngestionDatasetType, tuple[list[str], list[str]]] = {
    "sales": (
        ["business_date", "item_name", "quantity", "unit_price"],
        ["category", "order_count", "discount_amount", "gross_revenue", "net_revenue"],
    ),
    "orders": (
        ["order_number", "business_date", "item_name", "quantity", "unit_price"],
        ["category", "discount_amount", "status"],
    ),
    "menu_items": (["name", "price"], ["category", "is_active"]),
    "inventory": (
        ["business_date", "ingredient_name", "unit", "closing_quantity"],
        [
            "opening_quantity",
            "received_quantity",
            "consumed_quantity",
            "wasted_quantity",
            "unit_cost",
        ],
    ),
    "ingredients": (["name", "unit", "unit_cost"], ["reorder_threshold"]),
    "procurement": (
        ["supplier_name", "ingredient_name", "quantity_ordered", "unit_cost"],
        ["unit", "notes"],
    ),
    "expenses": (["expense_date", "category", "amount"], ["description"]),
    "customer_activity": (
        ["pseudonymous_id", "activity_date"],
        ["visit_count", "total_spend"],
    ),
}

INGESTION_ALIASES: dict[str, set[str]] = {
    "business_date": {"business_date", "date", "sale_date", "order_date", "day"},
    "item_name": {"item_name", "item", "product", "product_name", "menu_item"},
    "quantity": {"quantity", "qty", "quantity_sold", "units", "count"},
    "unit_price": {"unit_price", "price", "rate"},
    "category": {"category", "item_category", "expense_category", "type"},
    "order_count": {"order_count", "orders", "num_orders"},
    "discount_amount": {"discount_amount", "discount", "discounts"},
    "gross_revenue": {"gross_revenue", "gross_sales", "gross"},
    "net_revenue": {"net_revenue", "net_sales", "net", "revenue"},
    "order_number": {"order_number", "order_id", "ticket_id"},
    "name": {"name", "item_name", "ingredient_name", "title"},
    "price": {"price", "unit_price", "selling_price"},
    "is_active": {"is_active", "active", "enabled"},
    "ingredient_name": {"ingredient_name", "ingredient", "material", "stock_item"},
    "unit": {"unit", "uom"},
    "opening_quantity": {"opening_quantity", "opening_qty", "opening_stock"},
    "received_quantity": {"received_quantity", "received_qty", "received"},
    "consumed_quantity": {"consumed_quantity", "consumed_qty", "used_quantity"},
    "wasted_quantity": {"wasted_quantity", "wasted_qty", "waste"},
    "closing_quantity": {"closing_quantity", "closing_qty", "closing_stock", "quantity"},
    "unit_cost": {"unit_cost", "cost", "cost_per_unit"},
    "reorder_threshold": {"reorder_threshold", "min_stock", "threshold"},
    "supplier_name": {"supplier_name", "supplier", "vendor"},
    "quantity_ordered": {"quantity_ordered", "qty_ordered", "quantity", "qty"},
    "notes": {"notes", "note", "memo"},
    "expense_date": {"expense_date", "date"},
    "amount": {"amount", "total", "cost"},
    "description": {"description", "desc", "details", "note"},
    "pseudonymous_id": {"pseudonymous_id", "customer_id", "anon_id", "guest_token"},
    "activity_date": {"activity_date", "date", "visit_date"},
    "visit_count": {"visit_count", "visits"},
    "total_spend": {"total_spend", "spend", "amount"},
}


def _normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _parse_date(raw: Any) -> date | None:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_decimal(raw: Any) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        return raw if raw.is_finite() else None
    if isinstance(raw, (int, float)):
        try:
            dec = Decimal(str(raw))
            return dec if dec.is_finite() else None
        except InvalidOperation:
            return None
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    try:
        dec = Decimal(text)
        return dec if dec.is_finite() else None
    except InvalidOperation:
        return None


def _infer_column_types(headers: list[str], rows: list[list[Any]]) -> dict[str, str]:
    inferred: dict[str, str] = {}
    sample = rows[:50]
    for idx, header in enumerate(headers):
        values = [r[idx] for r in sample if idx < len(r) and r[idx] not in (None, "")]
        if not values:
            inferred[header] = "string"
        elif all(_parse_date(v) is not None for v in values):
            inferred[header] = "date"
        elif all(_parse_decimal(v) is not None for v in values):
            inferred[header] = "number"
        else:
            inferred[header] = "string"
    return inferred


def _suggest_mapping(
    dataset_type: IngestionDatasetType,
    headers: list[str],
    override: dict[str, str] | None = None,
) -> dict[str, str]:
    required, optional = INGESTION_FIELD_SPECS[dataset_type]
    all_fields = required + optional
    normalized_headers = {_normalize_header(h): h for h in headers}
    mapping: dict[str, str] = {}
    for field in all_fields:
        if override and field in override and override[field] in headers:
            mapping[field] = override[field]
            continue
        aliases = INGESTION_ALIASES.get(field, {field})
        for norm, orig in normalized_headers.items():
            if norm in aliases:
                mapping[field] = orig
                break
    return mapping


def _json_safe_cell(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def _parse_uploaded_file(
    filename: str, content: bytes, selected_sheet: str | None = None
) -> tuple[ImportFileType, list[str], str, list[str], list[list[Any]]]:
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is empty.",
        )
    if len(content) > MAX_INGESTION_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file exceeds the {MAX_INGESTION_BYTES // 1_000_000} MB limit.",
        )

    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text_data = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CSV file must be UTF-8 encoded.",
            ) from None
        reader = list(csv.reader(StringIO(text_data)))
        if not reader or not any(cell.strip() for cell in reader[0]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CSV file has no header row.",
            )
        headers = [str(c).strip() for c in reader[0]]
        rows = [
            [_json_safe_cell(cell) for cell in row]
            for row in reader[1:]
            if any(str(c).strip() for c in row)
        ]
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CSV file contains no data rows.",
            )
        if len(rows) > MAX_INGESTION_ROWS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Dataset exceeds maximum of {MAX_INGESTION_ROWS} rows.",
            )
        return "csv", ["CSV"], "CSV", headers, rows

    if lower.endswith(".xlsx"):
        try:
            wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Could not parse Excel workbook (.xlsx).",
            ) from None
        try:
            sheets = list(wb.sheetnames)
            if not sheets:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Excel workbook contains no worksheets.",
                )
            target_sheet = selected_sheet or sheets[0]
            if target_sheet not in sheets:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Worksheet '{target_sheet}' was not found. "
                        f"Available sheets: {', '.join(sheets)}."
                    ),
                )
            ws = wb[target_sheet]
            raw_rows = list(ws.iter_rows(values_only=True))
        finally:
            wb.close()

        if not raw_rows or not any(c is not None and str(c).strip() for c in raw_rows[0]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Worksheet '{target_sheet}' has no header row.",
            )
        headers = [str(c).strip() if c is not None else "" for c in raw_rows[0]]
        rows = [
            [_json_safe_cell(cell) for cell in row]
            for row in raw_rows[1:]
            if any(c is not None and str(c).strip() for c in row)
        ]
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Worksheet '{target_sheet}' contains no data rows.",
            )
        if len(rows) > MAX_INGESTION_ROWS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Dataset exceeds maximum of {MAX_INGESTION_ROWS} rows.",
            )
        return "xlsx", sheets, target_sheet, headers, rows

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Only .csv and .xlsx files are supported.",
    )


def _to_data_source_response(ds: DataSource) -> DataSourceResponse:
    return DataSourceResponse(
        id=ds.id,
        restaurant_id=ds.restaurant_id,
        branch_id=ds.branch_id,
        source_name=ds.source_name,
        source_type=ds.source_type,  # type: ignore[arg-type]
        description=ds.description,
        configuration_metadata=ds.configuration_metadata,
        created_by=ds.created_by,
        is_active=ds.is_active,
        is_synthetic=ds.is_synthetic,
        created_at=ds.created_at,
    )


def _to_import_response(imp: DatasetImport) -> DatasetImportResponse:
    return DatasetImportResponse(
        id=imp.id,
        restaurant_id=imp.restaurant_id,
        branch_id=imp.branch_id,
        data_source_id=imp.data_source_id,
        created_by=imp.created_by,
        dataset_type=imp.dataset_type,  # type: ignore[arg-type]
        filename=imp.filename,
        file_hash=imp.file_hash,
        file_size=imp.file_size,
        file_type=imp.file_type,  # type: ignore[arg-type]
        selected_sheet=imp.selected_sheet,
        column_mapping=imp.column_mapping,
        status=imp.status,  # type: ignore[arg-type]
        is_synthetic=imp.is_synthetic,
        total_rows=imp.total_rows,
        accepted_rows=imp.accepted_rows,
        rejected_rows=imp.rejected_rows,
        date_range_start=imp.date_range_start,
        date_range_end=imp.date_range_end,
        created_at=imp.created_at,
        completed_at=imp.completed_at,
    )


def _to_error_response(err: DatasetImportError) -> ImportErrorResponse:
    return ImportErrorResponse(
        id=err.id,
        import_id=err.import_id,
        row_number=err.row_number,
        column_name=err.column_name,
        error_code=err.error_code,
        error_message=err.error_message,
        created_at=err.created_at,
    )


def _get_restaurant_source_or_404(
    session: Session, restaurant_id: UUID, source_id: UUID
) -> DataSource:
    source = session.scalar(
        select(DataSource).where(
            DataSource.id == source_id,
            DataSource.restaurant_id == restaurant_id,
        )
    )
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Data source was not found for this restaurant.",
        )
    return source


def _get_restaurant_import_or_404(
    session: Session, restaurant_id: UUID, import_id: UUID
) -> DatasetImport:
    imp = session.scalar(
        select(DatasetImport).where(
            DatasetImport.id == import_id,
            DatasetImport.restaurant_id == restaurant_id,
        )
    )
    if imp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset import was not found for this restaurant.",
        )
    return imp


def create_data_source(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: DataSourceCreate,
) -> DataSourceResponse:
    if payload.branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, payload.branch_id)
    adapter = get_data_source_adapter(payload.source_type)
    sanitized_meta = adapter.validate_configuration(payload.configuration_metadata)
    is_synthetic = payload.is_synthetic or adapter.is_synthetic

    source = DataSource(
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        source_name=payload.source_name.strip(),
        source_type=payload.source_type,
        description=payload.description.strip() if payload.description else None,
        configuration_metadata=sanitized_meta,
        created_by=user_id,
        is_active=True,
        is_synthetic=is_synthetic,
    )
    session.add(source)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A data source with this name already exists for the restaurant.",
        ) from None
    session.refresh(source)
    return _to_data_source_response(source)


def list_data_sources(session: Session, restaurant_id: UUID) -> list[DataSourceResponse]:
    sources = session.scalars(
        select(DataSource)
        .where(DataSource.restaurant_id == restaurant_id)
        .order_by(DataSource.created_at.desc())
    ).all()
    return [_to_data_source_response(ds) for ds in sources]


def upload_dataset(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    *,
    data_source_id: UUID,
    dataset_type: IngestionDatasetType,
    filename: str,
    content: bytes,
    branch_id: UUID | None = None,
    selected_sheet: str | None = None,
    column_mapping: dict[str, str] | None = None,
) -> DatasetImportResponse:
    source = _get_restaurant_source_or_404(session, restaurant_id, data_source_id)
    effective_branch_id = branch_id if branch_id is not None else source.branch_id
    if effective_branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, effective_branch_id)

    file_type, sheets, active_sheet, headers, rows = _parse_uploaded_file(
        filename, content, selected_sheet=selected_sheet
    )
    file_hash = hashlib.sha256(content).hexdigest()
    suggested = _suggest_mapping(dataset_type, headers, column_mapping)

    imp = DatasetImport(
        restaurant_id=restaurant_id,
        branch_id=effective_branch_id,
        data_source_id=source.id,
        created_by=user_id,
        dataset_type=dataset_type,
        filename=filename[:255],
        file_hash=file_hash,
        file_size=len(content),
        file_type=file_type,
        selected_sheet=active_sheet,
        column_mapping=suggested,
        staged_payload={
            "sheets": sheets,
            "headers": headers,
            "rows": rows,
        },
        status="uploaded",
        is_synthetic=source.is_synthetic,
        total_rows=len(rows),
        accepted_rows=0,
        rejected_rows=0,
    )
    session.add(imp)
    commit_session(session)
    session.refresh(imp)
    return _to_import_response(imp)


def preview_dataset(
    session: Session,
    restaurant_id: UUID,
    import_id: UUID,
    *,
    column_mapping: dict[str, str] | None = None,
) -> DatasetPreviewResponse:
    imp = _get_restaurant_import_or_404(session, restaurant_id, import_id)
    payload = imp.staged_payload or {}
    sheets = list(payload.get("sheets", [imp.selected_sheet or "CSV"]))
    headers = list(payload.get("headers", []))
    rows = list(payload.get("rows", []))

    mapping = _suggest_mapping(
        imp.dataset_type,  # type: ignore[arg-type]
        headers,
        column_mapping or imp.column_mapping,
    )
    if imp.status == "uploaded":
        imp.status = "previewed"
    imp.column_mapping = mapping
    commit_session(session)

    required, optional = INGESTION_FIELD_SPECS[imp.dataset_type]  # type: ignore[index]
    sample_rows = [
        {headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))}
        for row in rows[:10]
    ]
    return DatasetPreviewResponse(
        import_id=imp.id,
        dataset_type=imp.dataset_type,  # type: ignore[arg-type]
        filename=imp.filename,
        file_type=imp.file_type,  # type: ignore[arg-type]
        sheets=sheets,
        selected_sheet=imp.selected_sheet or sheets[0],
        columns=headers,
        inferred_types=_infer_column_types(headers, rows),
        suggested_mapping=mapping,
        required_fields=required,
        optional_fields=optional,
        sample_rows=sample_rows,
        total_rows=len(rows),
        status=imp.status,  # type: ignore[arg-type]
    )


def _record_hash(parts: list[Any]) -> str:
    joined = "|".join("" if p is None else str(p).strip().lower() for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def _validate_row(
    dataset_type: IngestionDatasetType,
    row_num: int,
    row_dict: dict[str, Any],
    mapping: dict[str, str],
    restaurant_id: UUID,
    branch_id: UUID | None,
) -> tuple[dict[str, Any] | None, list[tuple[int, str | None, str, str]]]:
    errors: list[tuple[int, str | None, str, str]] = []
    required, _ = INGESTION_FIELD_SPECS[dataset_type]

    def get_val(field: str) -> Any:
        col = mapping.get(field)
        return row_dict.get(col) if col else None

    for req in required:
        if req not in mapping:
            errors.append(
                (row_num, req, "MISSING_COLUMN", f"Required column '{req}' is not mapped.")
            )
        else:
            val = get_val(req)
            if val is None or str(val).strip() == "":
                errors.append(
                    (
                        row_num,
                        mapping[req],
                        "MISSING_VALUE",
                        f"Required value for '{req}' is missing.",
                    )
                )

    if errors:
        return None, errors

    if dataset_type in ("sales", "orders"):
        bdate = _parse_date(get_val("business_date"))
        if bdate is None:
            errors.append(
                (row_num, mapping.get("business_date"), "INVALID_DATE", "Invalid business_date.")
            )
        qty = _parse_decimal(get_val("quantity"))
        if qty is None or qty <= 0:
            errors.append(
                (row_num, mapping.get("quantity"), "INVALID_NUMBER", "quantity must be > 0.")
            )
        price = _parse_decimal(get_val("unit_price"))
        if price is None or price < 0:
            errors.append(
                (row_num, mapping.get("unit_price"), "INVALID_NUMBER", "unit_price must be >= 0.")
            )
        discount = (
            _parse_decimal(get_val("discount_amount"))
            if mapping.get("discount_amount")
            else Decimal("0")
        )
        if discount is None or discount < 0:
            errors.append(
                (
                    row_num,
                    mapping.get("discount_amount"),
                    "INVALID_NUMBER",
                    "discount_amount must be >= 0.",
                )
            )
        order_count_dec = (
            _parse_decimal(get_val("order_count")) if mapping.get("order_count") else Decimal("1")
        )
        if order_count_dec is None or order_count_dec < 0:
            errors.append(
                (row_num, mapping.get("order_count"), "INVALID_NUMBER", "order_count must be >= 0.")
            )
        if errors:
            return None, errors
        assert bdate is not None and qty is not None and price is not None and discount is not None
        assert order_count_dec is not None
        gross = (
            _parse_decimal(get_val("gross_revenue"))
            if mapping.get("gross_revenue") and get_val("gross_revenue") not in (None, "")
            else qty * price
        )
        if gross is None or gross < 0:
            return None, [
                (
                    row_num,
                    mapping.get("gross_revenue"),
                    "INVALID_NUMBER",
                    "gross_revenue must be >= 0.",
                )
            ]
        net = (
            _parse_decimal(get_val("net_revenue"))
            if mapping.get("net_revenue") and get_val("net_revenue") not in (None, "")
            else max(Decimal("0"), gross - discount)
        )
        if net is None or net < 0:
            return None, [
                (row_num, mapping.get("net_revenue"), "INVALID_NUMBER", "net_revenue must be >= 0.")
            ]
        item_name = str(get_val("item_name")).strip()
        category = (
            str(get_val("category")).strip()
            if mapping.get("category") and get_val("category")
            else None
        )
        order_number = str(get_val("order_number")).strip() if dataset_type == "orders" else None
        rec_hash = _record_hash(
            [restaurant_id, branch_id, dataset_type, bdate, item_name, order_number, qty, net]
        )
        return {
            "business_date": bdate.isoformat(),
            "item_name": item_name,
            "category": category,
            "quantity_sold": format(qty, "f"),
            "order_count": int(order_count_dec),
            "gross_revenue": format(gross, "f"),
            "discount_amount": format(discount, "f"),
            "net_revenue": format(net, "f"),
            "unit_price": format(price, "f"),
            "source_record_hash": rec_hash,
        }, []

    if dataset_type == "inventory":
        bdate = _parse_date(get_val("business_date"))
        if bdate is None:
            errors.append(
                (row_num, mapping.get("business_date"), "INVALID_DATE", "Invalid business_date.")
            )
        closing = _parse_decimal(get_val("closing_quantity"))
        if closing is None or closing < 0:
            errors.append(
                (
                    row_num,
                    mapping.get("closing_quantity"),
                    "INVALID_NUMBER",
                    "closing_quantity must be >= 0.",
                )
            )
        opening = (
            _parse_decimal(get_val("opening_quantity"))
            if mapping.get("opening_quantity")
            else Decimal("0")
        )
        received = (
            _parse_decimal(get_val("received_quantity"))
            if mapping.get("received_quantity")
            else Decimal("0")
        )
        consumed = (
            _parse_decimal(get_val("consumed_quantity"))
            if mapping.get("consumed_quantity")
            else Decimal("0")
        )
        wasted = (
            _parse_decimal(get_val("wasted_quantity"))
            if mapping.get("wasted_quantity")
            else Decimal("0")
        )
        unit_cost = (
            _parse_decimal(get_val("unit_cost")) if mapping.get("unit_cost") else Decimal("0")
        )
        for fname, fval in [
            ("opening_quantity", opening),
            ("received_quantity", received),
            ("consumed_quantity", consumed),
            ("wasted_quantity", wasted),
            ("unit_cost", unit_cost),
        ]:
            if fval is None or fval < 0:
                errors.append(
                    (row_num, mapping.get(fname), "INVALID_NUMBER", f"{fname} must be >= 0.")
                )
        if errors:
            return None, errors
        assert bdate is not None and closing is not None
        assert opening is not None and received is not None and consumed is not None
        assert wasted is not None and unit_cost is not None
        ing_name = str(get_val("ingredient_name")).strip()
        unit = str(get_val("unit")).strip()
        rec_hash = _record_hash(
            [restaurant_id, branch_id, "inventory", bdate, ing_name, unit, closing]
        )
        return {
            "business_date": bdate.isoformat(),
            "ingredient_name": ing_name,
            "opening_quantity": format(opening, "f"),
            "received_quantity": format(received, "f"),
            "consumed_quantity": format(consumed, "f"),
            "wasted_quantity": format(wasted, "f"),
            "closing_quantity": format(closing, "f"),
            "unit": unit,
            "unit_cost": format(unit_cost, "f"),
            "source_record_hash": rec_hash,
        }, []

    if dataset_type == "expenses":
        edate = _parse_date(get_val("expense_date"))
        amt = _parse_decimal(get_val("amount"))
        if edate is None:
            errors.append(
                (row_num, mapping.get("expense_date"), "INVALID_DATE", "Invalid expense_date.")
            )
        if amt is None or amt <= 0:
            errors.append((row_num, mapping.get("amount"), "INVALID_NUMBER", "amount must be > 0."))
        if errors:
            return None, errors
        assert edate is not None and amt is not None
        cat = str(get_val("category")).strip()
        desc = (
            str(get_val("description")).strip()
            if mapping.get("description") and get_val("description")
            else None
        )
        return {
            "expense_date": edate.isoformat(),
            "category": cat,
            "amount": format(amt, "f"),
            "description": desc,
            "source_record_hash": _record_hash(
                [restaurant_id, branch_id, "expenses", edate, cat, amt, desc]
            ),
        }, []

    if dataset_type == "menu_items":
        price = _parse_decimal(get_val("price"))
        if price is None or price < 0:
            return None, [(row_num, mapping.get("price"), "INVALID_NUMBER", "price must be >= 0.")]
        name = str(get_val("name")).strip()
        return {
            "name": name,
            "price": format(price, "f"),
            "source_record_hash": _record_hash([restaurant_id, "menu_items", name, price]),
        }, []

    if dataset_type == "ingredients":
        cost = _parse_decimal(get_val("unit_cost"))
        if cost is None or cost < 0:
            return None, [
                (row_num, mapping.get("unit_cost"), "INVALID_NUMBER", "unit_cost must be >= 0.")
            ]
        name = str(get_val("name")).strip()
        unit = str(get_val("unit")).strip()
        return {
            "name": name,
            "unit": unit,
            "unit_cost": format(cost, "f"),
            "source_record_hash": _record_hash([restaurant_id, "ingredients", name, unit, cost]),
        }, []

    if dataset_type == "procurement":
        qty = _parse_decimal(get_val("quantity_ordered"))
        cost = _parse_decimal(get_val("unit_cost"))
        if qty is None or qty <= 0:
            errors.append(
                (
                    row_num,
                    mapping.get("quantity_ordered"),
                    "INVALID_NUMBER",
                    "quantity_ordered must be > 0.",
                )
            )
        if cost is None or cost < 0:
            errors.append(
                (row_num, mapping.get("unit_cost"), "INVALID_NUMBER", "unit_cost must be >= 0.")
            )
        if errors:
            return None, errors
        assert qty is not None and cost is not None
        return {
            "supplier_name": str(get_val("supplier_name")).strip(),
            "ingredient_name": str(get_val("ingredient_name")).strip(),
            "quantity_ordered": format(qty, "f"),
            "unit_cost": format(cost, "f"),
            "source_record_hash": _record_hash(
                [
                    restaurant_id,
                    branch_id,
                    "procurement",
                    get_val("supplier_name"),
                    get_val("ingredient_name"),
                    qty,
                    cost,
                ]
            ),
        }, []

    # customer_activity (pseudonymous)
    adate = _parse_date(get_val("activity_date"))
    if adate is None:
        return None, [
            (row_num, mapping.get("activity_date"), "INVALID_DATE", "Invalid activity_date.")
        ]
    pseudo_id = str(get_val("pseudonymous_id")).strip()
    return {
        "pseudonymous_id": pseudo_id,
        "activity_date": adate.isoformat(),
        "source_record_hash": _record_hash([restaurant_id, "customer_activity", pseudo_id, adate]),
    }, []


def validate_dataset_import(
    session: Session,
    restaurant_id: UUID,
    import_id: UUID,
    *,
    column_mapping: dict[str, str] | None = None,
) -> DatasetValidateResponse:
    imp = _get_restaurant_import_or_404(session, restaurant_id, import_id)
    if imp.status in ("confirmed", "completed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This import has already been confirmed.",
        )

    payload = imp.staged_payload or {}
    headers = list(payload.get("headers", []))
    rows = list(payload.get("rows", []))
    dtype: IngestionDatasetType = imp.dataset_type  # type: ignore[assignment]
    mapping = _suggest_mapping(dtype, headers, column_mapping or imp.column_mapping)

    # Clear previous validation errors for idempotent dry-run re-validation
    session.query(DatasetImportError).filter(DatasetImportError.import_id == imp.id).delete()

    existing_hashes: set[str] = set()
    if dtype in ("sales", "orders"):
        existing_hashes = set(
            session.scalars(
                select(TrainingSalesDaily.source_record_hash).where(
                    TrainingSalesDaily.restaurant_id == restaurant_id
                )
            ).all()
        )
    elif dtype == "inventory":
        existing_hashes = set(
            session.scalars(
                select(TrainingInventoryDaily.source_record_hash).where(
                    TrainingInventoryDaily.restaurant_id == restaurant_id
                )
            ).all()
        )

    is_duplicate_file = (
        session.scalar(
            select(DatasetImport.id).where(
                DatasetImport.restaurant_id == restaurant_id,
                DatasetImport.dataset_type == dtype,
                DatasetImport.file_hash == imp.file_hash,
                DatasetImport.status.in_(("confirmed", "completed")),
                DatasetImport.id != imp.id,
            )
        )
        is not None
    )

    seen_hashes: set[str] = set()
    accepted_records: list[dict[str, Any]] = []
    error_models: list[DatasetImportError] = []
    duplicate_rows = 0
    dates_seen: list[date] = []

    for idx, raw_row in enumerate(rows, start=2):
        row_dict = {
            headers[i]: (raw_row[i] if i < len(raw_row) else None) for i in range(len(headers))
        }
        parsed, row_errors = _validate_row(
            dtype, idx, row_dict, mapping, restaurant_id, imp.branch_id
        )
        if row_errors:
            for rnum, col, code, msg in row_errors:
                error_models.append(
                    DatasetImportError(
                        import_id=imp.id,
                        row_number=rnum,
                        column_name=col,
                        error_code=code,
                        error_message=msg[:500],
                    )
                )
            continue
        assert parsed is not None
        rec_hash = parsed["source_record_hash"]
        if rec_hash in seen_hashes or rec_hash in existing_hashes:
            duplicate_rows += 1
            error_models.append(
                DatasetImportError(
                    import_id=imp.id,
                    row_number=idx,
                    column_name=None,
                    error_code="DUPLICATE_RECORD",
                    error_message=(
                        "Duplicate record already exists in this file or historical dataset."
                    ),
                )
            )
            continue
        seen_hashes.add(rec_hash)
        accepted_records.append(parsed)
        for date_key in ("business_date", "expense_date", "activity_date"):
            if date_key in parsed:
                dates_seen.append(date.fromisoformat(parsed[date_key]))

    session.add_all(error_models)
    imp.column_mapping = mapping
    imp.status = "validated"
    imp.total_rows = len(rows)
    imp.accepted_rows = len(accepted_records)
    imp.rejected_rows = len(rows) - len(accepted_records)
    imp.date_range_start = min(dates_seen) if dates_seen else None
    imp.date_range_end = max(dates_seen) if dates_seen else None
    imp.staged_payload = {
        **payload,
        "validated_records": accepted_records,
    }
    commit_session(session)
    session.refresh(imp)

    return DatasetValidateResponse(
        import_id=imp.id,
        status=imp.status,  # type: ignore[arg-type]
        dataset_type=dtype,
        total_rows=imp.total_rows,
        accepted_rows=imp.accepted_rows,
        rejected_rows=imp.rejected_rows,
        duplicate_rows=duplicate_rows,
        is_duplicate_file=is_duplicate_file,
        can_confirm=bool(accepted_records) and not is_duplicate_file,
        date_range_start=imp.date_range_start,
        date_range_end=imp.date_range_end,
        errors=[_to_error_response(e) for e in error_models],
    )


def confirm_dataset_import(
    session: Session,
    restaurant_id: UUID,
    import_id: UUID,
    *,
    confirm: bool = True,
) -> DatasetConfirmResponse:
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm=true) is required before importing.",
        )

    imp = _get_restaurant_import_or_404(session, restaurant_id, import_id)
    if imp.status in ("confirmed", "completed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This import has already been confirmed.",
        )
    if imp.status != "validated":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Import must be validated (dry-run) before confirmation.",
        )

    duplicate_confirmed = session.scalar(
        select(DatasetImport.id).where(
            DatasetImport.restaurant_id == restaurant_id,
            DatasetImport.dataset_type == imp.dataset_type,
            DatasetImport.file_hash == imp.file_hash,
            DatasetImport.status.in_(("confirmed", "completed")),
            DatasetImport.id != imp.id,
        )
    )
    if duplicate_confirmed is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This dataset file has already been confirmed and imported.",
        )

    payload = imp.staged_payload or {}
    records: list[dict[str, Any]] = list(payload.get("validated_records", []))
    if not records:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No valid records are available to import.",
        )

    restaurant = session.scalar(select(Restaurant).where(Restaurant.id == restaurant_id))
    if restaurant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")

    training_created = 0
    operational_created = 0
    dtype = imp.dataset_type

    try:
        if dtype in ("sales", "orders"):
            menu_map = {
                m.name.strip().lower(): m.id
                for m in session.scalars(
                    select(MenuItem).where(MenuItem.restaurant_id == restaurant_id)
                ).all()
            }
            for rec in records:
                bdate = date.fromisoformat(rec["business_date"])
                session.add(
                    TrainingSalesDaily(
                        restaurant_id=restaurant_id,
                        branch_id=imp.branch_id,
                        data_source_id=imp.data_source_id,
                        import_id=imp.id,
                        business_date=bdate,
                        menu_item_id=menu_map.get(rec["item_name"].strip().lower()),
                        item_name=rec["item_name"],
                        category=rec.get("category"),
                        quantity_sold=Decimal(rec["quantity_sold"]),
                        order_count=int(rec["order_count"]),
                        gross_revenue=Decimal(rec["gross_revenue"]),
                        discount_amount=Decimal(rec["discount_amount"]),
                        net_revenue=Decimal(rec["net_revenue"]),
                        unit_price=Decimal(rec["unit_price"]),
                        source_record_hash=rec["source_record_hash"],
                        is_synthetic=imp.is_synthetic,
                    )
                )
                training_created += 1
                if dtype == "sales" and not imp.is_synthetic:
                    session.add(
                        SaleLine(
                            restaurant_id=restaurant_id,
                            branch_id=imp.branch_id,
                            business_date=bdate,
                            item_name=rec["item_name"],
                            quantity=Decimal(rec["quantity_sold"]),
                            unit_price=Decimal(rec["unit_price"]),
                            total_amount=Decimal(rec["net_revenue"]),
                            source="import",
                        )
                    )
                    operational_created += 1

        elif dtype == "inventory":
            ing_map = {
                ing.name.strip().lower(): ing.id
                for ing in session.scalars(
                    select(Ingredient).where(Ingredient.restaurant_id == restaurant_id)
                ).all()
            }
            for rec in records:
                session.add(
                    TrainingInventoryDaily(
                        restaurant_id=restaurant_id,
                        branch_id=imp.branch_id,
                        data_source_id=imp.data_source_id,
                        import_id=imp.id,
                        business_date=date.fromisoformat(rec["business_date"]),
                        ingredient_id=ing_map.get(rec["ingredient_name"].strip().lower()),
                        ingredient_name=rec["ingredient_name"],
                        opening_quantity=Decimal(rec["opening_quantity"]),
                        received_quantity=Decimal(rec["received_quantity"]),
                        consumed_quantity=Decimal(rec["consumed_quantity"]),
                        wasted_quantity=Decimal(rec["wasted_quantity"]),
                        closing_quantity=Decimal(rec["closing_quantity"]),
                        unit=rec["unit"],
                        unit_cost=Decimal(rec["unit_cost"]),
                        source_record_hash=rec["source_record_hash"],
                        is_synthetic=imp.is_synthetic,
                    )
                )
                training_created += 1

        elif dtype == "expenses" and not imp.is_synthetic:
            for rec in records:
                session.add(
                    Expense(
                        restaurant_id=restaurant_id,
                        branch_id=imp.branch_id,
                        expense_date=date.fromisoformat(rec["expense_date"]),
                        category=rec["category"],
                        amount=Decimal(rec["amount"]),
                        description=rec.get("description"),
                        created_by=imp.created_by,
                    )
                )
                operational_created += 1

        elif dtype == "menu_items" and not imp.is_synthetic:
            for rec in records:
                session.add(
                    MenuItem(
                        restaurant_id=restaurant_id,
                        name=rec["name"],
                        price=Decimal(rec["price"]),
                    )
                )
                operational_created += 1

        elif dtype == "ingredients" and not imp.is_synthetic:
            for rec in records:
                session.add(
                    Ingredient(
                        restaurant_id=restaurant_id,
                        name=rec["name"],
                        unit=rec["unit"],
                        unit_cost=Decimal(rec["unit_cost"]),
                    )
                )
                operational_created += 1

        elif dtype == "customer_activity" and not imp.is_synthetic:
            for rec in records:
                session.add(
                    Customer(
                        restaurant_id=restaurant_id,
                        name=rec["pseudonymous_id"],
                    )
                )
                operational_created += 1

        imp.status = "completed"
        imp.completed_at = datetime.now(UTC)
        imp.staged_payload = None
        commit_session(session)
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate or conflicting records prevented import confirmation.",
        ) from None
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Database error confirming dataset import %s", imp.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database error while confirming dataset import. Changes were rolled back.",
        ) from None

    session.refresh(imp)
    assert imp.completed_at is not None
    return DatasetConfirmResponse(
        import_id=imp.id,
        status=imp.status,  # type: ignore[arg-type]
        dataset_type=imp.dataset_type,  # type: ignore[arg-type]
        accepted_rows=imp.accepted_rows,
        rejected_rows=imp.rejected_rows,
        training_records_created=training_created,
        operational_records_created=operational_created,
        skipped_duplicates=0,
        completed_at=imp.completed_at,
    )


def get_import_status(
    session: Session, restaurant_id: UUID, import_id: UUID
) -> DatasetImportResponse:
    return _to_import_response(_get_restaurant_import_or_404(session, restaurant_id, import_id))


def list_import_history(
    session: Session, restaurant_id: UUID, *, limit: int = 50
) -> list[DatasetImportResponse]:
    imports = session.scalars(
        select(DatasetImport)
        .where(DatasetImport.restaurant_id == restaurant_id)
        .order_by(DatasetImport.created_at.desc())
        .limit(limit)
    ).all()
    return [_to_import_response(imp) for imp in imports]


def list_import_errors(
    session: Session, restaurant_id: UUID, import_id: UUID
) -> list[ImportErrorResponse]:
    imp = _get_restaurant_import_or_404(session, restaurant_id, import_id)
    errors = session.scalars(
        select(DatasetImportError)
        .where(DatasetImportError.import_id == imp.id)
        .order_by(DatasetImportError.row_number.asc())
    ).all()
    return [_to_error_response(err) for err in errors]


def delete_uncommitted_import(session: Session, restaurant_id: UUID, import_id: UUID) -> None:
    imp = _get_restaurant_import_or_404(session, restaurant_id, import_id)
    if imp.status in ("confirmed", "completed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmed or completed imports cannot be deleted.",
        )
    session.delete(imp)
    commit_session(session)


def list_training_datasets(session: Session, restaurant_id: UUID) -> TrainingDatasetSummaryResponse:
    sales_count = (
        session.scalar(
            select(func.count(TrainingSalesDaily.id)).where(
                TrainingSalesDaily.restaurant_id == restaurant_id
            )
        )
        or 0
    )
    inv_count = (
        session.scalar(
            select(func.count(TrainingInventoryDaily.id)).where(
                TrainingInventoryDaily.restaurant_id == restaurant_id
            )
        )
        or 0
    )
    syn_sales = (
        session.scalar(
            select(func.count(TrainingSalesDaily.id)).where(
                TrainingSalesDaily.restaurant_id == restaurant_id,
                TrainingSalesDaily.is_synthetic.is_(True),
            )
        )
        or 0
    )
    syn_inv = (
        session.scalar(
            select(func.count(TrainingInventoryDaily.id)).where(
                TrainingInventoryDaily.restaurant_id == restaurant_id,
                TrainingInventoryDaily.is_synthetic.is_(True),
            )
        )
        or 0
    )
    sales_min, sales_max = session.execute(
        select(
            func.min(TrainingSalesDaily.business_date),
            func.max(TrainingSalesDaily.business_date),
        ).where(TrainingSalesDaily.restaurant_id == restaurant_id)
    ).one()
    inv_min, inv_max = session.execute(
        select(
            func.min(TrainingInventoryDaily.business_date),
            func.max(TrainingInventoryDaily.business_date),
        ).where(TrainingInventoryDaily.restaurant_id == restaurant_id)
    ).one()
    completed_count = (
        session.scalar(
            select(func.count(DatasetImport.id)).where(
                DatasetImport.restaurant_id == restaurant_id,
                DatasetImport.status == "completed",
            )
        )
        or 0
    )
    return TrainingDatasetSummaryResponse(
        restaurant_id=restaurant_id,
        sales_daily_count=int(sales_count),
        inventory_daily_count=int(inv_count),
        synthetic_sales_count=int(syn_sales),
        synthetic_inventory_count=int(syn_inv),
        sales_date_range_start=sales_min,
        sales_date_range_end=sales_max,
        inventory_date_range_start=inv_min,
        inventory_date_range_end=inv_max,
        completed_imports_count=int(completed_count),
        sources=list_data_sources(session, restaurant_id),
    )
