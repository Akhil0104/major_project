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
    Customer,
    Expense,
    Ingredient,
    MenuCategory,
    MenuItem,
    MlPrediction,
    Order,
    OrderItem,
    PaymentTransaction,
    Recipe,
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
    BiCustomerGrowthPoint,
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
    BiPaymentPoint,
    BiPaymentStatusPoint,
    BiPeakHourPoint,
    BiProfitLossPoint,
    BiTopItemPoint,
    BiTrendPoint,
    BiWasteCategoryPoint,
    BiWasteTrendPoint,
)
from app.services.branches import get_restaurant_branch_or_404

WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _bucket_label(
    d: date, granularity: Literal["daily", "weekly", "monthly", "yearly"]
) -> str:
    if granularity == "weekly":
        week_start = d - timedelta(days=d.weekday())
        return week_start.isoformat()
    if granularity == "monthly":
        return d.strftime("%Y-%m")
    if granularity == "yearly":
        return d.strftime("%Y")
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
    granularity: Literal["daily", "weekly", "monthly", "yearly"] = "daily",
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

    # Item -> category & recipe cost lookup (normalized by Recipe.yield_quantity)
    item_meta_rows = session.execute(
        select(
            MenuItem.name,
            MenuCategory.id,
            MenuCategory.name,
            Recipe.yield_quantity,
            func.coalesce(func.sum(RecipeIngredient.quantity * Ingredient.unit_cost), 0),
        )
        .outerjoin(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .outerjoin(
            Recipe,
            (Recipe.restaurant_id == MenuItem.restaurant_id)
            & (Recipe.menu_item_id == MenuItem.id),
        )
        .outerjoin(
            RecipeIngredient,
            (RecipeIngredient.restaurant_id == MenuItem.restaurant_id)
            & (RecipeIngredient.menu_item_id == MenuItem.id),
        )
        .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(MenuItem.restaurant_id == restaurant_id)
        .group_by(
            MenuItem.id,
            MenuItem.name,
            MenuCategory.id,
            MenuCategory.name,
            Recipe.yield_quantity,
        )
    ).all()
    item_cat_map: dict[str, tuple[UUID | None, str, Decimal]] = {}
    for name, cid, cname, yield_qty, raw_cost in item_meta_rows:
        y = Decimal(str(yield_qty)) if yield_qty and Decimal(str(yield_qty)) > 0 else Decimal("1")
        per_unit_cost = (Decimal(str(raw_cost or 0)) / y).quantize(Decimal("0.0001"))
        item_cat_map[str(name).lower()] = (cid, cname or "Uncategorized", per_unit_cost)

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
    cat_cost_map: dict[str, tuple[Decimal, bool]] = defaultdict(lambda: (Decimal("0"), False))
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
            line_cogs = meta[2] * qty
            total_cost += line_cogs
            c_cost, _ = cat_cost_map[cname]
            cat_cost_map[cname] = (c_cost + line_cogs, True)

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

    # 3. Inventory status & consumption (scoped by branch when selected)
    stock_stmt = (
        select(
            BranchIngredientStock.current_stock,
            BranchIngredientStock.low_stock_threshold,
            Ingredient.unit_cost,
        )
        .join(Ingredient, Ingredient.id == BranchIngredientStock.ingredient_id)
        .where(BranchIngredientStock.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        stock_stmt = stock_stmt.where(BranchIngredientStock.branch_id == branch_id)
    stock_rows = session.execute(stock_stmt).all()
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

    ing_cons_stmt = (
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
    )
    if branch_id is not None:
        ing_cons_stmt = ing_cons_stmt.where(TrainingInventoryDaily.branch_id == branch_id)
    ing_cons_rows = session.execute(ing_cons_stmt).all()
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
    waste_stmt = (
        select(
            WasteRecord.business_date,
            WasteRecord.waste_category,
            func.sum(WasteRecord.quantity),
            func.coalesce(func.sum(WasteRecord.quantity * Ingredient.unit_cost), 0),
        )
        .outerjoin(Ingredient, Ingredient.id == WasteRecord.ingredient_id)
        .where(
            WasteRecord.restaurant_id == restaurant_id,
            WasteRecord.business_date >= start_date,
            WasteRecord.business_date <= end_date,
        )
        .group_by(WasteRecord.business_date, WasteRecord.waste_category)
    )
    if branch_id is not None:
        waste_stmt = waste_stmt.where(WasteRecord.branch_id == branch_id)
    waste_rows = session.execute(waste_stmt).all()
    waste_buckets: dict[str, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )
    waste_cat_map: dict[str, tuple[Decimal, Decimal]] = defaultdict(
        lambda: (Decimal("0"), Decimal("0"))
    )
    total_waste_cost = Decimal("0")
    for wdate, wcat, wqty, wcost in waste_rows:
        lbl = _bucket_label(wdate, granularity)
        q_cur, c_cur = waste_buckets[lbl]
        wq = Decimal(str(wqty or 0))
        wc = Decimal(str(wcost or 0))
        total_waste_cost += wc
        waste_buckets[lbl] = (q_cur + wq, c_cur + wc)
        cat_key = str(wcat or "over_preparation")
        cq, cc = waste_cat_map[cat_key]
        waste_cat_map[cat_key] = (cq + wq, cc + wc)

    waste_pct: Decimal | None = None
    if total_revenue > 0 and waste_rows:
        waste_pct = (total_waste_cost / total_revenue * Decimal("100")).quantize(Decimal("0.01"))

    # 5. Forecast comparison (MlPrediction)
    pred_stmt = select(MlPrediction).where(
        MlPrediction.restaurant_id == restaurant_id,
        MlPrediction.entity_type == "restaurant_sales",
    )
    if branch_id is not None:
        pred_stmt = pred_stmt.where(MlPrediction.branch_id == branch_id)
    pred_rows = session.scalars(pred_stmt.order_by(MlPrediction.target_date.asc()).limit(60)).all()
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
    total_expenses = Decimal("0")
    for edate, ecat, eamt in exp_rows:
        amt = Decimal(str(eamt or 0))
        total_expenses += amt
        exp_cat_map[str(ecat)] += amt
        exp_trend_map[_bucket_label(edate, granularity)] += amt

    # 8. Anomalies
    anom_stmt = select(BusinessAnomaly).where(BusinessAnomaly.restaurant_id == restaurant_id)
    if branch_id is not None:
        anom_stmt = anom_stmt.where(BusinessAnomaly.branch_id == branch_id)
    anom_rows = session.scalars(
        anom_stmt.order_by(BusinessAnomaly.detected_at.desc()).limit(20)
    ).all()

    # 9. Payment transactions (method & status breakdown)
    pay_stmt = select(
        PaymentTransaction.payment_method,
        PaymentTransaction.payment_status,
        PaymentTransaction.amount,
    ).where(
        PaymentTransaction.restaurant_id == restaurant_id,
        PaymentTransaction.transaction_date >= start_date,
        PaymentTransaction.transaction_date <= end_date,
    )
    if branch_id is not None:
        pay_stmt = pay_stmt.where(PaymentTransaction.branch_id == branch_id)
    pay_rows = session.execute(pay_stmt).all()
    pay_method_map: dict[str, tuple[int, Decimal]] = defaultdict(lambda: (0, Decimal("0")))
    pay_status_map: dict[str, tuple[int, Decimal]] = defaultdict(lambda: (0, Decimal("0")))
    for p_method, p_status, p_amt in pay_rows:
        amt_d = Decimal(str(p_amt or 0))
        mc, ma = pay_method_map[str(p_method).upper()]
        pay_method_map[str(p_method).upper()] = (mc + 1, ma + amt_d)
        sc, sa_val = pay_status_map[str(p_status).title()]
        pay_status_map[str(p_status).title()] = (sc + 1, sa_val + amt_d)

    # 10. Customers, Products, Growth & P&L series
    total_customers = int(
        session.scalar(
            select(func.count(Customer.id)).where(
                Customer.restaurant_id == restaurant_id,
                Customer.deleted_at.is_(None),
            )
        )
        or 0
    )
    total_products = int(
        session.scalar(
            select(func.count(MenuItem.id)).where(
                MenuItem.restaurant_id == restaurant_id,
            )
        )
        or 0
    )

    cust_rows = session.execute(
        select(Customer.created_at).where(
            Customer.restaurant_id == restaurant_id,
            Customer.deleted_at.is_(None),
        )
    ).all()
    cust_new_buckets: dict[str, int] = defaultdict(int)
    current_window_customers = 0
    window_days = max(1, (end_date - start_date).days + 1)
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=window_days - 1)
    prev_window_customers = 0
    for (created_dt,) in cust_rows:
        cdate = created_dt.date() if hasattr(created_dt, "date") else created_dt
        if start_date <= cdate <= end_date:
            current_window_customers += 1
            cust_new_buckets[_bucket_label(cdate, granularity)] += 1
        elif prev_start <= cdate <= prev_end:
            prev_window_customers += 1

    ord_cust_stmt = select(Order.business_date, Order.customer_id).where(
        Order.restaurant_id == restaurant_id,
        Order.status == "completed",
        Order.customer_id.is_not(None),
        Order.business_date >= start_date,
        Order.business_date <= end_date,
    )
    if branch_id is not None:
        ord_cust_stmt = ord_cust_stmt.where(Order.branch_id == branch_id)
    ord_cust_sets: dict[str, set[UUID]] = defaultdict(set)
    for odate, cid in session.execute(ord_cust_stmt).all():
        if cid is not None:
            ord_cust_sets[_bucket_label(odate, granularity)].add(cid)

    prev_sales_stmt = select(func.coalesce(func.sum(SaleLine.total_amount), 0)).where(
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.voided_at.is_(None),
        SaleLine.business_date >= prev_start,
        SaleLine.business_date <= prev_end,
    )
    if branch_id is not None:
        prev_sales_stmt = prev_sales_stmt.where(SaleLine.branch_id == branch_id)
    prev_revenue = Decimal(str(session.scalar(prev_sales_stmt) or 0))
    sales_growth_pct: Decimal | None = None
    if prev_revenue > 0:
        sales_growth_pct = (
            (total_revenue - prev_revenue) / prev_revenue * Decimal("100")
        ).quantize(Decimal("0.01"))

    customer_growth_pct: Decimal | None = None
    if prev_window_customers > 0:
        customer_growth_pct = (
            Decimal(current_window_customers - prev_window_customers)
            / Decimal(prev_window_customers)
            * Decimal("100")
        ).quantize(Decimal("0.01"))

    all_pl_labels = sorted(
        set(rev_buckets.keys()) | set(exp_trend_map.keys()) | set(waste_buckets.keys())
    )
    profit_and_loss = [
        BiProfitLossPoint(
            label=lbl,
            revenue=rev_buckets.get(lbl, Decimal("0")),
            expenses=(
                exp_trend_map.get(lbl, Decimal("0"))
                + waste_buckets.get(lbl, (Decimal("0"), Decimal("0")))[1]
            ),
            net_profit=rev_buckets.get(lbl, Decimal("0"))
            - exp_trend_map.get(lbl, Decimal("0"))
            - waste_buckets.get(lbl, (Decimal("0"), Decimal("0")))[1],
        )
        for lbl in all_pl_labels
    ]
    all_cust_labels = sorted(set(cust_new_buckets.keys()) | set(ord_cust_sets.keys()))
    customer_growth = [
        BiCustomerGrowthPoint(
            label=lbl,
            new_customers=cust_new_buckets.get(lbl, 0),
            ordering_customers=len(ord_cust_sets.get(lbl, set())),
        )
        for lbl in all_cust_labels
    ]

    aov = (
        (total_revenue / Decimal(total_orders)).quantize(Decimal("0.01"))
        if total_orders > 0
        else None
    )
    cogs_q = total_cost.quantize(Decimal("0.01")) if has_cost_data else None
    gross_profit = (
        (total_revenue - total_cost).quantize(Decimal("0.01")) if has_cost_data else None
    )
    gross_profit_margin = (
        ((gross_profit / total_revenue) * Decimal("100")).quantize(Decimal("0.01"))
        if gross_profit is not None and total_revenue > 0
        else None
    )
    food_cost_percentage = (
        ((total_cost / total_revenue) * Decimal("100")).quantize(Decimal("0.01"))
        if has_cost_data and total_revenue > 0
        else None
    )
    if food_cost_percentage is None:
        food_cost_status: Literal["healthy", "warning", "high", "unavailable"] = "unavailable"
    elif food_cost_percentage < Decimal("28"):
        food_cost_status = "healthy"
    elif food_cost_percentage <= Decimal("35"):
        food_cost_status = "warning"
    else:
        food_cost_status = "high"
    net_profit = total_revenue - total_expenses - total_waste_cost
    profit_margin = (
        (net_profit / total_revenue * Decimal("100")).quantize(Decimal("0.01"))
        if total_revenue > 0
        else None
    )

    def _build_cat_point(cat: str, rev: Decimal, qty: Decimal) -> BiCategoryPoint:
        c_cost, c_has_cost = cat_cost_map.get(cat, (Decimal("0"), False))
        cat_cogs = c_cost.quantize(Decimal("0.01")) if c_has_cost else None
        cat_gp = (rev - c_cost).quantize(Decimal("0.01")) if c_has_cost else None
        cat_fcp = (
            ((c_cost / rev) * Decimal("100")).quantize(Decimal("0.01"))
            if c_has_cost and rev > 0
            else None
        )
        return BiCategoryPoint(
            category=cat,
            revenue=rev,
            quantity=qty,
            cogs=cat_cogs,
            gross_profit=cat_gp,
            food_cost_percentage=cat_fcp,
        )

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
            cogs=cogs_q,
            gross_profit=gross_profit,
            gross_profit_margin=gross_profit_margin,
            food_cost_percentage=food_cost_percentage,
            food_cost_status=food_cost_status,
            inventory_value=inv_value,
            total_waste_cost=total_waste_cost.quantize(Decimal("0.01")),
            waste_percentage=waste_pct,
            forecasted_revenue=forecasted_revenue,
            total_customers=total_customers,
            total_products=total_products,
            total_expenses=total_expenses,
            net_profit=net_profit,
            profit_margin=profit_margin,
            sales_growth_pct=sales_growth_pct,
            customer_growth_pct=customer_growth_pct,
        ),
        revenue_trend=[
            BiTrendPoint(label=k, value=rev_buckets[k]) for k in sorted(rev_buckets.keys())
        ],
        order_volume=[
            BiOrderTrendPoint(label=k, order_count=order_buckets[k])
            for k in sorted(order_buckets.keys())
        ],
        sales_by_category=[
            _build_cat_point(cat, vals[0], vals[1])
            for cat, vals in sorted(cat_totals.items(), key=lambda x: x[1][0], reverse=True)
        ],
        top_selling_items=[
            BiTopItemPoint(item_name=iname, quantity=vals[0], revenue=vals[1])
            for iname, vals in sorted(item_totals.items(), key=lambda x: x[1][0], reverse=True)[:10]
        ],
        payment_distribution=[
            BiPaymentPoint(method=m, count=vals[0], amount=vals[1])
            for m, vals in sorted(pay_method_map.items(), key=lambda x: x[1][1], reverse=True)
        ],
        payment_status_distribution=[
            BiPaymentStatusPoint(status=st, count=vals[0], amount=vals[1])
            for st, vals in sorted(pay_status_map.items(), key=lambda x: x[1][1], reverse=True)
        ],
        profit_and_loss=profit_and_loss,
        customer_growth=customer_growth,
        branch_performance=branch_performance,
        sales_forecast=sales_forecast,
        inventory_status=inventory_status,
        ingredient_consumption=ingredient_consumption,
        waste_trends=[
            BiWasteTrendPoint(label=k, wasted_quantity=v[0], waste_cost=v[1])
            for k, v in sorted(waste_buckets.items())
        ],
        waste_by_category=[
            BiWasteCategoryPoint(category=cat, wasted_quantity=vals[0], waste_cost=vals[1])
            for cat, vals in sorted(waste_cat_map.items(), key=lambda x: x[1][1], reverse=True)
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
