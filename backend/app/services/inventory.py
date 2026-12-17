from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    Ingredient,
    InventoryTransaction,
    Restaurant,
)
from app.db.session import commit_session
from app.schemas.inventory import (
    BranchStockItemResponse,
    BranchStockSummaryResponse,
    BranchStockThresholdUpdate,
    InventoryTransactionCreate,
    InventoryTransactionResponse,
    StockCountCreate,
    StockTransferCreate,
    StockTransferResponse,
)
from app.services.audit import record_audit_event
from app.services.branches import get_restaurant_branch_or_404
from app.services.inventory_alerts import evaluate_branch_stock_alert

QTY_QUANT = Decimal("0.0001")
VALID_MOVEMENT_TYPES = {
    "purchase_receipt",
    "sale_deduction",
    "waste",
    "adjustment",
    "transfer_in",
    "transfer_out",
    "return",
}


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def _get_ingredient_or_422(
    session: Session,
    restaurant_id: UUID,
    ingredient_id: UUID,
    *,
    for_update: bool = False,
) -> Ingredient:
    statement = select(Ingredient).where(
        Ingredient.id == ingredient_id,
        Ingredient.restaurant_id == restaurant_id,
    )
    if for_update:
        statement = statement.with_for_update()
    ingredient = session.scalar(statement)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ingredient was not found in this restaurant.",
        )
    return ingredient


def _get_or_create_branch_stock(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
    ingredient_id: UUID,
    *,
    for_update: bool = True,
) -> BranchIngredientStock:
    statement = select(BranchIngredientStock).where(
        BranchIngredientStock.restaurant_id == restaurant_id,
        BranchIngredientStock.branch_id == branch_id,
        BranchIngredientStock.ingredient_id == ingredient_id,
    )
    if for_update:
        statement = statement.with_for_update()
    row = session.scalar(statement)
    if row is None:
        row = BranchIngredientStock(
            restaurant_id=restaurant_id,
            branch_id=branch_id,
            ingredient_id=ingredient_id,
            current_stock=Decimal("0.0000"),
        )
        session.add(row)
        session.flush()
    return row


def _serialize_transaction(
    tx: InventoryTransaction,
    branch_name: str | None = None,
    ingredient_name: str | None = None,
    unit: str | None = None,
) -> InventoryTransactionResponse:
    return InventoryTransactionResponse(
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
        ingredient_name=ingredient_name,
        unit=unit,
    )


def apply_stock_movement(
    session: Session,
    *,
    restaurant_id: UUID,
    branch_id: UUID,
    ingredient_id: UUID,
    recorded_by_id: UUID,
    movement_type: str,
    quantity_delta: Decimal,
    note: str | None = None,
    purchase_order_item_id: UUID | None = None,
    order_item_id: UUID | None = None,
    waste_record_id: UUID | None = None,
    transfer_group_id: UUID | None = None,
    require_active_branch: bool = True,
) -> tuple[InventoryTransaction, Branch, Ingredient]:
    """Atomically apply a branch stock delta, update balances, and append a ledger entry."""
    branch = get_restaurant_branch_or_404(
        session, restaurant_id, branch_id, require_active=require_active_branch
    )
    ingredient = _get_ingredient_or_422(session, restaurant_id, ingredient_id, for_update=True)
    branch_stock = _get_or_create_branch_stock(
        session, restaurant_id, branch.id, ingredient.id, for_update=True
    )

    new_branch_stock = _quantize(branch_stock.current_stock + quantity_delta)
    if new_branch_stock < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Insufficient stock for {ingredient.name} in {branch.name}. "
                f"Available: {branch_stock.current_stock} {ingredient.unit}."
            ),
        )

    now = datetime.now(UTC)
    branch_stock.current_stock = new_branch_stock
    branch_stock.updated_at = now
    ingredient.current_stock = max(
        _quantize(ingredient.current_stock + quantity_delta), Decimal("0")
    )
    ingredient.updated_at = now

    tx = InventoryTransaction(
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        ingredient_id=ingredient.id,
        recorded_by_id=recorded_by_id,
        purchase_order_item_id=purchase_order_item_id,
        order_item_id=order_item_id,
        waste_record_id=waste_record_id,
        transfer_group_id=transfer_group_id,
        movement_type=movement_type,
        quantity_delta=_quantize(quantity_delta),
        occurred_at=now,
        note=note,
        created_at=now,
    )
    session.add(tx)
    evaluate_branch_stock_alert(
        session,
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        ingredient=ingredient,
        new_quantity=new_branch_stock,
        now=now,
    )
    session.flush()
    return tx, branch, ingredient


