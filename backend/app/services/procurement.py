from collections import defaultdict
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    Expense,
    Ingredient,
    InventoryTransaction,
    PurchaseOrder,
    PurchaseOrderItem,
    Restaurant,
    Supplier,
    SupplierIngredient,
)
from app.db.session import commit_session
from app.schemas.inventory import InventoryTransactionResponse
from app.schemas.orders import AuditRecordResponse
from app.schemas.procurement import (
    PurchaseOrderCreate,
    PurchaseOrderItemResponse,
    PurchaseOrderReceiveRequest,
    PurchaseOrderRejectRequest,
    PurchaseOrderResponse,
    PurchaseOrderUpdate,
    SupplierCreate,
    SupplierIngredientCreate,
    SupplierIngredientResponse,
    SupplierIngredientUpdate,
    SupplierResponse,
    SupplierUpdate,
)
from app.services.audit import list_entity_audit_records, record_audit_event
from app.services.branches import get_restaurant_branch_or_404
from app.services.inventory import apply_stock_movement

MONEY_QUANT = Decimal("0.0001")
VALID_PO_STATUSES = {
    "draft",
    "pending_approval",
    "approved",
    "rejected",
    "submitted",
    "ordered",
    "partially_received",
    "received",
    "cancelled",
}


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def list_suppliers(
    session: Session,
    restaurant_id: UUID,
    *,
    active_only: bool = False,
    search: str | None = None,
) -> list[SupplierResponse]:
    statement = select(Supplier).where(Supplier.restaurant_id == restaurant_id)
    if active_only:
        statement = statement.where(Supplier.is_active.is_(True))
    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            func.lower(Supplier.name).contains(normalized_search, autoescape=True)
        )
    rows = session.scalars(statement.order_by(func.lower(Supplier.name).asc())).all()
    return [SupplierResponse.model_validate(row) for row in rows]


def create_supplier_record(
    session: Session,
    restaurant_id: UUID,
    payload: SupplierCreate,
) -> SupplierResponse:
    duplicate = session.scalar(
        select(Supplier.id).where(
            Supplier.restaurant_id == restaurant_id,
            func.lower(Supplier.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A supplier with this name already exists.",
        )
    supplier = Supplier(
        restaurant_id=restaurant_id,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
    )
    session.add(supplier)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A supplier with this name already exists.",
        ) from None
    session.refresh(supplier)
    return SupplierResponse.model_validate(supplier)


def update_supplier_record(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
    payload: SupplierUpdate,
) -> SupplierResponse:
    supplier = session.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.restaurant_id == restaurant_id,
        )
    )
    if supplier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier was not found.",
        )
    if "name" in payload.model_fields_set and payload.name is not None:
        duplicate = session.scalar(
            select(Supplier.id).where(
                Supplier.restaurant_id == restaurant_id,
                func.lower(Supplier.name) == payload.name.lower(),
                Supplier.id != supplier.id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A supplier with this name already exists.",
            )
        supplier.name = payload.name
    if "email" in payload.model_fields_set:
        supplier.email = payload.email
    if "phone" in payload.model_fields_set:
        supplier.phone = payload.phone
    if "is_active" in payload.model_fields_set and payload.is_active is not None:
        supplier.is_active = payload.is_active
    supplier.updated_at = datetime.now(UTC)

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A supplier with this name already exists.",
        ) from None
    session.refresh(supplier)
    return SupplierResponse.model_validate(supplier)


def _received_by_po_item(
    session: Session,
    restaurant_id: UUID,
    po_item_ids: list[UUID],
) -> dict[UUID, Decimal]:
    if not po_item_ids:
        return {}
    rows = session.execute(
        select(
            InventoryTransaction.purchase_order_item_id,
            func.coalesce(func.sum(InventoryTransaction.quantity_delta), Decimal("0")),
        )
        .where(
            InventoryTransaction.restaurant_id == restaurant_id,
            InventoryTransaction.movement_type == "purchase_receipt",
            InventoryTransaction.purchase_order_item_id.in_(po_item_ids),
        )
        .group_by(InventoryTransaction.purchase_order_item_id)
    ).all()
    return {item_id: _quantize(qty) for item_id, qty in rows if item_id is not None}


