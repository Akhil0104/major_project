import csv
import hashlib
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Customer,
    Expense,
    ImportBatch,
    Ingredient,
    PurchaseOrder,
    PurchaseOrderItem,
    Restaurant,
    SaleLine,
    Supplier,
)
from app.db.session import commit_session
from app.schemas.excel_import import (
    DatasetType,
    ExcelCommitResponse,
    ExcelPreviewResponse,
    ExcelRowError,
)
from app.services.branches import get_restaurant_branch_or_404
from app.services.inventory import apply_stock_movement

MAX_EXCEL_BYTES = 5_000_000
MAX_EXCEL_ROWS = 5_000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

DATASET_FIELD_SPECS: dict[DatasetType, tuple[list[str], list[str]]] = {
    "sales": (["business_date", "item_name", "quantity", "unit_price"], []),
    "inventory": (["ingredient_name", "unit", "quantity_delta"], ["unit_cost", "note"]),
    "expenses": (["expense_date", "category", "amount"], ["description"]),
    "purchases": (
        ["supplier_name", "ingredient_name", "quantity_ordered", "unit_cost"],
        ["unit", "notes"],
    ),
    "customers": (["name"], ["email", "phone"]),
}

TEMPLATE_SAMPLE_ROWS: dict[DatasetType, list[list[Any]]] = {
    "sales": [
        ["business_date", "item_name", "quantity", "unit_price"],
        ["2026-12-01", "Margherita Pizza", 12, 14.50],
        ["2026-12-01", "Caesar Salad", 8, 9.25],
    ],
    "inventory": [
        ["ingredient_name", "unit", "quantity_delta", "unit_cost", "note"],
        ["Mozzarella", "kg", 15, 8.50, "Opening stock"],
        ["Basil", "kg", 2.5, 12.00, "Fresh delivery"],
    ],
    "expenses": [
        ["expense_date", "category", "amount", "description"],
        ["2026-12-01", "Utilities", 240.00, "Monthly electricity"],
        ["2026-12-02", "Maintenance", 95.50, "Oven calibration"],
    ],
    "purchases": [
        ["supplier_name", "ingredient_name", "quantity_ordered", "unit_cost", "unit", "notes"],
        ["Roma Dairy", "Mozzarella", 20, 8.20, "kg", "Weekly dairy order"],
        ["Fresh Greens", "Basil", 5, 11.50, "kg", "Produce restock"],
    ],
    "customers": [
        ["name", "email", "phone"],
        ["Alice Johnson", "alice@example.com", "+1-555-0101"],
        ["Bob Smith", "bob@example.com", "+1-555-0102"],
    ],
}

FIELD_ALIASES: dict[str, set[str]] = {
    "business_date": {"business_date", "date", "sale_date", "order_date"},
    "item_name": {"item_name", "item", "product", "product_name", "menu_item"},
    "quantity": {"quantity", "qty", "units", "count"},
    "unit_price": {"unit_price", "price", "rate"},
    "ingredient_name": {"ingredient_name", "ingredient", "material", "stock_item"},
    "unit": {"unit", "uom"},
    "quantity_delta": {"quantity_delta", "delta", "adjustment", "quantity", "qty"},
    "unit_cost": {"unit_cost", "cost", "price"},
    "note": {"note", "notes", "memo", "reason"},
    "expense_date": {"expense_date", "date"},
    "category": {"category", "expense_category", "type"},
    "amount": {"amount", "total", "cost"},
    "description": {"description", "desc", "details", "note", "notes"},
    "supplier_name": {"supplier_name", "supplier", "vendor"},
    "quantity_ordered": {"quantity_ordered", "quantity", "qty", "ordered_qty"},
    "notes": {"notes", "note"},
    "name": {"name", "customer_name", "full_name"},
    "email": {"email", "email_address"},
    "phone": {"phone", "phone_number", "mobile"},
}


def sanitize_excel_cell(value: Any) -> Any:
    """Escape leading formula characters to prevent spreadsheet formula injection."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def build_template_workbook(dataset_type: DatasetType) -> bytes:
    """Generate a downloadable .xlsx template workbook for the requested dataset."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = dataset_type.capitalize()
    for row in TEMPLATE_SAMPLE_ROWS[dataset_type]:
        ws.append([sanitize_excel_cell(cell) for cell in row])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _parse_date_value(raw: Any) -> date | None:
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


def _parse_decimal_value(raw: Any) -> Decimal | None:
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


