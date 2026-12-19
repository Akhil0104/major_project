from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Branch, Ingredient, Restaurant, WasteRecord
from app.db.session import commit_session
from app.schemas.waste import (
    WasteCategorySummaryItem,
    WasteRecordCreate,
    WasteRecordResponse,
    WasteResponse,
    WasteSummaryItem,
    WasteSummaryResponse,
)
from app.services.audit import record_audit_event
from app.services.branches import get_restaurant_branch_or_404
from app.services.inventory import apply_stock_movement

MONEY_QUANT = Decimal("0.0001")


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def create_waste_entry(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: WasteRecordCreate,
    *,
    actor_email: str | None = None,
) -> WasteResponse:
    branch_name: str | None = None
    if payload.branch_id is not None:
        branch = get_restaurant_branch_or_404(
            session, restaurant_id, payload.branch_id, require_active=True
        )
        branch_name = branch.name

    ingredient: Ingredient | None = None
    if payload.ingredient_id is not None:
        ingredient = session.scalar(
            select(Ingredient).where(
                Ingredient.id == payload.ingredient_id,
                Ingredient.restaurant_id == restaurant_id,
            )
        )
        if ingredient is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Ingredient was not found in this restaurant.",
            )
        if payload.unit.strip().lower() != ingredient.unit.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Waste unit '{payload.unit}' must match ingredient unit "
                    f"'{ingredient.unit}'."
                ),
            )

    record = WasteRecord(
        restaurant_id=restaurant_id,
        created_by=user_id,
        branch_id=payload.branch_id,
        ingredient_id=payload.ingredient_id,
        business_date=payload.business_date,
        item_name=payload.item_name,
        quantity=_quantize(payload.quantity),
        unit=payload.unit,
        reason=payload.reason,
        waste_category=payload.waste_category,
    )
    session.add(record)
    session.flush()

    if payload.branch_id is not None and payload.ingredient_id is not None:
        apply_stock_movement(
            session,
            restaurant_id=restaurant_id,
            branch_id=payload.branch_id,
            ingredient_id=payload.ingredient_id,
            recorded_by_id=user_id,
            movement_type="waste",
            quantity_delta=-record.quantity,
            note=f"Waste: {record.reason}",
            waste_record_id=record.id,
        )

    estimated_cost = (
        _quantize(record.quantity * ingredient.unit_cost) if ingredient is not None else None
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="waste_record",
        entity_id=record.id,
        action="create",
        changes={
            "branch_id": str(record.branch_id) if record.branch_id else None,
            "ingredient_id": str(record.ingredient_id) if record.ingredient_id else None,
            "quantity": str(record.quantity),
            "estimated_cost": str(estimated_cost) if estimated_cost is not None else None,
        },
    )
    commit_session(session)
    session.refresh(record)
    return WasteResponse(
        id=record.id,
        business_date=record.business_date,
        item_name=record.item_name,
        quantity=record.quantity,
        unit=record.unit,
        reason=record.reason,
        waste_category=record.waste_category,  # type: ignore[arg-type]
        branch_id=record.branch_id,
        branch_name=branch_name,
        ingredient_id=record.ingredient_id,
        ingredient_name=ingredient.name if ingredient is not None else None,
        estimated_cost=estimated_cost,
    )


def list_waste_records(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    reason: str | None = None,
    limit: int = 200,
) -> list[WasteRecordResponse]:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    statement = (
        select(WasteRecord, Branch.name, Ingredient.name, Ingredient.unit_cost)
        .outerjoin(
            Branch,
            (Branch.id == WasteRecord.branch_id)
            & (Branch.restaurant_id == WasteRecord.restaurant_id),
        )
        .outerjoin(
            Ingredient,
            (Ingredient.id == WasteRecord.ingredient_id)
            & (Ingredient.restaurant_id == WasteRecord.restaurant_id),
        )
        .where(WasteRecord.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        statement = statement.where(WasteRecord.branch_id == branch_id)
    if start_date is not None:
        statement = statement.where(WasteRecord.business_date >= start_date)
    if end_date is not None:
        statement = statement.where(WasteRecord.business_date <= end_date)
    if reason and reason.strip():
        statement = statement.where(
            func.lower(WasteRecord.reason).contains(reason.strip().lower(), autoescape=True)
        )

    rows = session.execute(
        statement.order_by(WasteRecord.business_date.desc(), WasteRecord.created_at.desc()).limit(
            limit
        )
    ).all()
    return [
        WasteRecordResponse(
            id=rec.id,
            restaurant_id=rec.restaurant_id,
            branch_id=rec.branch_id,
            branch_name=branch_name,
            ingredient_id=rec.ingredient_id,
            ingredient_name=ing_name,
            business_date=rec.business_date,
            item_name=rec.item_name,
            quantity=rec.quantity,
            unit=rec.unit,
            reason=rec.reason,
            waste_category=rec.waste_category,  # type: ignore[arg-type]
            estimated_cost=_quantize(rec.quantity * unit_cost) if unit_cost is not None else None,
            created_at=rec.created_at,
        )
        for rec, branch_name, ing_name, unit_cost in rows
    ]


def calculate_waste_summary(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> WasteSummaryResponse:
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    conditions = [
        WasteRecord.restaurant_id == restaurant_id,
        WasteRecord.business_date >= start_date,
        WasteRecord.business_date <= end_date,
    ]
    if branch_id is not None:
        conditions.append(WasteRecord.branch_id == branch_id)

    rows = session.execute(
        select(
            WasteRecord.item_name,
            WasteRecord.unit,
            func.sum(WasteRecord.quantity),
            func.count(WasteRecord.id),
        )
        .where(*conditions)
        .group_by(WasteRecord.item_name, WasteRecord.unit)
        .order_by(WasteRecord.item_name, WasteRecord.unit)
    ).all()

    total_cost = session.scalar(
        select(
            func.coalesce(
                func.sum(WasteRecord.quantity * Ingredient.unit_cost), Decimal("0")
            )
        )
        .join(
            Ingredient,
            (Ingredient.id == WasteRecord.ingredient_id)
            & (Ingredient.restaurant_id == WasteRecord.restaurant_id),
        )
        .where(*conditions)
    )

    items = [
        WasteSummaryItem(
            item_name=item_name,
            unit=unit,
            wasted_quantity=quantity,
            record_count=count,
        )
        for item_name, unit, quantity, count in rows
    ]
    cat_rows = session.execute(
        select(
            WasteRecord.waste_category,
            func.sum(WasteRecord.quantity),
            func.coalesce(func.sum(WasteRecord.quantity * Ingredient.unit_cost), Decimal("0")),
            func.count(WasteRecord.id),
        )
        .outerjoin(
            Ingredient,
            (Ingredient.id == WasteRecord.ingredient_id)
            & (Ingredient.restaurant_id == WasteRecord.restaurant_id),
        )
        .where(*conditions)
        .group_by(WasteRecord.waste_category)
        .order_by(WasteRecord.waste_category)
    ).all()
    by_category = [
        WasteCategorySummaryItem(
            waste_category=str(cat),
            wasted_quantity=qty,
            waste_cost=_quantize(cost or Decimal("0")),
            record_count=cnt,
        )
        for cat, qty, cost, cnt in cat_rows
    ]
    return WasteSummaryResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        currency=currency,
        start_date=start_date,
        end_date=end_date,
        total_waste_cost=_quantize(total_cost or Decimal("0")),
        items=items,
        by_category=by_category,
    )
