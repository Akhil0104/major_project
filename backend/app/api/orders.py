from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.orders import (
    AuditListResponse,
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
    OrderCancelRequest,
    OrderCreate,
    OrderItemCreate,
    OrderItemUpdate,
    OrderListResponse,
    OrderResponse,
    OrderSummaryResponse,
    OrderUpdate,
)
from app.services.orders import (
    add_order_item_record,
    calculate_order_summary,
    cancel_order_record,
    complete_order_record,
    create_customer_record,
    create_order_record,
    delete_order_item_record,
    get_order_detail,
    list_customers,
    list_order_audit_events,
    list_orders,
    update_order_item_record,
    update_order_record,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}", tags=["orders"])

WRITE_ROLES = ("owner", "manager")


def _require_order_write_access(
    session: DatabaseSession, user_id: UUID, restaurant_id: UUID
) -> None:
    require_restaurant_role(
        session,
        user_id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot modify order or customer data.",
    )


@router.get("/customers", response_model=CustomerListResponse)
def list_restaurant_customers(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> CustomerListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return CustomerListResponse(items=list_customers(session, restaurant_id))


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    restaurant_id: UUID,
    payload: CustomerCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> CustomerResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return create_customer_record(session, restaurant_id, payload)


@router.get("/orders", response_model=OrderListResponse)
def list_restaurant_orders(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    status_filter: str | None = None,
    source: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> OrderListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return OrderListResponse(
        items=list_orders(
            session,
            restaurant_id,
            branch_id=branch_id,
            status_filter=status_filter,
            source_filter=source,
            start_date=start_date,
            end_date=end_date,
            search=search,
            limit=limit,
        )
    )


@router.get("/orders/summary", response_model=OrderSummaryResponse)
def get_orders_summary(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> OrderSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return calculate_order_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )


@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    restaurant_id: UUID,
    payload: OrderCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return create_order_record(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(
    restaurant_id: UUID,
    order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_order_detail(session, restaurant_id, order_id)


@router.get("/orders/{order_id}/audit", response_model=AuditListResponse)
def get_order_audit(
    restaurant_id: UUID,
    order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> AuditListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return AuditListResponse(items=list_order_audit_events(session, restaurant_id, order_id))


@router.patch("/orders/{order_id}", response_model=OrderResponse)
def update_order(
    restaurant_id: UUID,
    order_id: UUID,
    payload: OrderUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return update_order_record(
        session,
        restaurant_id,
        order_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post(
    "/orders/{order_id}/items",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_order_item(
    restaurant_id: UUID,
    order_id: UUID,
    payload: OrderItemCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return add_order_item_record(
        session,
        restaurant_id,
        order_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.patch("/orders/{order_id}/items/{order_item_id}", response_model=OrderResponse)
def update_order_item(
    restaurant_id: UUID,
    order_id: UUID,
    order_item_id: UUID,
    payload: OrderItemUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return update_order_item_record(
        session,
        restaurant_id,
        order_id,
        order_item_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.delete("/orders/{order_id}/items/{order_item_id}", response_model=OrderResponse)
def delete_order_item(
    restaurant_id: UUID,
    order_id: UUID,
    order_item_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return delete_order_item_record(
        session,
        restaurant_id,
        order_id,
        order_item_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/orders/{order_id}/complete", response_model=OrderResponse)
def complete_order(
    restaurant_id: UUID,
    order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return complete_order_record(
        session,
        restaurant_id,
        order_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    restaurant_id: UUID,
    order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    payload: OrderCancelRequest | None = None,
) -> OrderResponse:
    _require_order_write_access(session, current_user.id, restaurant_id)
    return cancel_order_record(
        session,
        restaurant_id,
        order_id,
        reason=payload.reason if payload is not None else None,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