def _infer_column_type(values: list[Any]) -> str:
    non_empty = [v for v in values if v is not None and str(v).strip() != ""]
    if not non_empty:
        return "empty"
    if all(_parse_date_value(v) is not None for v in non_empty):
        return "date"
    if all(_parse_decimal_value(v) is not None for v in non_empty):
        return "number"
    return "text"


def _read_tabular_bytes(
    filename: str,
    content: bytes,
    sheet_name: str | None = None,
) -> tuple[str, list[str], str, list[str], list[dict[str, Any]]]:
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is empty.",
        )
    if len(content) > MAX_EXCEL_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file exceeds the 5 MB size limit.",
        )

    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CSV file must use UTF-8 encoding.",
            ) from None
        reader = csv.DictReader(StringIO(text, newline=""))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CSV file has no header row.",
            )
        columns = [str(c).strip() for c in reader.fieldnames if str(c).strip()]
        rows: list[dict[str, Any]] = []
        for idx, row in enumerate(reader, start=1):
            if idx > MAX_EXCEL_ROWS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"File exceeds maximum of {MAX_EXCEL_ROWS} rows.",
                )
            rows.append({col: row.get(col) for col in columns})
        return "csv", ["CSV"], "CSV", columns, rows

    if not lower.endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported file extension. Upload a .xlsx or .csv file.",
        )

    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid or corrupted .xlsx workbook.",
        ) from None

    try:
        sheets = list(wb.sheetnames)
        if not sheets:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Workbook contains no worksheets.",
            )
        target_sheet = sheet_name if sheet_name and sheet_name in sheets else sheets[0]
        if sheet_name and sheet_name not in sheets:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Worksheet '{sheet_name}' was not found.",
            )
        ws = wb[target_sheet]
        raw_iter = ws.iter_rows(values_only=True)
        header_row = next(raw_iter, None)
        if not header_row:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Selected worksheet is empty.",
            )
        columns = [
            str(cell).strip() if cell is not None and str(cell).strip() else f"column_{i + 1}"
            for i, cell in enumerate(header_row)
        ]
        rows = []
        for idx, values in enumerate(raw_iter, start=1):
            if idx > MAX_EXCEL_ROWS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Worksheet exceeds maximum of {MAX_EXCEL_ROWS} rows.",
                )
            if all(v is None or str(v).strip() == "" for v in values):
                continue
            row_dict = {
                columns[i]: (values[i] if i < len(values) else None)
                for i in range(len(columns))
            }
            rows.append(row_dict)
        return "xlsx", sheets, target_sheet, columns, rows
    finally:
        wb.close()


def _suggest_mapping(dataset_type: DatasetType, columns: list[str]) -> dict[str, str]:
    required, optional = DATASET_FIELD_SPECS[dataset_type]
    target_fields = required + optional
    normalized_cols = {_normalize_header(col): col for col in columns}
    mapping: dict[str, str] = {}
    for field in target_fields:
        aliases = FIELD_ALIASES.get(field, {field})
        for norm_col, orig_col in normalized_cols.items():
            if norm_col == field or norm_col in aliases:
                mapping[field] = orig_col
                break
    return mapping


def _compute_batch_sha256(
    file_type: str,
    content: bytes,
    dataset_type: DatasetType,
    selected_sheet: str,
) -> str:
    if file_type == "csv" and dataset_type == "sales":
        return hashlib.sha256(content).hexdigest()
    hasher = hashlib.sha256(content)
    hasher.update(f"::{dataset_type}::{selected_sheet}".encode())
    return hasher.hexdigest()


