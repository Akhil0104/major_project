from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    ForecastPoint,
    ForecastRun,
    Ingredient,
    InventoryTransaction,
    MenuItem,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    Supplier,
    SupplierIngredient,
)
from app.schemas.procurement import (
    BranchSpendSummary,
    IngredientSpendSummary,
    ProcurementAnalyticsResponse,
    ReorderSuggestionItem,
    ReorderSuggestionsResponse,
    SupplierSpendSummary,
)
from app.services.branches import get_restaurant_branch_or_404

MONEY_QUANT = Decimal("0.0001")
ZERO = Decimal("0.0000")


def _q(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def get_procurement_analytics(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ProcurementAnalyticsResponse:
    """Compute deterministic supplier, branch, and ingredient procurement analytics."""
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )

    stmt = (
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
        .where(
            PurchaseOrder.restaurant_id == restaurant_id,
            PurchaseOrder.status.notin_(["cancelled", "rejected"]),
        )
    )
    if branch_id is not None:
        stmt = stmt.where(PurchaseOrder.branch_id == branch_id)
    if start_date is not None:
        stmt = stmt.where(
            PurchaseOrder.ordered_at >= datetime.combine(start_date, time.min, tzinfo=UTC)
        )
    if end_date is not None:
        stmt = stmt.where(
            PurchaseOrder.ordered_at
            < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
        )

    po_rows = session.execute(stmt).all()
    if not po_rows:
        return ProcurementAnalyticsResponse(
            restaurant_id=restaurant_id,
            branch_id=branch_id,
            currency=restaurant.currency,
            total_po_count=0,
            open_po_count=0,
            partially_received_count=0,
            received_po_count=0,
            total_ordered_spend=ZERO,
            total_received_spend=ZERO,
            by_supplier=[],
            by_branch=[],
            by_ingredient=[],
        )

    po_ids = [po.id for po, _, _ in po_rows]
    item_rows = session.execute(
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
    ).all()
    item_ids = [item.id for item, _, _ in item_rows]

    received_by_item: dict[UUID, Decimal] = {}
    if item_ids:
        for item_id, qty in session.execute(
            select(
                InventoryTransaction.purchase_order_item_id,
                func.coalesce(func.sum(InventoryTransaction.quantity_delta), Decimal("0")),
            )
            .where(
                InventoryTransaction.restaurant_id == restaurant_id,
                InventoryTransaction.movement_type == "purchase_receipt",
                InventoryTransaction.purchase_order_item_id.in_(item_ids),
            )
            .group_by(InventoryTransaction.purchase_order_item_id)
        ).all():
            if item_id is not None:
                received_by_item[item_id] = _q(qty)

    ordered_by_po: dict[UUID, Decimal] = defaultdict(lambda: ZERO)
    received_by_po: dict[UUID, Decimal] = defaultdict(lambda: ZERO)
    ing_totals: dict[UUID, tuple[str, str, Decimal, Decimal]] = {}

    for item, ing_name, ing_unit in item_rows:
        line_ordered = _q(item.quantity_ordered * item.unit_cost)
        rec_qty = received_by_item.get(item.id, ZERO)
        line_received = _q(rec_qty * item.unit_cost)
        ordered_by_po[item.purchase_order_id] += line_ordered
        received_by_po[item.purchase_order_id] += line_received

        prev = ing_totals.get(item.ingredient_id, (ing_name, ing_unit, ZERO, ZERO))
        ing_totals[item.ingredient_id] = (
            ing_name,
            ing_unit,
            _q(prev[2] + item.quantity_ordered),
            _q(prev[3] + line_ordered),
        )

    open_count = 0
    partial_count = 0
    received_count = 0
    total_ordered = ZERO
    total_received = ZERO

    sup_map: dict[UUID, dict[str, object]] = {}
    br_map: dict[UUID, dict[str, object]] = {}

    for po, branch_name, supplier_name in po_rows:
        po_ordered = ordered_by_po[po.id]
        po_received = received_by_po[po.id]
        total_ordered += po_ordered
        total_received += po_received

        if po.status in {"draft", "approved", "submitted"}:
            open_count += 1
        elif po.status == "partially_received":
            partial_count += 1
            open_count += 1
        elif po.status == "received":
            received_count += 1

        sup_entry = sup_map.setdefault(
            po.supplier_id,
            {
                "name": supplier_name,
                "po_count": 0,
                "ordered": ZERO,
                "received": ZERO,
                "delivered": 0,
                "on_time": 0,
            },
        )
        sup_entry["po_count"] = int(sup_entry["po_count"]) + 1  # type: ignore[arg-type]
        sup_entry["ordered"] = _q(Decimal(sup_entry["ordered"]) + po_ordered)  # type: ignore[arg-type]
        sup_entry["received"] = _q(Decimal(sup_entry["received"]) + po_received)  # type: ignore[arg-type]
        if po.status == "received":
            sup_entry["delivered"] = int(sup_entry["delivered"]) + 1  # type: ignore[arg-type]
            if po.expected_at is None or (
                po.received_at is not None and po.received_at <= po.expected_at
            ):
                sup_entry["on_time"] = int(sup_entry["on_time"]) + 1  # type: ignore[arg-type]

        br_entry = br_map.setdefault(
            po.branch_id,
            {"name": branch_name, "po_count": 0, "ordered": ZERO},
        )
        br_entry["po_count"] = int(br_entry["po_count"]) + 1  # type: ignore[arg-type]
        br_entry["ordered"] = _q(Decimal(br_entry["ordered"]) + po_ordered)  # type: ignore[arg-type]

    by_supplier = [
        SupplierSpendSummary(
            supplier_id=sup_id,
            supplier_name=str(data["name"]),
            po_count=int(data["po_count"]),  # type: ignore[arg-type]
            ordered_spend=_q(Decimal(data["ordered"])),  # type: ignore[arg-type]
            received_spend=_q(Decimal(data["received"])),  # type: ignore[arg-type]
            delivered_count=int(data["delivered"]),  # type: ignore[arg-type]
            on_time_count=int(data["on_time"]),  # type: ignore[arg-type]
        )
        for sup_id, data in sorted(
            sup_map.items(), key=lambda pair: Decimal(pair[1]["ordered"]), reverse=True  # type: ignore[arg-type]
        )
    ]
    by_branch = [
        BranchSpendSummary(
            branch_id=br_id,
            branch_name=str(data["name"]),
            po_count=int(data["po_count"]),  # type: ignore[arg-type]
            ordered_spend=_q(Decimal(data["ordered"])),  # type: ignore[arg-type]
        )
        for br_id, data in sorted(
            br_map.items(), key=lambda pair: Decimal(pair[1]["ordered"]), reverse=True  # type: ignore[arg-type]
        )
    ]
    by_ingredient = [
        IngredientSpendSummary(
            ingredient_id=ing_id,
            ingredient_name=name,
            unit=unit,
            quantity_ordered=qty,
            total_cost=cost,
        )
        for ing_id, (name, unit, qty, cost) in sorted(
            ing_totals.items(), key=lambda pair: pair[1][3], reverse=True
        )
    ]

    return ProcurementAnalyticsResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        currency=restaurant.currency,
        total_po_count=len(po_rows),
        open_po_count=open_count,
        partially_received_count=partial_count,
        received_po_count=received_count,
        total_ordered_spend=_q(total_ordered),
        total_received_spend=_q(total_received),
        by_supplier=by_supplier,
        by_branch=by_branch,
        by_ingredient=by_ingredient,
    )


