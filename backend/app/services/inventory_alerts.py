"""Automatic low-stock alert evaluation and management."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Branch, Ingredient, InventoryAlert
from app.schemas.inventory_alerts import InventoryAlertListResponse, InventoryAlertResponse

LOW_STOCK_MAX = Decimal("5")
CRITICAL_STOCK_MAX = Decimal("2")


def classify_stock_level(quantity: Decimal) -> tuple[str, str] | None:
    """Return (alert_level, severity) for quantities <= 5, else None."""
    if quantity <= Decimal("0"):
        return ("OUT_OF_STOCK", "critical")
    if quantity <= CRITICAL_STOCK_MAX:
        return ("CRITICAL_STOCK", "critical")
    if quantity <= LOW_STOCK_MAX:
        return ("LOW_STOCK_WARNING", "warning")
    return None


def evaluate_branch_stock_alert(
    session: Session,
    *,
    restaurant_id: UUID,
    branch_id: UUID,
    ingredient: Ingredient,
    new_quantity: Decimal,
    now: datetime | None = None,
) -> InventoryAlert | None:
    """Create, escalate, or resolve an InventoryAlert after a stock movement."""
    ts = now or datetime.now(UTC)
    classification = classify_stock_level(new_quantity)
    open_alert = session.scalar(
        select(InventoryAlert).where(
            InventoryAlert.restaurant_id == restaurant_id,
            InventoryAlert.branch_id == branch_id,
            InventoryAlert.ingredient_id == ingredient.id,
            InventoryAlert.status == "open",
        )
    )

    if classification is None:
        if open_alert is not None:
            open_alert.current_quantity = new_quantity
            open_alert.status = "resolved"
            open_alert.resolved_at = ts
            open_alert.updated_at = ts
        return open_alert

    alert_level, severity = classification
    if open_alert is not None:
        escalated = (
            open_alert.alert_level == "LOW_STOCK_WARNING"
            and alert_level in {"CRITICAL_STOCK", "OUT_OF_STOCK"}
        ) or (open_alert.alert_level == "CRITICAL_STOCK" and alert_level == "OUT_OF_STOCK")
        open_alert.ingredient_name = ingredient.name
        open_alert.unit = ingredient.unit
        open_alert.current_quantity = new_quantity
        open_alert.alert_level = alert_level
        open_alert.severity = severity
        open_alert.updated_at = ts
        if escalated:
            open_alert.is_read = False
            open_alert.read_at = None
        return open_alert

    created = InventoryAlert(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        ingredient_id=ingredient.id,
        ingredient_name=ingredient.name,
        unit=ingredient.unit,
        current_quantity=new_quantity,
        alert_level=alert_level,
        severity=severity,
        status="open",
        is_read=False,
        triggered_at=ts,
        updated_at=ts,
    )
    session.add(created)
    return created


def list_inventory_alerts(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    status_filter: str = "all",
) -> InventoryAlertListResponse:
    stmt = (
        select(InventoryAlert, Branch.name)
        .join(Branch, Branch.id == InventoryAlert.branch_id)
        .where(InventoryAlert.restaurant_id == restaurant_id)
        .order_by(InventoryAlert.triggered_at.desc())
    )
    if branch_id is not None:
        stmt = stmt.where(InventoryAlert.branch_id == branch_id)
    if status_filter in {"open", "resolved"}:
        stmt = stmt.where(InventoryAlert.status == status_filter)

    rows = list(session.execute(stmt).all())
    items = [
        InventoryAlertResponse(
            id=alert.id,
            restaurant_id=alert.restaurant_id,
            branch_id=alert.branch_id,
            branch_name=branch_name,
            ingredient_id=alert.ingredient_id,
            ingredient_name=alert.ingredient_name,
            unit=alert.unit,
            current_quantity=alert.current_quantity,
            alert_level=alert.alert_level,  # type: ignore[arg-type]
            severity=alert.severity,  # type: ignore[arg-type]
            status=alert.status,  # type: ignore[arg-type]
            is_read=alert.is_read,
            read_at=alert.read_at,
            triggered_at=alert.triggered_at,
            updated_at=alert.updated_at,
            resolved_at=alert.resolved_at,
        )
        for alert, branch_name in rows
    ]

    count_stmt = select(InventoryAlert).where(
        InventoryAlert.restaurant_id == restaurant_id,
        InventoryAlert.status == "open",
    )
    if branch_id is not None:
        count_stmt = count_stmt.where(InventoryAlert.branch_id == branch_id)
    open_alerts = list(session.scalars(count_stmt).all())
    open_count = len(open_alerts)
    unread_count = sum(1 for a in open_alerts if not a.is_read)

    return InventoryAlertListResponse(
        items=items,
        open_count=open_count,
        unread_count=unread_count,
    )


def mark_inventory_alert_read(
    session: Session,
    restaurant_id: UUID,
    alert_id: UUID,
) -> InventoryAlertResponse:
    row = session.execute(
        select(InventoryAlert, Branch.name)
        .join(Branch, Branch.id == InventoryAlert.branch_id)
        .where(
            InventoryAlert.id == alert_id,
            InventoryAlert.restaurant_id == restaurant_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory alert was not found.",
        )
    alert, branch_name = row
    if not alert.is_read:
        now = datetime.now(UTC)
        alert.is_read = True
        alert.read_at = now
        alert.updated_at = now
        session.commit()
        session.refresh(alert)
    return InventoryAlertResponse(
        id=alert.id,
        restaurant_id=alert.restaurant_id,
        branch_id=alert.branch_id,
        branch_name=branch_name,
        ingredient_id=alert.ingredient_id,
        ingredient_name=alert.ingredient_name,
        unit=alert.unit,
        current_quantity=alert.current_quantity,
        alert_level=alert.alert_level,  # type: ignore[arg-type]
        severity=alert.severity,  # type: ignore[arg-type]
        status=alert.status,  # type: ignore[arg-type]
        is_read=alert.is_read,
        read_at=alert.read_at,
        triggered_at=alert.triggered_at,
        updated_at=alert.updated_at,
        resolved_at=alert.resolved_at,
    )
