import hashlib
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import Branch, ImportBatch, SaleLine
from app.db.session import commit_session
from app.schemas.sales import (
    AnalyticsGranularity,
    ImportBatchListResponse,
    ImportBatchResponse,
    ImportIssue,
    ImportPreviewResponse,
    ImportResponse,
    SaleEntry,
    SaleListResponse,
    SaleResponse,
    SalesAnalyticsResponse,
    SalesReportType,
    SalesSummaryResponse,
    SaleUpdate,
    SaleVoidRequest,
)
from app.services.analytics import (
    calculate_sales_analytics,
    calculate_sales_summary,
    generate_sales_report_csv,
)
from app.services.audit import record_audit_event
from app.services.branches import get_restaurant_branch_or_404
from app.services.restaurants import require_restaurant_membership
from app.services.sales import MAX_IMPORT_BYTES, parse_sales_csv

router = APIRouter(prefix="/restaurants/{restaurant_id}", tags=["sales"])


def serialize_sale(sale: SaleLine, branch_name: str | None = None) -> SaleResponse:
    return SaleResponse(
        id=sale.id,
        business_date=sale.business_date,
        branch_id=sale.branch_id,
        branch_name=branch_name,
        item_name=sale.item_name,
        quantity=sale.quantity,
        unit_price=sale.unit_price,
        total_amount=sale.total_amount,
        source=sale.source,  # type: ignore[arg-type]
        order_item_id=sale.order_item_id,
        import_batch_id=sale.import_batch_id,
        voided_at=sale.voided_at,
        void_reason=sale.void_reason,
        created_at=sale.created_at,
    )


def _find_duplicate_import_batch(
    session: DatabaseSession,
    restaurant_id: UUID,
    branch_id: UUID | None,
    file_sha256: str,
) -> ImportBatch | None:
    statement = select(ImportBatch).where(
        ImportBatch.restaurant_id == restaurant_id,
        ImportBatch.file_sha256 == file_sha256,
    )
    if branch_id is None:
        statement = statement.where(ImportBatch.branch_id.is_(None))
    else:
        statement = statement.where(ImportBatch.branch_id == branch_id)
    return session.scalar(statement)


def calculate_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    return (quantity * unit_price).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def require_write_role(role: str) -> None:
    if role not in {"owner", "manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This restaurant role cannot modify sales data.",
        )


async def read_csv(upload: UploadFile) -> bytes:
    content = await upload.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="CSV exceeds the 1 MB size limit.",
        )
    return content


@router.get("/sales", response_model=SaleListResponse)
def list_sales(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date | None = None,
    end_date: date | None = None,
    branch_id: UUID | None = None,
    search: str | None = None,
    limit: int = Query(default=100, ge=1, le=2000),
) -> SaleListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    statement = (
        select(SaleLine, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == SaleLine.branch_id)
            & (Branch.restaurant_id == SaleLine.restaurant_id),
        )
        .where(
            SaleLine.restaurant_id == restaurant_id,
            SaleLine.voided_at.is_(None),
        )
    )
    if start_date is not None:
        statement = statement.where(SaleLine.business_date >= start_date)
    if end_date is not None:
        statement = statement.where(SaleLine.business_date <= end_date)
    if branch_id is not None:
        statement = statement.where(SaleLine.branch_id == branch_id)

    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            func.lower(SaleLine.item_name).contains(normalized_search, autoescape=True)
        )

    statement = statement.order_by(
        SaleLine.business_date.desc(), func.lower(SaleLine.item_name).asc()
    ).limit(limit)
    rows = session.execute(statement).all()
    return SaleListResponse(
        items=[serialize_sale(sale, branch_name) for sale, branch_name in rows]
    )