def _serialize_purchase_order(
    session: Session,
    po: PurchaseOrder,
    branch_name: str,
    supplier_name: str,
    item_rows: list[tuple[PurchaseOrderItem, str, str]],
) -> PurchaseOrderResponse:
    received_map = _received_by_po_item(
        session, po.restaurant_id, [item.id for item, _, _ in item_rows]
    )
    items: list[PurchaseOrderItemResponse] = []
    total_cost = Decimal("0")
    for item, ing_name, ing_unit in item_rows:
        received_qty = received_map.get(item.id, Decimal("0.0000"))
        remaining_qty = max(_quantize(item.quantity_ordered - received_qty), Decimal("0.0000"))
        total_cost += _quantize(item.quantity_ordered * item.unit_cost)
        items.append(
            PurchaseOrderItemResponse(
                id=item.id,
                restaurant_id=item.restaurant_id,
                purchase_order_id=item.purchase_order_id,
                ingredient_id=item.ingredient_id,
                quantity_ordered=item.quantity_ordered,
                unit_cost=item.unit_cost,
                created_at=item.created_at,
                ingredient_name=ing_name,
                unit=ing_unit,
                quantity_received=received_qty,
                remaining_quantity=remaining_qty,
            )
        )
    tax_amt = _quantize(po.tax_amount or Decimal("0"))
    return PurchaseOrderResponse(
        id=po.id,
        restaurant_id=po.restaurant_id,
        branch_id=po.branch_id,
        supplier_id=po.supplier_id,
        status=po.status,  # type: ignore[arg-type]
        currency=po.currency,
        tax_amount=tax_amt,
        payment_status=po.payment_status,  # type: ignore[arg-type]
        ordered_at=po.ordered_at,
        expected_at=po.expected_at,
        received_at=po.received_at,
        approved_at=po.approved_at,
        rejection_reason=po.rejection_reason,
        notes=po.notes,
        created_at=po.created_at,
        updated_at=po.updated_at,
        items=items,
        branch_name=branch_name,
        supplier_name=supplier_name,
        total_ordered_cost=_quantize(total_cost),
        total_amount=_quantize(total_cost + tax_amt),
    )