def _validate_rows(
    dataset_type: DatasetType,
    rows: list[dict[str, Any]],
    mapping: dict[str, str],
) -> tuple[list[dict[str, Any]], list[ExcelRowError], int]:
    required, _ = DATASET_FIELD_SPECS[dataset_type]
    missing_fields = [f for f in required if not mapping.get(f)]
    if missing_fields:
        return (
            [],
            [
                ExcelRowError(
                    row=0,
                    field=field,
                    message=f"Required column mapping missing for '{field}'.",
                )
                for field in missing_fields
            ],
            0,
        )

    valid_records: list[dict[str, Any]] = []
    errors: list[ExcelRowError] = []
    seen_keys: set[tuple[Any, ...]] = set()
    duplicate_count = 0

    for row_idx, raw_row in enumerate(rows, start=2):
        def get_val(field: str) -> Any:
            col = mapping.get(field)
            return raw_row.get(col) if col else None

        def add_err(field: str, msg: str) -> None:
            errors.append(ExcelRowError(row=row_idx, field=field, message=msg))

        if dataset_type == "sales":
            b_date = _parse_date_value(get_val("business_date"))
            item_name = str(get_val("item_name") or "").strip()
            qty = _parse_decimal_value(get_val("quantity"))
            price = _parse_decimal_value(get_val("unit_price"))
            if b_date is None:
                add_err("business_date", "Invalid date.")
                continue
            if not item_name:
                add_err("item_name", "Missing item_name.")
                continue
            if qty is None or qty <= 0:
                add_err("quantity", "Quantity must be > 0.")
                continue
            if price is None or price < 0:
                add_err("unit_price", "Unit price must be >= 0.")
                continue
            key = (b_date, item_name.lower(), qty, price)
            if key in seen_keys:
                duplicate_count += 1
            seen_keys.add(key)
            valid_records.append(
                {
                    "business_date": b_date,
                    "item_name": item_name,
                    "quantity": qty.quantize(Decimal("0.0001")),
                    "unit_price": price.quantize(Decimal("0.0001")),
                }
            )
        elif dataset_type == "inventory":
            ing_name = str(get_val("ingredient_name") or "").strip()
            unit = str(get_val("unit") or "").strip()
            delta = _parse_decimal_value(get_val("quantity_delta"))
            raw_cost = get_val("unit_cost")
            cost = _parse_decimal_value(raw_cost) if raw_cost is not None else Decimal("0")
            note = str(get_val("note") or "").strip() or None
            if not ing_name:
                add_err("ingredient_name", "Missing ingredient_name.")
                continue
            if not unit:
                add_err("unit", "Missing unit.")
                continue
            if delta is None or delta == 0:
                add_err("quantity_delta", "quantity_delta must be non-zero.")
                continue
            if cost is None or cost < 0:
                add_err("unit_cost", "unit_cost must be >= 0.")
                continue
            key = (ing_name.lower(), delta, note or "")
            if key in seen_keys:
                duplicate_count += 1
            seen_keys.add(key)
            valid_records.append(
                {
                    "ingredient_name": ing_name,
                    "unit": unit,
                    "quantity_delta": delta.quantize(Decimal("0.0001")),
                    "unit_cost": cost.quantize(Decimal("0.0001")),
                    "note": note,
                }
            )
        elif dataset_type == "expenses":
            exp_date = _parse_date_value(get_val("expense_date"))
            category = str(get_val("category") or "").strip()
            amount = _parse_decimal_value(get_val("amount"))
            desc = str(get_val("description") or "").strip() or None
            if exp_date is None:
                add_err("expense_date", "Invalid date.")
                continue
            if not category:
                add_err("category", "Missing category.")
                continue
            if amount is None or amount <= 0:
                add_err("amount", "Amount must be > 0.")
                continue
            key = (exp_date, category.lower(), amount, desc or "")
            if key in seen_keys:
                duplicate_count += 1
            seen_keys.add(key)
            valid_records.append(
                {
                    "expense_date": exp_date,
                    "category": category,
                    "amount": amount.quantize(Decimal("0.0001")),
                    "description": desc,
                }
            )
        elif dataset_type == "purchases":
            sup_name = str(get_val("supplier_name") or "").strip()
            ing_name = str(get_val("ingredient_name") or "").strip()
            qty = _parse_decimal_value(get_val("quantity_ordered"))
            cost = _parse_decimal_value(get_val("unit_cost"))
            unit = str(get_val("unit") or "unit").strip() or "unit"
            notes = str(get_val("notes") or "").strip() or None
            if not sup_name:
                add_err("supplier_name", "Missing supplier_name.")
                continue
            if not ing_name:
                add_err("ingredient_name", "Missing ingredient_name.")
                continue
            if qty is None or qty <= 0:
                add_err("quantity_ordered", "quantity_ordered must be > 0.")
                continue
            if cost is None or cost < 0:
                add_err("unit_cost", "unit_cost must be >= 0.")
                continue
            key = (sup_name.lower(), ing_name.lower(), qty, cost)
            if key in seen_keys:
                duplicate_count += 1
            seen_keys.add(key)
            valid_records.append(
                {
                    "supplier_name": sup_name,
                    "ingredient_name": ing_name,
                    "quantity_ordered": qty.quantize(Decimal("0.0001")),
                    "unit_cost": cost.quantize(Decimal("0.0001")),
                    "unit": unit,
                    "notes": notes,
                }
            )
        elif dataset_type == "customers":
            cust_name = str(get_val("name") or "").strip()
            email = str(get_val("email") or "").strip() or None
            phone = str(get_val("phone") or "").strip() or None
            if not cust_name:
                add_err("name", "Missing customer name.")
                continue
            key = (email.lower() if email else cust_name.lower(), phone or "")
            if key in seen_keys:
                duplicate_count += 1
            seen_keys.add(key)
            valid_records.append({"name": cust_name, "email": email, "phone": phone})

    return valid_records, errors, duplicate_count