@router.post("/sales", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def create_sale(
    restaurant_id: UUID,
    payload: SaleEntry,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SaleResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    require_write_role(role)

    branch_name: str | None = None
    if payload.branch_id is not None:
        branch = get_restaurant_branch_or_404(
            session, restaurant_id, payload.branch_id, require_active=True
        )
        branch_name = branch.name

    sale = SaleLine(
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        source="manual",
        business_date=payload.business_date,
        item_name=payload.item_name.strip(),
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        total_amount=calculate_total(payload.quantity, payload.unit_price),
    )
    session.add(sale)
    session.flush()
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        entity_type="sale_line",
        entity_id=sale.id,
        action="create",
        changes={
            "source": "manual",
            "branch_id": str(sale.branch_id) if sale.branch_id is not None else None,
            "business_date": sale.business_date.isoformat(),
            "item_name": sale.item_name,
            "quantity": str(sale.quantity),
            "total_amount": str(sale.total_amount),
        },
    )
    commit_session(session)
    session.refresh(sale)
    return serialize_sale(sale, branch_name)


def _get_editable_sale_or_404(
    session: DatabaseSession,
    restaurant_id: UUID,
    sale_id: UUID,
) -> SaleLine:
    sale = session.scalar(
        select(SaleLine).where(
            SaleLine.id == sale_id,
            SaleLine.restaurant_id == restaurant_id,
        )
    )
    if sale is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sale record was not found for this restaurant.",
        )
    if sale.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Voided sales cannot be modified.",
        )
    if sale.source == "order" or sale.order_item_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Settled order sales lines cannot be modified directly; manage them on Orders.",
        )
    return sale


@router.patch("/sales/{sale_id}", response_model=SaleResponse)
def update_sale(
    restaurant_id: UUID,
    sale_id: UUID,
    payload: SaleUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SaleResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    require_write_role(role)
    sale = _get_editable_sale_or_404(session, restaurant_id, sale_id)

    fields_set = payload.model_fields_set
    if "business_date" in fields_set and payload.business_date is not None:
        sale.business_date = payload.business_date
    if "branch_id" in fields_set:
        if payload.branch_id is not None:
            get_restaurant_branch_or_404(
                session, restaurant_id, payload.branch_id, require_active=True
            )
        sale.branch_id = payload.branch_id
    if "item_name" in fields_set and payload.item_name is not None:
        sale.item_name = payload.item_name.strip()
    if "quantity" in fields_set and payload.quantity is not None:
        sale.quantity = payload.quantity
    if "unit_price" in fields_set and payload.unit_price is not None:
        sale.unit_price = payload.unit_price

    sale.total_amount = calculate_total(sale.quantity, sale.unit_price)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        entity_type="sale_line",
        entity_id=sale.id,
        action="update",
        changes={
            "business_date": sale.business_date.isoformat(),
            "branch_id": str(sale.branch_id) if sale.branch_id else None,
            "item_name": sale.item_name,
            "quantity": str(sale.quantity),
            "unit_price": str(sale.unit_price),
            "total_amount": str(sale.total_amount),
        },
    )
    commit_session(session)
    session.refresh(sale)
    branch_name = None
    if sale.branch_id is not None:
        branch_name = session.scalar(select(Branch.name).where(Branch.id == sale.branch_id))
    return serialize_sale(sale, branch_name)


def _perform_void_sale(
    session: DatabaseSession,
    restaurant_id: UUID,
    sale_id: UUID,
    current_user: CurrentUser,
    reason: str | None = None,
) -> SaleResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    require_write_role(role)
    sale = _get_editable_sale_or_404(session, restaurant_id, sale_id)
    sale.voided_at = datetime.now(UTC)
    sale.void_reason = reason.strip() if reason and reason.strip() else "Voided by manager"
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        entity_type="sale_line",
        entity_id=sale.id,
        action="void",
        changes={"void_reason": sale.void_reason},
    )
    commit_session(session)
    session.refresh(sale)
    branch_name = None
    if sale.branch_id is not None:
        branch_name = session.scalar(select(Branch.name).where(Branch.id == sale.branch_id))
    return serialize_sale(sale, branch_name)


@router.post("/sales/{sale_id}/void", response_model=SaleResponse)
def void_sale(
    restaurant_id: UUID,
    sale_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    payload: SaleVoidRequest | None = None,
) -> SaleResponse:
    return _perform_void_sale(
        session,
        restaurant_id,
        sale_id,
        current_user,
        payload.reason if payload else None,
    )