def get_branch_reorder_suggestions(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
) -> ReorderSuggestionsResponse:
    """Compute branch-specific reorder suggestions from forecast, stock, open POs, and catalog."""
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    branch = get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    # 1. Latest ready branch-scoped forecast requirement per ingredient
    run = session.scalar(
        select(ForecastRun)
        .where(
            ForecastRun.restaurant_id == restaurant_id,
            ForecastRun.branch_id == branch.id,
            ForecastRun.status == "ready",
        )
        .order_by(ForecastRun.created_at.desc())
        .limit(1)
    )
    forecast_req_by_ing: dict[UUID, Decimal] = defaultdict(lambda: ZERO)
    if run is not None:
        demand_by_item: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for point in session.scalars(
            select(ForecastPoint).where(ForecastPoint.forecast_run_id == run.id)
        ).all():
            demand_by_item[point.item_name.casefold()] += point.expected_quantity

        for item_name, recipe_qty, yield_qty, ing_id in session.execute(
            select(
                MenuItem.name,
                RecipeIngredient.quantity,
                Recipe.yield_quantity,
                RecipeIngredient.ingredient_id,
            )
            .join(
                RecipeIngredient,
                (RecipeIngredient.menu_item_id == MenuItem.id)
                & (RecipeIngredient.restaurant_id == MenuItem.restaurant_id),
            )
            .outerjoin(
                Recipe,
                (Recipe.menu_item_id == MenuItem.id)
                & (Recipe.restaurant_id == MenuItem.restaurant_id),
            )
            .where(MenuItem.restaurant_id == restaurant_id)
        ).all():
            demand = demand_by_item.get(item_name.casefold())
            if demand is None:
                continue
            effective_yield = (
                yield_qty if yield_qty is not None and yield_qty > 0 else Decimal("1")
            )
            forecast_req_by_ing[ing_id] += demand * (recipe_qty / effective_yield)

    # 2. On-order quantities from submitted / partially_received POs for this branch
    on_order_by_ing: dict[UUID, Decimal] = defaultdict(lambda: ZERO)
    open_po_items = session.execute(
        select(PurchaseOrderItem)
        .join(
            PurchaseOrder,
            (PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            & (PurchaseOrder.restaurant_id == PurchaseOrderItem.restaurant_id),
        )
        .where(
            PurchaseOrder.restaurant_id == restaurant_id,
            PurchaseOrder.branch_id == branch.id,
            PurchaseOrder.status.in_(["submitted", "partially_received"]),
        )
    ).scalars().all()
    if open_po_items:
        open_item_ids = [item.id for item in open_po_items]
        received_map: dict[UUID, Decimal] = {}
        for item_id, qty in session.execute(
            select(
                InventoryTransaction.purchase_order_item_id,
                func.coalesce(func.sum(InventoryTransaction.quantity_delta), Decimal("0")),
            )
            .where(
                InventoryTransaction.restaurant_id == restaurant_id,
                InventoryTransaction.movement_type == "purchase_receipt",
                InventoryTransaction.purchase_order_item_id.in_(open_item_ids),
            )
            .group_by(InventoryTransaction.purchase_order_item_id)
        ).all():
            if item_id is not None:
                received_map[item_id] = _q(qty)
        for item in open_po_items:
            remaining = max(item.quantity_ordered - received_map.get(item.id, ZERO), ZERO)
            on_order_by_ing[item.ingredient_id] += remaining

    # 3. Current branch stock & reorder levels
    stock_by_ing: dict[UUID, BranchIngredientStock] = {
        row.ingredient_id: row
        for row in session.scalars(
            select(BranchIngredientStock).where(
                BranchIngredientStock.restaurant_id == restaurant_id,
                BranchIngredientStock.branch_id == branch.id,
            )
        ).all()
    }

    # 4. Preferred / lowest-price active supplier catalog entry per ingredient
    preferred_catalog: dict[UUID, tuple[SupplierIngredient, str]] = {}
    for entry, sup_name in session.execute(
        select(SupplierIngredient, Supplier.name)
        .join(
            Supplier,
            (Supplier.id == SupplierIngredient.supplier_id)
            & (Supplier.restaurant_id == SupplierIngredient.restaurant_id),
        )
        .where(
            SupplierIngredient.restaurant_id == restaurant_id,
            Supplier.is_active.is_(True),
        )
        .order_by(
            SupplierIngredient.is_preferred.desc(),
            SupplierIngredient.unit_price.asc(),
        )
    ).all():
        if entry.ingredient_id not in preferred_catalog:
            preferred_catalog[entry.ingredient_id] = (entry, sup_name)

    ingredients = list(
        session.scalars(
            select(Ingredient)
            .where(Ingredient.restaurant_id == restaurant_id)
            .order_by(func.lower(Ingredient.name).asc())
        ).all()
    )

    suggestions: list[ReorderSuggestionItem] = []
    for ing in ingredients:
        stock_row = stock_by_ing.get(ing.id)
        current_stock = _q(stock_row.current_stock) if stock_row is not None else ZERO
        reorder_level = (
            _q(stock_row.reorder_level)
            if stock_row is not None and stock_row.reorder_level is not None
            else None
        )
        forecast_req = _q(forecast_req_by_ing.get(ing.id, ZERO))
        on_order = _q(on_order_by_ing.get(ing.id, ZERO))
        target_need = max(forecast_req, reorder_level or ZERO)
        net_shortfall = max(_q(target_need - (current_stock + on_order)), ZERO)
        if net_shortfall <= 0:
            continue

        catalog_match = preferred_catalog.get(ing.id)
        if catalog_match is not None:
            cat_entry, sup_name = catalog_match
            suggested_qty = _q(max(net_shortfall, cat_entry.min_order_quantity))
            unit_price = _q(cat_entry.unit_price)
            sup_id: UUID | None = cat_entry.supplier_id
            lead_time: int | None = cat_entry.lead_time_days
        else:
            suggested_qty = net_shortfall
            unit_price = _q(ing.unit_cost)
            sup_id = None
            sup_name = None
            lead_time = None

        suggestions.append(
            ReorderSuggestionItem(
                ingredient_id=ing.id,
                ingredient_name=ing.name,
                unit=ing.unit,
                current_stock=current_stock,
                on_order_quantity=on_order,
                forecast_requirement=forecast_req,
                reorder_level=reorder_level,
                suggested_quantity=suggested_qty,
                preferred_supplier_id=sup_id,
                preferred_supplier_name=sup_name,
                unit_price=unit_price,
                estimated_cost=_q(suggested_qty * unit_price),
                lead_time_days=lead_time,
            )
        )

    return ReorderSuggestionsResponse(
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        currency=restaurant.currency,
        forecast_run_id=run.id if run is not None else None,
        horizon_days=run.horizon_days if run is not None else None,
        items=suggestions,
    )