def _is_duplicate_batch(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID | None,
    file_sha256: str,
) -> bool:
    stmt = select(ImportBatch.id).where(
        ImportBatch.restaurant_id == restaurant_id,
        ImportBatch.file_sha256 == file_sha256,
    )
    if branch_id is not None:
        stmt = stmt.where(ImportBatch.branch_id == branch_id)
    else:
        stmt = stmt.where(ImportBatch.branch_id.is_(None))
    return session.scalar(stmt) is not None


def preview_excel_import(
    session: Session,
    restaurant_id: UUID,
    *,
    filename: str,
    content: bytes,
    dataset_type: DatasetType,
    sheet_name: str | None = None,
    branch_id: UUID | None = None,
    column_mapping: dict[str, str] | None = None,
) -> ExcelPreviewResponse:
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id, require_active=True)

    file_type, sheets, selected_sheet, columns, rows = _read_tabular_bytes(
        filename, content, sheet_name
    )
    inferred_types = {
        col: _infer_column_type([r.get(col) for r in rows[:50]]) for col in columns
    }
    suggested = _suggest_mapping(dataset_type, columns)
    effective_mapping = {**suggested, **(column_mapping or {})}
    valid_records, row_errors, duplicate_rows = _validate_rows(
        dataset_type, rows, effective_mapping
    )
    sha = _compute_batch_sha256(file_type, content, dataset_type, selected_sheet)
    dup_batch = _is_duplicate_batch(session, restaurant_id, branch_id, sha)
    required, optional = DATASET_FIELD_SPECS[dataset_type]

    sample_rows = [
        {
            k: (
                v.isoformat()
                if isinstance(v, (date, datetime))
                else (str(v) if v is not None else "")
            )
            for k, v in row.items()
        }
        for row in rows[:5]
    ]

    return ExcelPreviewResponse(
        dataset_type=dataset_type,
        filename=filename,
        file_type="xlsx" if file_type == "xlsx" else "csv",
        sheets=sheets,
        selected_sheet=selected_sheet,
        columns=columns,
        inferred_types=inferred_types,
        suggested_mapping=effective_mapping,
        required_fields=required,
        optional_fields=optional,
        sample_rows=sample_rows,
        total_rows=len(rows),
        valid_rows=len(valid_records),
        rejected_rows=len(row_errors),
        duplicate_rows=duplicate_rows,
        is_duplicate_batch=dup_batch,
        can_import=(not dup_batch and len(valid_records) > 0 and len(row_errors) == 0),
        row_errors=row_errors[:50],
    )