def get_branch_inventory(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    search: str | None = None,
    low_stock_only: bool = False,
) -> BranchStockSummaryResponse:
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )

    branches_query = select(Branch).where(Branch.restaurant_id == restaurant_id)
    if branch_id is not None:
        selected = get_restaurant_branch_or_404(session, restaurant_id, branch_id)
        branches = [selected]
    else:
        branches = list(
            session.scalars(
                branches_query.where(Branch.is_active.is_(True)).order_by(
                    func.lower(Branch.name).asc()
                )
            ).all()
        )

    ing_query = select(Ingredient).where(Ingredient.restaurant_id == restaurant_id)
    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        ing_query = ing_query.where(
            func.lower(Ingredient.name).contains(normalized_search, autoescape=True)
        )
    ingredients = list(session.scalars(ing_query.order_by(func.lower(Ingredient.name).asc())).all())

    stock_map: dict[tuple[UUID, UUID], BranchIngredientStock] = {}
    if branches and ingredients:
        stock_rows = session.scalars(
            select(BranchIngredientStock).where(
                BranchIngredientStock.restaurant_id == restaurant_id,
                BranchIngredientStock.branch_id.in_([b.id for b in branches]),
                BranchIngredientStock.ingredient_id.in_([i.id for i in ingredients]),
            )
        ).all()
        stock_map = {(row.branch_id, row.ingredient_id): row for row in stock_rows}

    items: list[BranchStockItemResponse] = []
    low_stock_count = 0
    reorder_count = 0
    total_value = Decimal("0")

    for branch in branches:
        for ingredient in ingredients:
            row = stock_map.get((branch.id, ingredient.id))
            qty = row.current_stock if row is not None else Decimal("0.0000")
            threshold = row.low_stock_threshold if row is not None else None
            reorder_lvl = row.reorder_level if row is not None else None
            is_low = threshold is not None and qty <= threshold
            needs_reorder = reorder_lvl is not None and qty <= reorder_lvl
            value = _quantize(qty * ingredient.unit_cost)
            if is_low:
                low_stock_count += 1
            if needs_reorder:
                reorder_count += 1
            total_value += value

            if low_stock_only and not (is_low or needs_reorder):
                continue

            items.append(
                BranchStockItemResponse(
                    branch_id=branch.id,
                    branch_name=branch.name,
                    ingredient_id=ingredient.id,
                    ingredient_name=ingredient.name,
                    unit=ingredient.unit,
                    unit_cost=ingredient.unit_cost,
                    current_stock=qty,
                    stock_value=value,
                    low_stock_threshold=threshold,
                    reorder_level=reorder_lvl,
                    is_low_stock=is_low,
                    needs_reorder=needs_reorder,
                    updated_at=row.updated_at if row is not None else None,
                )
            )

    return BranchStockSummaryResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        currency=currency,
        total_items=len(items),
        low_stock_count=low_stock_count,
        reorder_count=reorder_count,
        total_stock_value=_quantize(total_value),
        items=items,
    )


def update_branch_stock_thresholds(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
    ingredient_id: UUID,
    payload: BranchStockThresholdUpdate,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> BranchStockItemResponse:
    branch = get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    ingredient = _get_ingredient_or_422(session, restaurant_id, ingredient_id)
    row = _get_or_create_branch_stock(session, restaurant_id, branch.id, ingredient.id)

    if "low_stock_threshold" in payload.model_fields_set:
        row.low_stock_threshold = payload.low_stock_threshold
    if "reorder_level" in payload.model_fields_set:
        row.reorder_level = payload.reorder_level
    row.updated_at = datetime.now(UTC)

    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="branch_ingredient_stock",
        entity_id=row.id,
        action="update_thresholds",
        changes={
            "branch_id": str(branch.id),
            "ingredient_id": str(ingredient.id),
            "low_stock_threshold": (
                str(row.low_stock_threshold) if row.low_stock_threshold is not None else None
            ),
            "reorder_level": str(row.reorder_level) if row.reorder_level is not None else None,
        },
    )
    commit_session(session)
    session.refresh(row)

    is_low = row.low_stock_threshold is not None and row.current_stock <= row.low_stock_threshold
    needs_reorder = row.reorder_level is not None and row.current_stock <= row.reorder_level
    return BranchStockItemResponse(
        branch_id=branch.id,
        branch_name=branch.name,
        ingredient_id=ingredient.id,
        ingredient_name=ingredient.name,
        unit=ingredient.unit,
        unit_cost=ingredient.unit_cost,
        current_stock=row.current_stock,
        stock_value=_quantize(row.current_stock * ingredient.unit_cost),
        low_stock_threshold=row.low_stock_threshold,
        reorder_level=row.reorder_level,
        is_low_stock=is_low,
        needs_reorder=needs_reorder,
        updated_at=row.updated_at,
    )


def record_stock_adjustment(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: InventoryTransactionCreate,
    *,
    actor_email: str | None = None,
) -> InventoryTransactionResponse:
    tx, branch, ingredient = apply_stock_movement(
        session,
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        ingredient_id=payload.ingredient_id,
        recorded_by_id=user_id,
        movement_type="adjustment",
        quantity_delta=payload.quantity_delta,
        note=payload.note,
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="inventory_transaction",
        entity_id=tx.id,
        action="adjustment",
        changes={
            "branch_id": str(branch.id),
            "ingredient_id": str(ingredient.id),
            "quantity_delta": str(tx.quantity_delta),
            "note": tx.note,
        },
    )
    commit_session(session)
    session.refresh(tx)
    return _serialize_transaction(tx, branch.name, ingredient.name, ingredient.unit)


