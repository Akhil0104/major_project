from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.inventory import InventoryTransactionListResponse
from app.schemas.orders import AuditListResponse
from app.schemas.procurement import (
    ProcurementAnalyticsResponse,
    PurchaseOrderCreate,
    PurchaseOrderListResponse,
    PurchaseOrderReceiveRequest,
    PurchaseOrderRejectRequest,
    PurchaseOrderResponse,
    PurchaseOrderUpdate,
    ReorderSuggestionsResponse,
    SupplierCreate,
    SupplierIngredientCreate,
    SupplierIngredientListResponse,
    SupplierIngredientResponse,
    SupplierIngredientUpdate,
    SupplierListResponse,
    SupplierResponse,
    SupplierUpdate,
)
from app.services.procurement import (
    approve_purchase_order_record,
    cancel_purchase_order_record,
    create_purchase_order_record,
    create_supplier_catalog_item,
    create_supplier_record,
    delete_supplier_catalog_item,
    get_purchase_order_detail,
    list_ingredient_suppliers,
    list_purchase_order_audit_events,
    list_purchase_order_receipts,
    list_purchase_orders,
    list_supplier_catalog,
    list_suppliers,
    receive_purchase_order_items,
    reject_purchase_order_record,
    request_approval_purchase_order_record,
    submit_purchase_order_record,
    update_purchase_order_record,
    update_supplier_catalog_item,
    update_supplier_record,
)
from app.services.procurement_analytics import (
    get_branch_reorder_suggestions,
    get_procurement_analytics,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}", tags=["procurement"])
WRITE_ROLES = ("owner", "manager")


def _require_procurement_write_access(
    session: DatabaseSession, user_id: UUID, restaurant_id: UUID
) -> None:
    require_restaurant_role(
        session,
        user_id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot modify supplier or purchase order data.",
    )


@router.get("/suppliers", response_model=SupplierListResponse)
def get_suppliers(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    active_only: bool = False,
    search: str | None = None,
) -> SupplierListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return SupplierListResponse(
        items=list_suppliers(session, restaurant_id, active_only=active_only, search=search)
    )


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    restaurant_id: UUID,
    payload: SupplierCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return create_supplier_record(session, restaurant_id, payload)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    restaurant_id: UUID,
    supplier_id: UUID,
    payload: SupplierUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return update_supplier_record(session, restaurant_id, supplier_id, payload)


@router.get(
    "/suppliers/{supplier_id}/ingredients",
    response_model=SupplierIngredientListResponse,
)
def get_supplier_catalog(
    restaurant_id: UUID,
    supplier_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierIngredientListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return SupplierIngredientListResponse(
        items=list_supplier_catalog(session, restaurant_id, supplier_id)
    )


@router.post(
    "/suppliers/{supplier_id}/ingredients",
    response_model=SupplierIngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_supplier_catalog_item(
    restaurant_id: UUID,
    supplier_id: UUID,
    payload: SupplierIngredientCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierIngredientResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return create_supplier_catalog_item(session, restaurant_id, supplier_id, payload)


@router.patch(
    "/suppliers/{supplier_id}/ingredients/{catalog_id}",
    response_model=SupplierIngredientResponse,
)
def edit_supplier_catalog_item(
    restaurant_id: UUID,
    supplier_id: UUID,
    catalog_id: UUID,
    payload: SupplierIngredientUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierIngredientResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return update_supplier_catalog_item(
        session, restaurant_id, supplier_id, catalog_id, payload
    )


@router.delete(
    "/suppliers/{supplier_id}/ingredients/{catalog_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_supplier_catalog_item(
    restaurant_id: UUID,
    supplier_id: UUID,
    catalog_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> None:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    delete_supplier_catalog_item(session, restaurant_id, supplier_id, catalog_id)


@router.get(
    "/ingredients/{ingredient_id}/suppliers",
    response_model=SupplierIngredientListResponse,
)
def get_ingredient_suppliers(
    restaurant_id: UUID,
    ingredient_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> SupplierIngredientListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return SupplierIngredientListResponse(
        items=list_ingredient_suppliers(session, restaurant_id, ingredient_id)
    )


@router.get("/purchase-orders", response_model=PurchaseOrderListResponse)
def get_purchase_orders(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    status_filter: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> PurchaseOrderListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return PurchaseOrderListResponse(
        items=list_purchase_orders(
            session,
            restaurant_id,
            branch_id=branch_id,
            status_filter=status_filter,
            limit=limit,
        )
    )


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_purchase_order(
    restaurant_id: UUID,
    payload: PurchaseOrderCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return create_purchase_order_record(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.get("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderResponse)
def get_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_purchase_order_detail(session, restaurant_id, purchase_order_id)


@router.patch("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderResponse)
def update_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    payload: PurchaseOrderUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return update_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post(
    "/purchase-orders/{purchase_order_id}/request-approval",
    response_model=PurchaseOrderResponse,
)
def request_approval_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return request_approval_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post(
    "/purchase-orders/{purchase_order_id}/approve",
    response_model=PurchaseOrderResponse,
)
def approve_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return approve_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post(
    "/purchase-orders/{purchase_order_id}/reject",
    response_model=PurchaseOrderResponse,
)
def reject_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    payload: PurchaseOrderRejectRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return reject_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/purchase-orders/{purchase_order_id}/submit", response_model=PurchaseOrderResponse)
def submit_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return submit_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/purchase-orders/{purchase_order_id}/cancel", response_model=PurchaseOrderResponse)
def cancel_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return cancel_purchase_order_record(
        session,
        restaurant_id,
        purchase_order_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/purchase-orders/{purchase_order_id}/receive", response_model=PurchaseOrderResponse)
def receive_purchase_order(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    payload: PurchaseOrderReceiveRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> PurchaseOrderResponse:
    _require_procurement_write_access(session, current_user.id, restaurant_id)
    return receive_purchase_order_items(
        session,
        restaurant_id,
        purchase_order_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.get("/purchase-orders/{purchase_order_id}/audit", response_model=AuditListResponse)
def get_purchase_order_audit(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> AuditListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return AuditListResponse(
        items=list_purchase_order_audit_events(session, restaurant_id, purchase_order_id)
    )


@router.get(
    "/purchase-orders/{purchase_order_id}/receipts",
    response_model=InventoryTransactionListResponse,
)
def get_purchase_order_receipts(
    restaurant_id: UUID,
    purchase_order_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> InventoryTransactionListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return InventoryTransactionListResponse(
        items=list_purchase_order_receipts(session, restaurant_id, purchase_order_id)
    )


@router.get("/procurement/analytics", response_model=ProcurementAnalyticsResponse)
def read_procurement_analytics(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ProcurementAnalyticsResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_procurement_analytics(
        session,
        restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/procurement/reorder-suggestions", response_model=ReorderSuggestionsResponse)
def read_reorder_suggestions(
    restaurant_id: UUID,
    branch_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ReorderSuggestionsResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_branch_reorder_suggestions(session, restaurant_id, branch_id)
