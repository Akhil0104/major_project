from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    BusinessAnomaly,
    Expense,
    Ingredient,
    MenuCategory,
    MenuItem,
    MlPrediction,
    Order,
    OrderItem,
    RecipeIngredient,
    Restaurant,
    SaleLine,
    TrainingInventoryDaily,
    WasteRecord,
)
from app.schemas.bi_analytics import (
    BiAnomalyPoint,
    BiBranchPoint,
    BiCategoryPoint,
    BiDashboardResponse,
    BiExpenseCategoryPoint,
    BiFilterOption,
    BiFilterOptions,
    BiForecastPoint,
    BiIngredientConsumptionPoint,
    BiInventoryStatusPoint,
    BiKpiSummary,
    BiMenuEngineeringPoint,
    BiOrderTrendPoint,
    BiPeakHourPoint,
    BiTopItemPoint,
    BiTrendPoint,
    BiWasteTrendPoint,
)
from app.services.branches import get_restaurant_branch_or_404

WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _bucket_label(d: date, granularity: Literal["daily", "weekly", "monthly"]) -> str:
    if granularity == "weekly":
        week_start = d - timedelta(days=d.weekday())
        return week_start.isoformat()
    if granularity == "monthly":
        return d.strftime("%Y-%m")
    return d.isoformat()