def record_stock_count(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: StockCountCreate,
    *,
    actor_email: str | None = None,
) -> InventoryTransactionResponse:
    branch = get_restaurant_branch_or_404(
        session, restaurant_id, payload.branch_id, require_active=True
    )
    ingredient = _get_ingredient_or_422(
        session, restaurant_id, payload.ingredient_id, for_update=True
    )
    branch_stock = _get_or_create_branch_stock(
        session, restaurant_id, branch.id, ingredient.id, for_update=True
    )
    delta = _quantize(payload.counted_quantity - branch_stock.current_stock)
    if delta == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Counted quantity matches current branch stock; no adjustment needed.",
        )

    note = payload.note or f"Physical stock count ({payload.counted_quantity} {ingredient.unit})"
    tx, _, _ = apply_stock_movement(
        session,
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        ingredient_id=ingredient.id,
        recorded_by_id=user_id,
        movement_type="adjustment",
        quantity_delta=delta,
        note=note,
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="inventory_transaction",
        entity_id=tx.id,
        action="stock_count",
        changes={
            "branch_id": str(branch.id),
            "ingredient_id": str(ingredient.id),
            "counted_quantity": str(payload.counted_quantity),
            "quantity_delta": str(tx.quantity_delta),
        },
    )
    commit_session(session)
    session.refresh(tx)
    return _serialize_transaction(tx, branch.name, ingredient.name, ingredient.unit)


def record_stock_transfer(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: StockTransferCreate,
    *,
    actor_email: str | None = None,
) -> StockTransferResponse:
    if payload.from_branch_id == payload.to_branch_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Source and destination branches must be different.",
        )

    transfer_group_id = uuid4()
    out_tx, from_branch, ingredient = apply_stock_movement(
        session,
        restaurant_id=restaurant_id,
        branch_id=payload.from_branch_id,
        ingredient_id=payload.ingredient_id,
        recorded_by_id=user_id,
        movement_type="transfer_out",
        quantity_delta=-payload.quantity,
        note=payload.note or "Branch transfer out",
        transfer_group_id=transfer_group_id,
    )
    in_tx, to_branch, _ = apply_stock_movement(
        session,
        restaurant_id=restaurant_id,
        branch_id=payload.to_branch_id,
        ingredient_id=payload.ingredient_id,
        recorded_by_id=user_id,
        movement_type="transfer_in",
        quantity_delta=payload.quantity,
        note=payload.note or f"Branch transfer from {from_branch.name}",
        transfer_group_id=transfer_group_id,
    )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="inventory_transfer",
        entity_id=transfer_group_id,
        action="transfer",
        changes={
            "from_branch_id": str(from_branch.id),
            "to_branch_id": str(to_branch.id),
            "ingredient_id": str(ingredient.id),
            "quantity": str(payload.quantity),
        },
    )
    commit_session(session)
    session.refresh(out_tx)
    session.refresh(in_tx)
    return StockTransferResponse(
        transfer_group_id=transfer_group_id,
        out_transaction=_serialize_transaction(
            out_tx, from_branch.name, ingredient.name, ingredient.unit
        ),
        in_transaction=_serialize_transaction(
            in_tx, to_branch.name, ingredient.name, ingredient.unit
        ),
    )


def list_inventory_transactions(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    ingredient_id: UUID | None = None,
    movement_type: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 200,
) -> list[InventoryTransactionResponse]:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    if ingredient_id is not None:
        _get_ingredient_or_422(session, restaurant_id, ingredient_id)
    if movement_type is not None and movement_type not in VALID_MOVEMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid inventory movement type.",
        )

    statement = (
        select(InventoryTransaction, Branch.name, Ingredient.name, Ingredient.unit)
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
        .where(InventoryTransaction.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        statement = statement.where(InventoryTransaction.branch_id == branch_id)
    if ingredient_id is not None:
        statement = statement.where(InventoryTransaction.ingredient_id == ingredient_id)
    if movement_type is not None:
        statement = statement.where(InventoryTransaction.movement_type == movement_type)
    if start_date is not None:
        start_dt = datetime.combine(start_date, datetime.min.time(), UTC)
        statement = statement.where(InventoryTransaction.occurred_at >= start_dt)
    if end_date is not None:
        statement = statement.where(
            InventoryTransaction.occurred_at <= datetime.combine(end_date, datetime.max.time(), UTC)
        )

    rows = session.execute(
        statement.order_by(InventoryTransaction.occurred_at.desc()).limit(limit)
    ).all()
    return [
        _serialize_transaction(tx, branch_name, ingredient_name, unit)
        for tx, branch_name, ingredient_name, unit in rows
    ]
