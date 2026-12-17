from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import InventoryAlert
from app.schemas.inventory_alerts import InventoryAlertListResponse, InventoryAlertResponse
from app.services.inventory_alerts import list_inventory_alerts, mark_inventory_alert_read
from app.services.restaurants import (
    get_membership_for_user,
    require_branch_access,
    require_restaurant_role,
)

router = APIRouter(
    prefix="/restaurants/{restaurant_id}/inventory-alerts",
    tags=["inventory-alerts"],
)

ALERT_ROLES = ("owner", "manager")


@router.get("", response_model=InventoryAlertListResponse)
def get_inventory_alerts(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    status_filter: Literal["open", "resolved", "all"] = Query(default="all", alias="status"),
) -> InventoryAlertListResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        ALERT_ROLES,
        detail="Only restaurant owners and managers can view operational inventory alerts.",
    )
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    effective_branch_id = branch_id
    if membership.branch_id is not None:
        if branch_id is not None and branch_id != membership.branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role is restricted to an assigned branch.",
            )
        effective_branch_id = membership.branch_id

    return list_inventory_alerts(
        session,
        restaurant_id,
        branch_id=effective_branch_id,
        status_filter=status_filter,
    )


@router.post("/{alert_id}/read", response_model=InventoryAlertResponse)
def mark_alert_as_read(
    restaurant_id: UUID,
    alert_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> InventoryAlertResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        ALERT_ROLES,
        detail="Only restaurant owners and managers can update inventory alerts.",
    )
    alert = session.scalar(
        select(InventoryAlert).where(
            InventoryAlert.id == alert_id,
            InventoryAlert.restaurant_id == restaurant_id,
        )
    )
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory alert was not found.",
        )
    require_branch_access(session, current_user.id, restaurant_id, alert.branch_id)
    return mark_inventory_alert_read(session, restaurant_id, alert_id)