@router.delete("/sales/{sale_id}", response_model=SaleResponse)
def delete_sale_soft_void(
    restaurant_id: UUID,
    sale_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SaleResponse:
    return _perform_void_sale(session, restaurant_id, sale_id, current_user, None)


@router.get("/sales/imports", response_model=ImportBatchListResponse)
def list_sales_imports(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> ImportBatchListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    statement = (
        select(ImportBatch, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == ImportBatch.branch_id)
            & (Branch.restaurant_id == ImportBatch.restaurant_id),
        )
        .where(ImportBatch.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        statement = statement.where(ImportBatch.branch_id == branch_id)
    rows = session.execute(
        statement.order_by(ImportBatch.created_at.desc()).limit(limit)
    ).all()
    return ImportBatchListResponse(
        items=[
            ImportBatchResponse(
                id=batch.id,
                restaurant_id=batch.restaurant_id,
                branch_id=batch.branch_id,
                branch_name=branch_name,
                filename=batch.filename,
                row_count=batch.row_count,
                file_sha256=batch.file_sha256,
                created_at=batch.created_at,
            )
            for batch, branch_name in rows
        ]
    )


@router.post("/sales/imports/preview", response_model=ImportPreviewResponse)
async def preview_sales_import(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    file: Annotated[UploadFile, File()],
    branch_id: UUID | None = None,
) -> ImportPreviewResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    require_write_role(role)
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id, require_active=True)
    content = await read_csv(file)
    file_sha256 = hashlib.sha256(content).hexdigest()
    parsed = parse_sales_csv(content)
    issues = list(parsed.issues)
    if _find_duplicate_import_batch(session, restaurant_id, branch_id, file_sha256) is not None:
        issues.insert(
            0,
            ImportIssue(
                row=0,
                message="This CSV file has already been imported for this scope.",
            ),
        )
    return ImportPreviewResponse(
        valid=not issues,
        row_count=len(parsed.rows),
        issues=issues,
    )


@router.post("/sales/imports", response_model=ImportResponse, status_code=status.HTTP_201_CREATED)
async def import_sales(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    file: Annotated[UploadFile, File()],
    branch_id: UUID | None = None,
) -> ImportResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    require_write_role(role)
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id, require_active=True)
    content = await read_csv(file)
    file_sha256 = hashlib.sha256(content).hexdigest()
    if _find_duplicate_import_batch(session, restaurant_id, branch_id, file_sha256) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This CSV file has already been imported for this scope.",
        )

    parsed = parse_sales_csv(content)
    if parsed.issues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=[issue.model_dump() for issue in parsed.issues],
        )

    batch = ImportBatch(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        created_by=current_user.id,
        filename=(file.filename or "sales.csv")[:255],
        row_count=len(parsed.rows),
        file_sha256=file_sha256,
    )
    session.add(batch)
    session.flush()
    session.add_all(
        [
            SaleLine(
                restaurant_id=restaurant_id,
                branch_id=branch_id,
                import_batch_id=batch.id,
                source="import",
                business_date=row.business_date,
                item_name=row.item_name,
                quantity=row.quantity,
                unit_price=row.unit_price,
                total_amount=calculate_total(row.quantity, row.unit_price),
            )
            for row in parsed.rows
        ]
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        entity_type="import_batch",
        entity_id=batch.id,
        action="import",
        changes={
            "branch_id": str(branch_id) if branch_id is not None else None,
            "filename": batch.filename,
            "row_count": batch.row_count,
            "file_sha256": file_sha256,
        },
    )
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This CSV file has already been imported for this scope.",
        ) from None
    return ImportResponse(import_id=batch.id, row_count=batch.row_count)


@router.get("/sales/summary", response_model=SalesSummaryResponse)
def get_sales_summary(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> SalesSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    summary = calculate_sales_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    return SalesSummaryResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=summary.currency,
        revenue=summary.revenue,
        units_sold=summary.units_sold,
        sales_line_count=summary.sales_line_count,
        latest_business_date=summary.latest_business_date,
    )


@router.get("/sales/analytics", response_model=SalesAnalyticsResponse)
def get_sales_analytics(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
    granularity: AnalyticsGranularity = "daily",
    item_limit: int = Query(default=10, ge=1, le=50),
) -> SalesAnalyticsResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return calculate_sales_analytics(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity=granularity,
        item_limit=item_limit,
    )


@router.get("/sales/reports/export")
def export_sales_report(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    report_type: SalesReportType = "daily_summary",
    branch_id: UUID | None = None,
    granularity: AnalyticsGranularity = "daily",
) -> Response:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    csv_content, filename = generate_sales_report_csv(
        session,
        restaurant_id,
        report_type,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity=granularity,
    )
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