def commit_excel_import(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    *,
    filename: str,
    content: bytes,
    dataset_type: DatasetType,
    sheet_name: str | None = None,
    branch_id: UUID | None = None,
    column_mapping: dict[str, str] | None = None,
) -> ExcelCommitResponse:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if dataset_type in {"inventory", "purchases"} and branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Target branch_id is required when importing {dataset_type}.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id, require_active=True)

    file_type, _, selected_sheet, columns, rows = _read_tabular_bytes(
        filename, content, sheet_name
    )
    effective_mapping = {**_suggest_mapping(dataset_type, columns), **(column_mapping or {})}
    valid_records, row_errors, _ = _validate_rows(dataset_type, rows, effective_mapping)
    if row_errors or not valid_records:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=row_errors[0].message if row_errors else "No valid rows found to import.",
        )

    sha = _compute_batch_sha256(file_type, content, dataset_type, selected_sheet)
    if _is_duplicate_batch(session, restaurant_id, branch_id, sha):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file/worksheet has already been imported for the selected branch.",
        )

    batch_label = f"{filename[:180]} [{selected_sheet}:{dataset_type}]"
    batch = ImportBatch(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        created_by=user_id,
        filename=batch_label[:255],
        file_sha256=sha,
        row_count=len(valid_records),
    )
    session.add(batch)
    session.flush()

    skipped_duplicates = 0
    if dataset_type == "sales":
        session.add_all(
            [
                SaleLine(
                    restaurant_id=restaurant_id,
                    branch_id=branch_id,
                    import_batch_id=batch.id,
                    business_date=rec["business_date"],
                    item_name=rec["item_name"],
                    quantity=rec["quantity"],
                    unit_price=rec["unit_price"],
                    total_amount=(rec["quantity"] * rec["unit_price"]).quantize(
                        Decimal("0.0001")
                    ),
                    source="import",
                )
                for rec in valid_records
            ]
        )
    elif dataset_type == "inventory":
        assert branch_id is not None
        ing_cache: dict[str, Ingredient] = {
            ing.name.casefold(): ing
            for ing in session.scalars(
                select(Ingredient).where(Ingredient.restaurant_id == restaurant_id)
            ).all()
        }
        for rec in valid_records:
            key = rec["ingredient_name"].casefold()
            ing = ing_cache.get(key)
            if ing is None:
                ing = Ingredient(
                    restaurant_id=restaurant_id,
                    name=rec["ingredient_name"],
                    unit=rec["unit"],
                    unit_cost=rec["unit_cost"],
                    current_stock=Decimal("0.0000"),
                )
                session.add(ing)
                session.flush()
                ing_cache[key] = ing
            apply_stock_movement(
                session,
                restaurant_id=restaurant_id,
                branch_id=branch_id,
                ingredient_id=ing.id,
                recorded_by_id=user_id,
                movement_type="adjustment",
                quantity_delta=rec["quantity_delta"],
                note=rec["note"] or f"Excel import ({selected_sheet})",
            )
    elif dataset_type == "expenses":
        session.add_all(
            [
                Expense(
                    restaurant_id=restaurant_id,
                    branch_id=branch_id,
                    created_by_id=user_id,
                    category=rec["category"],
                    amount=rec["amount"],
                    currency=restaurant.currency,
                    expense_date=rec["expense_date"],
                    description=rec["description"],
                )
                for rec in valid_records
            ]
        )
    elif dataset_type == "purchases":
        assert branch_id is not None
        sup_cache: dict[str, Supplier] = {
            s.name.casefold(): s
            for s in session.scalars(
                select(Supplier).where(Supplier.restaurant_id == restaurant_id)
            ).all()
        }
        ing_cache = {
            ing.name.casefold(): ing
            for ing in session.scalars(
                select(Ingredient).where(Ingredient.restaurant_id == restaurant_id)
            ).all()
        }
        po_by_sup: dict[UUID, PurchaseOrder] = {}
        for rec in valid_records:
            s_key = rec["supplier_name"].casefold()
            sup = sup_cache.get(s_key)
            if sup is None:
                sup = Supplier(restaurant_id=restaurant_id, name=rec["supplier_name"])
                session.add(sup)
                session.flush()
                sup_cache[s_key] = sup
            i_key = rec["ingredient_name"].casefold()
            ing = ing_cache.get(i_key)
            if ing is None:
                ing = Ingredient(
                    restaurant_id=restaurant_id,
                    name=rec["ingredient_name"],
                    unit=rec["unit"],
                    unit_cost=rec["unit_cost"],
                    current_stock=Decimal("0.0000"),
                )
                session.add(ing)
                session.flush()
                ing_cache[i_key] = ing
            po = po_by_sup.get(sup.id)
            if po is None:
                po = PurchaseOrder(
                    restaurant_id=restaurant_id,
                    branch_id=branch_id,
                    supplier_id=sup.id,
                    created_by_id=user_id,
                    status="draft",
                    currency=restaurant.currency,
                    notes=rec["notes"] or f"Imported from {filename}",
                )
                session.add(po)
                session.flush()
                po_by_sup[sup.id] = po
            session.add(
                PurchaseOrderItem(
                    restaurant_id=restaurant_id,
                    purchase_order_id=po.id,
                    ingredient_id=ing.id,
                    quantity_ordered=rec["quantity_ordered"],
                    unit_cost=rec["unit_cost"],
                )
            )
    elif dataset_type == "customers":
        existing_emails = {
            e.lower()
            for e in session.scalars(
                select(Customer.email).where(
                    Customer.restaurant_id == restaurant_id,
                    Customer.email.is_not(None),
                )
            ).all()
            if e
        }
        for rec in valid_records:
            email = rec["email"]
            if email and email.lower() in existing_emails:
                skipped_duplicates += 1
                continue
            if email:
                existing_emails.add(email.lower())
            session.add(
                Customer(
                    restaurant_id=restaurant_id,
                    name=rec["name"],
                    email=email,
                    phone=rec["phone"],
                )
            )

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate import batch or conflicting business record.",
        ) from None
    session.refresh(batch)
    return ExcelCommitResponse(
        import_batch_id=batch.id,
        dataset_type=dataset_type,
        filename=batch.filename,
        selected_sheet=selected_sheet,
        branch_id=branch_id,
        imported_rows=len(valid_records) - skipped_duplicates,
        skipped_duplicates=skipped_duplicates,
        created_at=batch.created_at,
    )