def _get_po_context_or_404(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
) -> tuple[PurchaseOrder, str, str, list[tuple[PurchaseOrderItem, str, str]]]:
    row = session.execute(
        select(PurchaseOrder, Branch.name, Supplier.name)
        .join(
            Branch,
            (Branch.id == PurchaseOrder.branch_id)
            & (Branch.restaurant_id == PurchaseOrder.restaurant_id),
        )
        .join(
            Supplier,
            (Supplier.id == PurchaseOrder.supplier_id)
            & (Supplier.restaurant_id == PurchaseOrder.restaurant_id),
        )
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    po, branch_name, supplier_name = row
    item_rows = [
        (item, ing_name, ing_unit)
        for item, ing_name, ing_unit in session.execute(
            select(PurchaseOrderItem, Ingredient.name, Ingredient.unit)
            .join(
                Ingredient,
                (Ingredient.id == PurchaseOrderItem.ingredient_id)
                & (Ingredient.restaurant_id == PurchaseOrderItem.restaurant_id),
            )
            .where(
                PurchaseOrderItem.restaurant_id == restaurant_id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
            .order_by(PurchaseOrderItem.created_at.asc(), PurchaseOrderItem.id.asc())
        ).all()
    ]
    return po, branch_name, supplier_name, item_rows


def list_purchase_orders(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    status_filter: str | None = None,
    limit: int = 200,
) -> list[PurchaseOrderResponse]:
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    normalized_status = status_filter.strip().lower() if status_filter else None
    if normalized_status and normalized_status not in VALID_PO_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid purchase order status filter.",
        )

    statement = (
        select(PurchaseOrder, Branch.name, Supplier.name)
        .join(
            Branch,
            (Branch.id == PurchaseOrder.branch_id)
            & (Branch.restaurant_id == PurchaseOrder.restaurant_id),
        )
        .join(
            Supplier,
            (Supplier.id == PurchaseOrder.supplier_id)
            & (Supplier.restaurant_id == PurchaseOrder.restaurant_id),
        )
        .where(PurchaseOrder.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        statement = statement.where(PurchaseOrder.branch_id == branch_id)
    if normalized_status:
        statement = statement.where(PurchaseOrder.status == normalized_status)

    po_rows = session.execute(
        statement.order_by(PurchaseOrder.ordered_at.desc()).limit(limit)
    ).all()
    if not po_rows:
        return []

    po_ids = [po.id for po, _, _ in po_rows]
    items_by_po: dict[UUID, list[tuple[PurchaseOrderItem, str, str]]] = defaultdict(list)
    for item, ing_name, ing_unit in session.execute(
        select(PurchaseOrderItem, Ingredient.name, Ingredient.unit)
        .join(
            Ingredient,
            (Ingredient.id == PurchaseOrderItem.ingredient_id)
            & (Ingredient.restaurant_id == PurchaseOrderItem.restaurant_id),
        )
        .where(
            PurchaseOrderItem.restaurant_id == restaurant_id,
            PurchaseOrderItem.purchase_order_id.in_(po_ids),
        )
        .order_by(PurchaseOrderItem.created_at.asc(), PurchaseOrderItem.id.asc())
    ).all():
        items_by_po[item.purchase_order_id].append((item, ing_name, ing_unit))

    return [
        _serialize_purchase_order(session, po, branch_name, supplier_name, items_by_po[po.id])
        for po, branch_name, supplier_name in po_rows
    ]


def get_purchase_order_detail(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
) -> PurchaseOrderResponse:
    po, branch_name, supplier_name, item_rows = _get_po_context_or_404(
        session, restaurant_id, po_id
    )
    return _serialize_purchase_order(session, po, branch_name, supplier_name, item_rows)


def create_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: PurchaseOrderCreate,
    *,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Create a draft purchase order without modifying inventory stock."""
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    branch = get_restaurant_branch_or_404(
        session, restaurant_id, payload.branch_id, require_active=True
    )
    supplier = session.scalar(
        select(Supplier).where(
            Supplier.id == payload.supplier_id,
            Supplier.restaurant_id == restaurant_id,
        )
    )
    if supplier is None or not supplier.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Active supplier was not found in this restaurant.",
        )

    ing_ids = {line.ingredient_id for line in payload.items}
    ingredients = list(
        session.scalars(
            select(Ingredient).where(
                Ingredient.restaurant_id == restaurant_id,
                Ingredient.id.in_(ing_ids),
            )
        ).all()
    )
    if len(ingredients) != len(ing_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Every purchase order item must reference an ingredient in this restaurant.",
        )

    now = datetime.now(UTC)
    po = PurchaseOrder(
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        supplier_id=supplier.id,
        created_by_id=user_id,
        status="draft",
        currency=restaurant.currency,
        tax_amount=_quantize(payload.tax_amount),
        payment_status=payload.payment_status,
        ordered_at=now,
        expected_at=payload.expected_at,
        notes=payload.notes,
        created_at=now,
        updated_at=now,
    )
    session.add(po)
    session.flush()

    session.add_all(
        [
            PurchaseOrderItem(
                restaurant_id=restaurant_id,
                purchase_order_id=po.id,
                ingredient_id=line.ingredient_id,
                quantity_ordered=_quantize(line.quantity_ordered),
                unit_cost=_quantize(line.unit_cost),
                created_at=now,
            )
            for line in payload.items
        ]
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="create",
        changes={
            "branch_id": str(branch.id),
            "supplier_id": str(supplier.id),
            "item_count": len(payload.items),
        },
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def request_approval_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Move a draft purchase order to pending_approval without modifying stock."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft purchase orders can be sent for approval.",
        )
    po.status = "pending_approval"
    po.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="request_approval",
        changes=None,
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def submit_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Submit a draft purchase order to the supplier without modifying stock."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status not in {"draft", "approved", "ordered"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or approved purchase orders can be submitted.",
        )
    po.status = "submitted"
    po.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="submit",
        changes=None,
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def cancel_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status not in {"draft", "pending_approval", "approved", "submitted", "ordered"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only draft, pending approval, approved, or submitted purchase orders "
                "can be cancelled."
            ),
        )
    po.status = "cancelled"
    po.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="cancel",
        changes=None,
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def receive_purchase_order_items(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    payload: PurchaseOrderReceiveRequest,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Confirm receipt of PO items (partial or full) and record purchase_receipt stock movements."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status not in {"submitted", "ordered", "partially_received"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only submitted, ordered, or partially received purchase orders can be received."
            ),
        )

    po_items = list(
        session.scalars(
            select(PurchaseOrderItem).where(
                PurchaseOrderItem.restaurant_id == restaurant_id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
        ).all()
    )
    po_item_map = {item.id: item for item in po_items}
    received_map = _received_by_po_item(session, restaurant_id, list(po_item_map.keys()))

    requested_totals: dict[UUID, Decimal] = defaultdict(Decimal)
    for req_line in payload.items:
        if req_line.purchase_order_item_id not in po_item_map:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Purchase order item was not found on this purchase order.",
            )
        requested_totals[req_line.purchase_order_item_id] += req_line.quantity_received

    for item_id, req_qty in requested_totals.items():
        po_item = po_item_map[item_id]
        already = received_map.get(item_id, Decimal("0"))
        remaining = _quantize(po_item.quantity_ordered - already)
        if req_qty > remaining:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Received quantity ({req_qty}) exceeds remaining ordered quantity "
                    f"({remaining})."
                ),
            )

    receipt_expense_total = Decimal("0")
    for req_line in payload.items:
        po_item = po_item_map[req_line.purchase_order_item_id]
        apply_stock_movement(
            session,
            restaurant_id=restaurant_id,
            branch_id=po.branch_id,
            ingredient_id=po_item.ingredient_id,
            recorded_by_id=actor_id,
            movement_type="purchase_receipt",
            quantity_delta=req_line.quantity_received,
            note=req_line.note or payload.note or "Purchase order receipt",
            purchase_order_item_id=po_item.id,
        )
        received_map[po_item.id] = received_map.get(po_item.id, Decimal("0")) + (
            req_line.quantity_received
        )
        receipt_expense_total += req_line.quantity_received * po_item.unit_cost

    all_received = all(
        received_map.get(item.id, Decimal("0")) >= item.quantity_ordered for item in po_items
    )
    now = datetime.now(UTC)
    po.status = "received" if all_received else "partially_received"
    if all_received:
        po.received_at = now
        if po.tax_amount and po.tax_amount > 0:
            existing_po_expense_tax = session.scalar(
                select(Expense.id).where(
                    Expense.restaurant_id == restaurant_id,
                    Expense.purchase_order_id == po.id,
                    Expense.voided_at.is_(None),
                )
            )
            if existing_po_expense_tax is None:
                receipt_expense_total += po.tax_amount
    po.updated_at = now

    if receipt_expense_total > 0:
        session.add(
            Expense(
                restaurant_id=restaurant_id,
                branch_id=po.branch_id,
                created_by_id=actor_id,
                category="Ingredients & Procurement",
                amount=_quantize(receipt_expense_total),
                currency=po.currency,
                expense_date=now.date(),
                description=f"Procurement stock receipt for PO #{str(po.id)[:8]}",
                receipt_reference=f"PO:{str(po.id)[:8]}",
                purchase_order_id=po.id,
            )
        )

    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="receive",
        changes={
            "status": po.status,
            "received_lines": len(payload.items),
        },
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)



def _get_supplier_or_404(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
) -> Supplier:
    supplier = session.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.restaurant_id == restaurant_id,
        )
    )
    if supplier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier was not found.",
        )
    return supplier


def _serialize_supplier_catalog_row(
    entry: SupplierIngredient,
    supplier_name: str,
    ingredient_name: str,
    ingredient_unit: str,
) -> SupplierIngredientResponse:
    return SupplierIngredientResponse(
        id=entry.id,
        restaurant_id=entry.restaurant_id,
        supplier_id=entry.supplier_id,
        ingredient_id=entry.ingredient_id,
        supplier_sku=entry.supplier_sku,
        purchase_unit=entry.purchase_unit,
        unit_price=entry.unit_price,
        min_order_quantity=entry.min_order_quantity,
        lead_time_days=entry.lead_time_days,
        is_preferred=entry.is_preferred,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
        supplier_name=supplier_name,
        ingredient_name=ingredient_name,
        ingredient_unit=ingredient_unit,
    )


def list_supplier_catalog(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
) -> list[SupplierIngredientResponse]:
    supplier = _get_supplier_or_404(session, restaurant_id, supplier_id)
    rows = session.execute(
        select(SupplierIngredient, Ingredient.name, Ingredient.unit)
        .join(
            Ingredient,
            (Ingredient.id == SupplierIngredient.ingredient_id)
            & (Ingredient.restaurant_id == SupplierIngredient.restaurant_id),
        )
        .where(
            SupplierIngredient.restaurant_id == restaurant_id,
            SupplierIngredient.supplier_id == supplier.id,
        )
        .order_by(func.lower(Ingredient.name).asc())
    ).all()
    return [
        _serialize_supplier_catalog_row(entry, supplier.name, ing_name, ing_unit)
        for entry, ing_name, ing_unit in rows
    ]


def list_ingredient_suppliers(
    session: Session,
    restaurant_id: UUID,
    ingredient_id: UUID,
) -> list[SupplierIngredientResponse]:
    ingredient = session.scalar(
        select(Ingredient).where(
            Ingredient.id == ingredient_id,
            Ingredient.restaurant_id == restaurant_id,
        )
    )
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient was not found.",
        )
    rows = session.execute(
        select(SupplierIngredient, Supplier.name)
        .join(
            Supplier,
            (Supplier.id == SupplierIngredient.supplier_id)
            & (Supplier.restaurant_id == SupplierIngredient.restaurant_id),
        )
        .where(
            SupplierIngredient.restaurant_id == restaurant_id,
            SupplierIngredient.ingredient_id == ingredient.id,
        )
        .order_by(
            SupplierIngredient.is_preferred.desc(),
            SupplierIngredient.unit_price.asc(),
        )
    ).all()
    return [
        _serialize_supplier_catalog_row(entry, sup_name, ingredient.name, ingredient.unit)
        for entry, sup_name in rows
    ]


def create_supplier_catalog_item(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
    payload: SupplierIngredientCreate,
) -> SupplierIngredientResponse:
    supplier = _get_supplier_or_404(session, restaurant_id, supplier_id)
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

    existing = session.scalar(
        select(SupplierIngredient.id).where(
            SupplierIngredient.restaurant_id == restaurant_id,
            SupplierIngredient.supplier_id == supplier.id,
            SupplierIngredient.ingredient_id == ingredient.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ingredient is already in the supplier catalog.",
        )

    if payload.is_preferred:
        for other in session.scalars(
            select(SupplierIngredient).where(
                SupplierIngredient.restaurant_id == restaurant_id,
                SupplierIngredient.ingredient_id == ingredient.id,
                SupplierIngredient.is_preferred.is_(True),
            )
        ).all():
            other.is_preferred = False

    now = datetime.now(UTC)
    entry = SupplierIngredient(
        restaurant_id=restaurant_id,
        supplier_id=supplier.id,
        ingredient_id=ingredient.id,
        supplier_sku=payload.supplier_sku,
        purchase_unit=payload.purchase_unit,
        unit_price=_quantize(payload.unit_price),
        min_order_quantity=_quantize(payload.min_order_quantity),
        lead_time_days=payload.lead_time_days,
        is_preferred=payload.is_preferred,
        created_at=now,
        updated_at=now,
    )
    session.add(entry)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ingredient is already in the supplier catalog.",
        ) from None
    session.refresh(entry)
    return _serialize_supplier_catalog_row(
        entry, supplier.name, ingredient.name, ingredient.unit
    )


def update_supplier_catalog_item(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
    catalog_id: UUID,
    payload: SupplierIngredientUpdate,
) -> SupplierIngredientResponse:
    supplier = _get_supplier_or_404(session, restaurant_id, supplier_id)
    row = session.execute(
        select(SupplierIngredient, Ingredient.name, Ingredient.unit)
        .join(
            Ingredient,
            (Ingredient.id == SupplierIngredient.ingredient_id)
            & (Ingredient.restaurant_id == SupplierIngredient.restaurant_id),
        )
        .where(
            SupplierIngredient.id == catalog_id,
            SupplierIngredient.restaurant_id == restaurant_id,
            SupplierIngredient.supplier_id == supplier.id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier catalog item was not found.",
        )
    entry, ing_name, ing_unit = row

    if "supplier_sku" in payload.model_fields_set:
        entry.supplier_sku = payload.supplier_sku
    if "purchase_unit" in payload.model_fields_set:
        entry.purchase_unit = payload.purchase_unit
    if "unit_price" in payload.model_fields_set and payload.unit_price is not None:
        entry.unit_price = _quantize(payload.unit_price)
    if (
        "min_order_quantity" in payload.model_fields_set
        and payload.min_order_quantity is not None
    ):
        entry.min_order_quantity = _quantize(payload.min_order_quantity)
    if "lead_time_days" in payload.model_fields_set and payload.lead_time_days is not None:
        entry.lead_time_days = payload.lead_time_days
    if "is_preferred" in payload.model_fields_set and payload.is_preferred is not None:
        if payload.is_preferred:
            for other in session.scalars(
                select(SupplierIngredient).where(
                    SupplierIngredient.restaurant_id == restaurant_id,
                    SupplierIngredient.ingredient_id == entry.ingredient_id,
                    SupplierIngredient.id != entry.id,
                    SupplierIngredient.is_preferred.is_(True),
                )
            ).all():
                other.is_preferred = False
        entry.is_preferred = payload.is_preferred

    entry.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(entry)
    return _serialize_supplier_catalog_row(entry, supplier.name, ing_name, ing_unit)


def delete_supplier_catalog_item(
    session: Session,
    restaurant_id: UUID,
    supplier_id: UUID,
    catalog_id: UUID,
) -> None:
    _get_supplier_or_404(session, restaurant_id, supplier_id)
    entry = session.scalar(
        select(SupplierIngredient).where(
            SupplierIngredient.id == catalog_id,
            SupplierIngredient.restaurant_id == restaurant_id,
            SupplierIngredient.supplier_id == supplier_id,
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Supplier catalog item was not found.",
        )
    session.delete(entry)
    commit_session(session)


def update_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    payload: PurchaseOrderUpdate,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Update a draft purchase order's metadata or line items."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    only_payment_update = (
        payload.model_fields_set == {"payment_status"}
        and payload.payment_status is not None
        and po.status not in {"rejected", "cancelled"}
    )
    if po.status != "draft" and not only_payment_update:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft purchase orders can be edited.",
        )

    if "expected_at" in payload.model_fields_set:
        po.expected_at = payload.expected_at
    if "tax_amount" in payload.model_fields_set and payload.tax_amount is not None:
        po.tax_amount = _quantize(payload.tax_amount)
    if "payment_status" in payload.model_fields_set and payload.payment_status is not None:
        po.payment_status = payload.payment_status
    if "notes" in payload.model_fields_set:
        po.notes = payload.notes

    now = datetime.now(UTC)
    if "items" in payload.model_fields_set and payload.items is not None:
        ing_ids = {line.ingredient_id for line in payload.items}
        found_count = session.scalar(
            select(func.count(Ingredient.id)).where(
                Ingredient.restaurant_id == restaurant_id,
                Ingredient.id.in_(ing_ids),
            )
        )
        if found_count != len(ing_ids):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Every purchase order item must reference an ingredient in this restaurant.",
            )
        for existing_item in session.scalars(
            select(PurchaseOrderItem).where(
                PurchaseOrderItem.restaurant_id == restaurant_id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
        ).all():
            session.delete(existing_item)
        session.flush()
        session.add_all(
            [
                PurchaseOrderItem(
                    restaurant_id=restaurant_id,
                    purchase_order_id=po.id,
                    ingredient_id=line.ingredient_id,
                    quantity_ordered=_quantize(line.quantity_ordered),
                    unit_cost=_quantize(line.unit_cost),
                    created_at=now,
                )
                for line in payload.items
            ]
        )

    po.updated_at = now
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="update",
        changes={"item_count": len(payload.items) if payload.items is not None else None},
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def approve_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Approve a draft purchase order without modifying inventory stock."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status not in {"draft", "pending_approval"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or pending-approval purchase orders can be approved.",
        )
    now = datetime.now(UTC)
    po.status = "approved"
    po.approved_by_id = actor_id
    po.approved_at = now
    po.updated_at = now
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="approve",
        changes=None,
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def reject_purchase_order_record(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
    payload: PurchaseOrderRejectRequest,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> PurchaseOrderResponse:
    """Reject a draft purchase order without modifying inventory stock."""
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    if po.status not in {"draft", "pending_approval"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or pending-approval purchase orders can be rejected.",
        )
    now = datetime.now(UTC)
    po.status = "rejected"
    po.rejection_reason = payload.reason
    po.updated_at = now
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="purchase_order",
        entity_id=po.id,
        action="reject",
        changes={"reason": payload.reason},
    )
    commit_session(session)
    return get_purchase_order_detail(session, restaurant_id, po.id)


def list_purchase_order_audit_events(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
) -> list[AuditRecordResponse]:
    po = session.scalar(
        select(PurchaseOrder.id).where(
            PurchaseOrder.id == po_id,
            PurchaseOrder.restaurant_id == restaurant_id,
        )
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    records = list_entity_audit_records(session, restaurant_id, "purchase_order", po_id)
    return [AuditRecordResponse.model_validate(record) for record in records]


def list_purchase_order_receipts(
    session: Session,
    restaurant_id: UUID,
    po_id: UUID,
) -> list[InventoryTransactionResponse]:
    po = session.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.id == po_id,
            PurchaseOrder.restaurant_id == restaurant_id,
        )
    )
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Purchase order was not found.",
        )
    rows = session.execute(
        select(InventoryTransaction, Branch.name, Ingredient.name, Ingredient.unit)
        .join(
            PurchaseOrderItem,
            (PurchaseOrderItem.id == InventoryTransaction.purchase_order_item_id)
            & (PurchaseOrderItem.restaurant_id == InventoryTransaction.restaurant_id),
        )
        .join(
            Branch,
            (Branch.id == InventoryTransaction.branch_id)
            & (Branch.restaurant_id == InventoryTransaction.restaurant_id),
        )
        .join(
            Ingredient,
            (Ingredient.id == InventoryTransaction.ingredient_id)
            & (Ingredient.restaurant_id == InventoryTransaction.restaurant_id),
        )
        .where(
            InventoryTransaction.restaurant_id == restaurant_id,
            InventoryTransaction.movement_type == "purchase_receipt",
            PurchaseOrderItem.purchase_order_id == po.id,
        )
        .order_by(InventoryTransaction.occurred_at.asc(), InventoryTransaction.id.asc())
    ).all()
    return [
        InventoryTransactionResponse(
            id=tx.id,
            restaurant_id=tx.restaurant_id,
            branch_id=tx.branch_id,
            ingredient_id=tx.ingredient_id,
            purchase_order_item_id=tx.purchase_order_item_id,
            order_item_id=tx.order_item_id,
            waste_record_id=tx.waste_record_id,
            transfer_group_id=tx.transfer_group_id,
            movement_type=tx.movement_type,  # type: ignore[arg-type]
            quantity_delta=tx.quantity_delta,
            occurred_at=tx.occurred_at,
            note=tx.note,
            created_at=tx.created_at,
            branch_name=branch_name,
            ingredient_name=ing_name,
            unit=ing_unit,
        )
        for tx, branch_name, ing_name, ing_unit in rows
    ]