def build_bi_dashboard(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    category_id: UUID | None = None,
    item_name: str | None = None,
    granularity: Literal["daily", "weekly", "monthly"] = "daily",
) -> BiDashboardResponse:
    restaurant = session.scalar(select(Restaurant).where(Restaurant.id == restaurant_id))
    currency = restaurant.currency if restaurant else "USD"
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    # Filter options
    branches = session.scalars(
        select(Branch).where(Branch.restaurant_id == restaurant_id).order_by(Branch.name)
    ).all()
    categories = session.scalars(
        select(MenuCategory)
        .where(MenuCategory.restaurant_id == restaurant_id)
        .order_by(MenuCategory.name)
    ).all()
    product_names = list(
        session.scalars(
            select(SaleLine.item_name)
            .where(SaleLine.restaurant_id == restaurant_id)
            .distinct()
            .order_by(SaleLine.item_name)
            .limit(100)
        ).all()
    )

    # Item -> category & recipe cost lookup
    item_meta_rows = session.execute(
        select(
            MenuItem.name,
            MenuCategory.id,
            MenuCategory.name,
            func.coalesce(func.sum(RecipeIngredient.quantity * Ingredient.unit_cost), 0),
        )
        .outerjoin(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .outerjoin(
            RecipeIngredient,
            (RecipeIngredient.restaurant_id == MenuItem.restaurant_id)
            & (RecipeIngredient.menu_item_id == MenuItem.id),
        )
        .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(MenuItem.restaurant_id == restaurant_id)
        .group_by(MenuItem.id, MenuItem.name, MenuCategory.id, MenuCategory.name)
    ).all()
    item_cat_map: dict[str, tuple[UUID | None, str, Decimal]] = {
        str(name).lower(): (cid, cname or "Uncategorized", Decimal(str(cost)))
        for name, cid, cname, cost in item_meta_rows
    }

    # 1. Sales aggregation (SaleLine)
    sale_stmt = (
        select(
            SaleLine.business_date,
            SaleLine.item_name,
            func.sum(SaleLine.quantity),
            func.sum(SaleLine.total_amount),
        )
        .where(
            SaleLine.restaurant_id == restaurant_id,
            SaleLine.voided_at.is_(None),
            SaleLine.business_date >= start_date,
            SaleLine.business_date <= end_date,
        )
        .group_by(SaleLine.business_date, SaleLine.item_name)
    )
    if branch_id is not None:
        sale_stmt = sale_stmt.where(SaleLine.branch_id == branch_id)
    if item_name:
        sale_stmt = sale_stmt.where(func.lower(SaleLine.item_name) == item_name.strip().lower())

    sales_rows = session.execute(sale_stmt).all()

    total_revenue = Decimal("0")
    units_sold = Decimal("0")
    total_cost = Decimal("0")
    has_cost_data = False

    rev_buckets: dict[str, Decimal] = defaultdict(Decimal)
    actual_by_date: dict[date, Decimal] = defaultdict(Decimal)
    cat_totals: dict[str, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )
    item_totals: dict[str, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )

    for bdate, iname, qty_raw, amt_raw in sales_rows:
        meta = item_cat_map.get(str(iname).lower())
        if category_id is not None and (meta is None or meta[0] != category_id):
            continue
        qty = Decimal(str(qty_raw or 0))
        amt = Decimal(str(amt_raw or 0))
        total_revenue += amt
        units_sold += qty
        rev_buckets[_bucket_label(bdate, granularity)] += amt
        actual_by_date[bdate] += amt

        cname = meta[1] if meta else "Uncategorized"
        c_rev, c_qty = cat_totals[cname]
        cat_totals[cname] = (c_rev + amt, c_qty + qty)

        i_qty, i_rev = item_totals[str(iname)]
        item_totals[str(iname)] = (i_qty + qty, i_rev + amt)

        if meta and meta[2] > 0:
            has_cost_data = True
            total_cost += meta[2] * qty

    # 2. Orders aggregation
    order_stmt = select(
        Order.business_date,
        Order.branch_id,
        Order.ordered_at,
        func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0),
    ).outerjoin(OrderItem, OrderItem.order_id == Order.id).where(
        Order.restaurant_id == restaurant_id,
        Order.status == "completed",
        Order.business_date >= start_date,
        Order.business_date <= end_date,
    )
    if branch_id is not None:
        order_stmt = order_stmt.where(Order.branch_id == branch_id)
    order_stmt = order_stmt.group_by(
        Order.id, Order.business_date, Order.branch_id, Order.ordered_at
    )
    order_rows = session.execute(order_stmt).all()

    total_orders = len(order_rows)
    order_buckets: dict[str, int] = defaultdict(int)
    branch_orders: dict[UUID, int] = defaultdict(int)
    branch_rev_orders: dict[UUID, Decimal] = defaultdict(Decimal)
    peak_map: dict[tuple[int, int], tuple[int, Decimal]] = defaultdict(
        lambda: (0, Decimal("0"))
    )

    for obdate, obid, ordered_at, oamt in order_rows:
        order_buckets[_bucket_label(obdate, granularity)] += 1
        branch_orders[obid] += 1
        amt_d = Decimal(str(oamt or 0))
        branch_rev_orders[obid] += amt_d
        if ordered_at is not None:
            wd = ordered_at.weekday()
            hr = ordered_at.hour
            cnt, rsum = peak_map[(wd, hr)]
            peak_map[(wd, hr)] = (cnt + 1, rsum + amt_d)

    # Branch revenue from SaleLine too
    branch_sale_rows = session.execute(
        select(SaleLine.branch_id, func.coalesce(func.sum(SaleLine.total_amount), 0))
        .where(
            SaleLine.restaurant_id == restaurant_id,
            SaleLine.voided_at.is_(None),
            SaleLine.branch_id.is_not(None),
            SaleLine.business_date >= start_date,
            SaleLine.business_date <= end_date,
        )
        .group_by(SaleLine.branch_id)
    ).all()
    branch_sale_map = {bid: Decimal(str(amt)) for bid, amt in branch_sale_rows if bid is not None}

    branch_performance = [
        BiBranchPoint(
            branch_id=b.id,
            branch_name=b.name,
            revenue=branch_sale_map.get(b.id, branch_rev_orders.get(b.id, Decimal("0"))),
            order_count=branch_orders.get(b.id, 0),
        )
        for b in branches
    ]

    # 3. Inventory status & consumption
    stock_rows = session.execute(
        select(
            BranchIngredientStock.current_stock,
            BranchIngredientStock.low_stock_threshold,
            Ingredient.unit_cost,
        )
        .join(Ingredient, Ingredient.id == BranchIngredientStock.ingredient_id)
        .where(BranchIngredientStock.restaurant_id == restaurant_id)
    ).all()
    if stock_rows:
        inv_value = Decimal("0")
        avail = low = out = 0
        for qoh, thresh, ucost in stock_rows:
            q = Decimal(str(qoh))
            inv_value += q * Decimal(str(ucost))
            if q <= 0:
                out += 1
            elif thresh is not None and q <= Decimal(str(thresh)):
                low += 1
            else:
                avail += 1
        inventory_status = [
            BiInventoryStatusPoint(status="Available", count=avail),
            BiInventoryStatusPoint(status="Low Stock", count=low),
            BiInventoryStatusPoint(status="Out of Stock", count=out),
        ]
    else:
        inv_value = None
        inventory_status = []

    ing_cons_rows = session.execute(
        select(
            TrainingInventoryDaily.ingredient_name,
            func.sum(TrainingInventoryDaily.consumed_quantity),
            func.sum(TrainingInventoryDaily.wasted_quantity),
            TrainingInventoryDaily.unit,
        )
        .where(
            TrainingInventoryDaily.restaurant_id == restaurant_id,
            TrainingInventoryDaily.business_date >= start_date,
            TrainingInventoryDaily.business_date <= end_date,
        )
        .group_by(TrainingInventoryDaily.ingredient_name, TrainingInventoryDaily.unit)
        .order_by(func.sum(TrainingInventoryDaily.consumed_quantity).desc())
        .limit(10)
    ).all()
    ingredient_consumption = [
        BiIngredientConsumptionPoint(
            ingredient_name=name,
            consumed_quantity=Decimal(str(cons or 0)),
            wasted_quantity=Decimal(str(wst or 0)),
            unit=unit,
        )
        for name, cons, wst, unit in ing_cons_rows
    ]

    # 4. Waste trends & percentage
    waste_rows = session.execute(
        select(
            WasteRecord.business_date,
            func.sum(WasteRecord.quantity),
            func.coalesce(func.sum(WasteRecord.quantity * Ingredient.unit_cost), 0),
        )
        .outerjoin(Ingredient, Ingredient.id == WasteRecord.ingredient_id)
        .where(
            WasteRecord.restaurant_id == restaurant_id,
            WasteRecord.business_date >= start_date,
            WasteRecord.business_date <= end_date,
        )
        .group_by(WasteRecord.business_date)
    ).all()
    waste_buckets: dict[str, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )
    total_waste_cost = Decimal("0")
    for wdate, wqty, wcost in waste_rows:
        lbl = _bucket_label(wdate, granularity)
        q_cur, c_cur = waste_buckets[lbl]
        wc = Decimal(str(wcost or 0))
        total_waste_cost += wc
        waste_buckets[lbl] = (q_cur + Decimal(str(wqty or 0)), c_cur + wc)

    waste_pct: Decimal | None = None
    if total_revenue > 0 and waste_rows:
        waste_pct = (total_waste_cost / total_revenue * Decimal("100")).quantize(Decimal("0.01"))

    # 5. Forecast comparison (MlPrediction)
    pred_rows = session.scalars(
        select(MlPrediction)
        .where(
            MlPrediction.restaurant_id == restaurant_id,
            MlPrediction.entity_type == "restaurant_sales",
        )
        .order_by(MlPrediction.target_date.asc())
        .limit(60)
    ).all()
    pred_map = {p.target_date: p for p in pred_rows}
    all_fc_dates = sorted(set(actual_by_date.keys()) | set(pred_map.keys()))
    sales_forecast = [
        BiForecastPoint(
            target_date=d,
            actual_revenue=actual_by_date.get(d),
            predicted_revenue=pred_map[d].predicted_value if d in pred_map else None,
            lower_bound=pred_map[d].lower_bound if d in pred_map else None,
            upper_bound=pred_map[d].upper_bound if d in pred_map else None,
        )
        for d in all_fc_dates
    ]
    forecasted_revenue = (
        sum((p.predicted_value for p in pred_rows), Decimal("0")) if pred_rows else None
    )

    # 6. Menu Engineering (requires >= 2 items with cost & sales)
    menu_eng: list[BiMenuEngineeringPoint] = []
    if has_cost_data and len(item_totals) >= 2:
        raw_eng: list[tuple[str, str | None, Decimal, Decimal, Decimal, Decimal]] = []
        for iname, (qty, rev) in item_totals.items():
            meta = item_cat_map.get(iname.lower())
            if not meta or meta[2] <= 0 or units_sold <= 0:
                continue
            margin = rev - (meta[2] * qty)
            pop = (qty / units_sold).quantize(Decimal("0.0001"))
            raw_eng.append((iname, meta[1], pop, margin, rev, qty))
        if len(raw_eng) >= 2:
            avg_pop = sum((x[2] for x in raw_eng), Decimal("0")) / Decimal(len(raw_eng))
            avg_margin = sum((x[3] for x in raw_eng), Decimal("0")) / Decimal(len(raw_eng))
            for iname, cname, pop, margin, rev, qty in raw_eng:
                if pop >= avg_pop and margin >= avg_margin:
                    quadrant: Literal["Star", "Plowhorse", "Puzzle", "Dog"] = "Star"
                elif pop >= avg_pop:
                    quadrant = "Plowhorse"
                elif margin >= avg_margin:
                    quadrant = "Puzzle"
                else:
                    quadrant = "Dog"
                menu_eng.append(
                    BiMenuEngineeringPoint(
                        item_name=iname,
                        category=cname,
                        popularity=pop,
                        contribution_margin=margin,
                        revenue=rev,
                        quantity=qty,
                        quadrant=quadrant,
                    )
                )

    # 7. Expenses
    exp_stmt = select(Expense.expense_date, Expense.category, Expense.amount).where(
        Expense.restaurant_id == restaurant_id,
        Expense.voided_at.is_(None),
        Expense.expense_date >= start_date,
        Expense.expense_date <= end_date,
    )
    if branch_id is not None:
        exp_stmt = exp_stmt.where(Expense.branch_id == branch_id)
    exp_rows = session.execute(exp_stmt).all()
    exp_cat_map: dict[str, Decimal] = defaultdict(Decimal)
    exp_trend_map: dict[str, Decimal] = defaultdict(Decimal)
    for edate, ecat, eamt in exp_rows:
        amt = Decimal(str(eamt or 0))
        exp_cat_map[str(ecat)] += amt
        exp_trend_map[_bucket_label(edate, granularity)] += amt

    # 8. Anomalies
    anom_rows = session.scalars(
        select(BusinessAnomaly)
        .where(BusinessAnomaly.restaurant_id == restaurant_id)
        .order_by(BusinessAnomaly.detected_at.desc())
        .limit(20)
    ).all()

    aov = (
        (total_revenue / Decimal(total_orders)).quantize(Decimal("0.01"))
        if total_orders > 0
        else None
    )
    gross_profit = (total_revenue - total_cost) if has_cost_data else None

    return BiDashboardResponse(
        restaurant_id=restaurant_id,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        kpis=BiKpiSummary(
            currency=currency,
            total_revenue=total_revenue,
            total_orders=total_orders,
            average_order_value=aov,
            units_sold=units_sold,
            gross_profit=gross_profit,
            inventory_value=inv_value,
            waste_percentage=waste_pct,
            forecasted_revenue=forecasted_revenue,
        ),
        revenue_trend=[
            BiTrendPoint(label=k, value=rev_buckets[k]) for k in sorted(rev_buckets.keys())
        ],
        order_volume=[
            BiOrderTrendPoint(label=k, order_count=order_buckets[k])
            for k in sorted(order_buckets.keys())
        ],
        sales_by_category=[
            BiCategoryPoint(category=cat, revenue=vals[0], quantity=vals[1])
            for cat, vals in sorted(cat_totals.items(), key=lambda x: x[1][0], reverse=True)
        ],
        top_selling_items=[
            BiTopItemPoint(item_name=iname, quantity=vals[0], revenue=vals[1])
            for iname, vals in sorted(item_totals.items(), key=lambda x: x[1][0], reverse=True)[:10]
        ],
        payment_distribution=[],
        branch_performance=branch_performance,
        sales_forecast=sales_forecast,
        inventory_status=inventory_status,
        ingredient_consumption=ingredient_consumption,
        waste_trends=[
            BiWasteTrendPoint(label=k, wasted_quantity=v[0], waste_cost=v[1])
            for k, v in sorted(waste_buckets.items())
        ],
        menu_engineering=menu_eng,
        peak_hours=[
            BiPeakHourPoint(
                weekday=wd,
                weekday_label=WEEKDAY_LABELS[wd],
                hour=hr,
                order_count=cnt,
                revenue=rev,
            )
            for (wd, hr), (cnt, rev) in sorted(peak_map.items())
        ],
        anomalies=[
            BiAnomalyPoint(
                id=a.id,
                anomaly_type=a.anomaly_type,
                metric_name=a.metric_name,
                observed_value=a.observed_value,
                expected_value=a.expected_value,
                severity=a.severity,
                detected_at=a.detected_at,
                explanation=a.explanation,
            )
            for a in anom_rows
        ],
        expense_categories=[
            BiExpenseCategoryPoint(category=cat, amount=amt)
            for cat, amt in sorted(exp_cat_map.items(), key=lambda x: x[1], reverse=True)
        ],
        expense_trends=[
            BiTrendPoint(label=k, value=exp_trend_map[k]) for k in sorted(exp_trend_map.keys())
        ],
        filter_options=BiFilterOptions(
            branches=[BiFilterOption(id=str(b.id), label=b.name) for b in branches],
            categories=[BiFilterOption(id=str(c.id), label=c.name) for c in categories],
            products=product_names,
        ),
    )
