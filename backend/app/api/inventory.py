from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.inventory import (
    BranchStockItemResponse,
    BranchStockSummaryResponse,
    BranchStockThresholdUpdate,
    InventoryTransactionCreate,
    InventoryTransactionListResponse,
    InventoryTransactionResponse,
    StockCountCreate,
    StockTransferCreate,
    StockTransferResponse,
)
from app.services.inventory import (
    get_branch_inventory,
    list_inventory_transactions,
    record_stock_adjustment,
    record_stock_count,
    record_stock_transfer,
    update_branch_stock_thresholds,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/inventory", tags=["inventory"])
WRITE_ROLES = ("owner", "manager")


def _require_inventory_write_access(
    session: DatabaseSession, user_id: UUID, restaurant_id: UUID
) -> None:
    require_restaurant_role(
        session,
        user_id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot modify inventory data.",
    )


@router.get("", response_model=BranchStockSummaryResponse)
def list_inventory(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    search: str | None = None,
    low_stock_only: bool = False,
) -> BranchStockSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_branch_inventory(
        session,
        restaurant_id,
        branch_id=branch_id,
        search=search,
        low_stock_only=low_stock_only,
    )


@router.patch(
    "/branches/{branch_id}/ingredients/{ingredient_id}/thresholds",
    response_model=BranchStockItemResponse,
)
def update_thresholds(
    restaurant_id: UUID,
    branch_id: UUID,
    ingredient_id: UUID,
    payload: BranchStockThresholdUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> BranchStockItemResponse:
    _require_inventory_write_access(session, current_user.id, restaurant_id)
    return update_branch_stock_thresholds(
        session,
        restaurant_id,
        branch_id,
        ingredient_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.get("/transactions", response_model=InventoryTransactionListResponse)
def get_inventory_transactions(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    ingredient_id: UUID | None = None,
    movement_type: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> InventoryTransactionListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return InventoryTransactionListResponse(
        items=list_inventory_transactions(
            session,
            restaurant_id,
            branch_id=branch_id,
            ingredient_id=ingredient_id,
            movement_type=movement_type,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
    )


@router.post(
    "/adjustments",
    response_model=InventoryTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_adjustment(
    restaurant_id: UUID,
    payload: InventoryTransactionCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> InventoryTransactionResponse:
    _require_inventory_write_access(session, current_user.id, restaurant_id)
    return record_stock_adjustment(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.post(
    "/counts",
    response_model=InventoryTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_count(
    restaurant_id: UUID,
    payload: StockCountCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> InventoryTransactionResponse:
    _require_inventory_write_access(session, current_user.id, restaurant_id)
    return record_stock_count(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.post(
    "/transfers",
    response_model=StockTransferResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_transfer(
    restaurant_id: UUID,
    payload: StockTransferCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> StockTransferResponse:
    _require_inventory_write_access(session, current_user.id, restaurant_id)
    return record_stock_transfer(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )
