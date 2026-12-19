"""Multi-agent analytical pipeline grounded in verified PostgreSQL business records.

Agents implemented:
- Sales Agent: Revenue, order volume, growth, monthly profit ranking, and drop detection.
- Customer Agent: Customer segmentation, acquisition growth, top buyers, and churn/at-risk count.
- Inventory Agent: Branch stock health, stockouts, low-stock items, and open alerts.
- Finance Agent: Expenses, waste cost, net profit, profit margin, and payment failures.
- Marketing Agent: Campaign spend, clicks, conversions, and conversion-rate shifts.
- Root Cause Analysis Agent: Cross-domain correlation of problems, hypotheses, and confidence.
- Recommendation Agent: Actionable, evidence-backed next steps per business area.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    BusinessAnomaly,
    Customer,
    Expense,
    MarketingCampaign,
    Order,
    OrderItem,
    PaymentTransaction,
    PurchaseOrder,
    SaleLine,
)
from app.schemas.intelligence import (
    AgentSummaryItem,
    ConfidenceLevel,
    RootCauseAnalysisResponse,
    RootCauseFinding,
)
from app.services.analytics import calculate_sales_analytics, calculate_sales_summary
from app.services.branches import get_restaurant_branch_or_404
from app.services.expenses import calculate_expense_summary
from app.services.intelligence import build_recommendations
from app.services.inventory import get_branch_inventory
from app.services.inventory_alerts import list_inventory_alerts


def _dec_str(val: Decimal | None) -> str:
    if val is None:
        return "0.00"
    return f"{val.quantize(Decimal('0.01'))}"


def run_sales_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> dict[str, Any]:
    analytics = calculate_sales_analytics(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity="monthly",
        item_limit=8,
    )
    # Also compute recent 7d vs prior 7d velocity inside/up to end_date to catch sudden drops
    recent_start = end_date - timedelta(days=6)
    prior_end = recent_start - timedelta(days=1)
    prior_start = prior_end - timedelta(days=6)
    recent_sum = calculate_sales_summary(
        session, restaurant_id, recent_start, end_date, branch_id=branch_id
    )
    prior_sum = calculate_sales_summary(
        session, restaurant_id, prior_start, prior_end, branch_id=branch_id
    )
    recent_rev = recent_sum.revenue if recent_sum else Decimal("0")
    prior_rev = prior_sum.revenue if prior_sum else Decimal("0")
    recent_drop_pct: Decimal | None = None
    if prior_rev > 0:
        recent_drop_pct = ((recent_rev - prior_rev) / prior_rev * Decimal("100")).quantize(
            Decimal("0.01")
        )

    best_item = analytics.top_items[0] if analytics.top_items else None
    return {
        "agent": "Sales Agent",
        "currency": analytics.currency,
        "total_revenue": analytics.total_revenue,
        "completed_orders": analytics.completed_orders,
        "sales_line_count": analytics.total_sales_line_count,
        "average_order_value": analytics.average_order_value,
        "revenue_change_pct": analytics.comparison.revenue_change_pct,
        "recent_7d_revenue": recent_rev,
        "prior_7d_revenue": prior_rev,
        "recent_7d_change_pct": recent_drop_pct,
        "top_product": (
            {
                "name": best_item.item_name,
                "revenue": best_item.revenue,
                "units_sold": best_item.units_sold,
            }
            if best_item
            else None
        ),
        "monthly_series": [
            {"label": pt.label, "revenue": pt.revenue} for pt in analytics.time_series
        ],
        "summary": (
            f"Recorded {analytics.currency} {_dec_str(analytics.total_revenue)} across "
            f"{analytics.completed_orders} completed order(s) "
            f"({analytics.total_sales_line_count} sales lines)."
        ),
    }


def run_customer_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> dict[str, Any]:
    customers = session.scalars(
        select(Customer).where(
            Customer.restaurant_id == restaurant_id,
            Customer.deleted_at.is_(None),
        )
    ).all()

    seg_counts: dict[str, int] = defaultdict(int)
    window_days = max(1, (end_date - start_date).days + 1)
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=window_days - 1)
    new_in_period = 0
    new_in_prev = 0
    for c in customers:
        seg_counts[c.customer_category or "regular"] += 1
        cdate = c.created_at.date()
        if start_date <= cdate <= end_date:
            new_in_period += 1
        elif prev_start <= cdate <= prev_end:
            new_in_prev += 1

    spend_expr = func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0)
    top_stmt = (
        select(
            Customer.id,
            Customer.name,
            Customer.customer_category,
            func.count(func.distinct(Order.id)),
            spend_expr,
        )
        .join(
            Order,
            (Order.customer_id == Customer.id)
            & (Order.restaurant_id == Customer.restaurant_id),
        )
        .join(
            OrderItem,
            (OrderItem.order_id == Order.id)
            & (OrderItem.restaurant_id == Order.restaurant_id),
        )
        .where(
            Customer.restaurant_id == restaurant_id,
            Customer.deleted_at.is_(None),
            Order.status == "completed",
            Order.business_date >= start_date,
            Order.business_date <= end_date,
        )
        .group_by(Customer.id, Customer.name, Customer.customer_category)
        .order_by(spend_expr.desc())
        .limit(5)
    )
    if branch_id is not None:
        top_stmt = top_stmt.where(Order.branch_id == branch_id)
    top_rows = session.execute(top_stmt).all()

    top_customers = [
        {
            "id": str(cid),
            "name": name,
            "category": cat,
            "order_count": int(ocnt),
            "total_spent": Decimal(str(spent or 0)),
        }
        for cid, name, cat, ocnt, spent in top_rows
    ]
    growth_pct: Decimal | None = None
    if new_in_prev > 0:
        growth_pct = (
            Decimal(new_in_period - new_in_prev) / Decimal(new_in_prev) * Decimal("100")
        ).quantize(Decimal("0.01"))

    return {
        "agent": "Customer Agent",
        "total_customers": len(customers),
        "new_customers_in_period": new_in_period,
        "new_customers_prior_period": new_in_prev,
        "customer_growth_pct": growth_pct,
        "segment_counts": dict(seg_counts),
        "at_risk_count": seg_counts.get("at_risk", 0),
        "top_customers": top_customers,
        "summary": (
            f"{len(customers)} total customers ({seg_counts.get('vip', 0)} VIP, "
            f"{seg_counts.get('at_risk', 0)} at-risk); {new_in_period} acquired in range."
        ),
    }


def run_inventory_agent(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    role: str = "owner",
) -> dict[str, Any]:
    inventory = get_branch_inventory(session, restaurant_id, branch_id=branch_id)
    out_of_stock = [i for i in inventory.items if i.current_stock <= 0]
    low_stock = [i for i in inventory.items if i.is_low_stock]
    open_alerts = (
        list_inventory_alerts(
            session, restaurant_id, branch_id=branch_id, status_filter="open"
        ).items
        if role in {"owner", "manager"}
        else []
    )

    overdue_po_stmt = select(func.count(PurchaseOrder.id)).where(
        PurchaseOrder.restaurant_id == restaurant_id,
        PurchaseOrder.status.in_(["submitted", "partially_received"]),
        PurchaseOrder.expected_at.is_not(None),
    )
    if branch_id is not None:
        overdue_po_stmt = overdue_po_stmt.where(PurchaseOrder.branch_id == branch_id)
    overdue_pos = int(session.scalar(overdue_po_stmt) or 0)

    return {
        "agent": "Inventory Agent",
        "total_items": inventory.total_items,
        "low_stock_count": inventory.low_stock_count,
        "out_of_stock_count": len(out_of_stock),
        "reorder_count": inventory.reorder_count,
        "total_stock_value": inventory.total_stock_value,
        "currency": inventory.currency,
        "low_stock_items": [
            {
                "name": i.ingredient_name,
                "branch_name": i.branch_name,
                "current_stock": i.current_stock,
                "unit": i.unit,
            }
            for i in low_stock[:10]
        ],
        "open_alert_count": len(open_alerts),
        "overdue_po_count": overdue_pos,
        "summary": (
            f"Tracking {inventory.total_items} stock balance(s): "
            f"{inventory.low_stock_count} low-stock ({len(out_of_stock)} out of stock), "
            f"{overdue_pos} open/overdue supplier PO(s)."
        ),
    }


def run_finance_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> dict[str, Any]:
    expenses = calculate_expense_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    sales_rev = expenses.sales_revenue
    total_exp = expenses.total_expenses
    waste_cost = expenses.waste_cost
    net_profit = sales_rev - total_exp - waste_cost
    profit_margin: Decimal | None = None
    if sales_rev > 0:
        profit_margin = (net_profit / sales_rev * Decimal("100")).quantize(Decimal("0.01"))

    # Compute monthly P&L over the last 6 months to answer "Which month had highest profit?"
    six_months_ago = end_date.replace(day=1) - timedelta(days=150)
    rev_stmt = select(SaleLine.business_date, SaleLine.total_amount).where(
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.voided_at.is_(None),
        SaleLine.business_date >= six_months_ago,
        SaleLine.business_date <= end_date,
    )
    exp_stmt = select(Expense.expense_date, Expense.amount).where(
        Expense.restaurant_id == restaurant_id,
        Expense.voided_at.is_(None),
        Expense.expense_date >= six_months_ago,
        Expense.expense_date <= end_date,
    )
    if branch_id is not None:
        rev_stmt = rev_stmt.where(SaleLine.branch_id == branch_id)
        exp_stmt = exp_stmt.where(Expense.branch_id == branch_id)

    monthly_rev: dict[str, Decimal] = defaultdict(Decimal)
    monthly_exp: dict[str, Decimal] = defaultdict(Decimal)
    for bdate, amt in session.execute(rev_stmt).all():
        monthly_rev[bdate.strftime("%Y-%m")] += Decimal(str(amt or 0))
    for edate, amt in session.execute(exp_stmt).all():
        monthly_exp[edate.strftime("%Y-%m")] += Decimal(str(amt or 0))

    monthly_profit = {
        m: monthly_rev.get(m, Decimal("0")) - monthly_exp.get(m, Decimal("0"))
        for m in set(monthly_rev.keys()) | set(monthly_exp.keys())
    }
    best_month = max(monthly_profit.items(), key=lambda kv: kv[1]) if monthly_profit else None

    # Payment failure rate
    pay_stmt = select(
        PaymentTransaction.payment_status,
        PaymentTransaction.payment_method,
        PaymentTransaction.amount,
    ).where(
        PaymentTransaction.restaurant_id == restaurant_id,
        PaymentTransaction.transaction_date >= start_date,
        PaymentTransaction.transaction_date <= end_date,
    )
    if branch_id is not None:
        pay_stmt = pay_stmt.where(PaymentTransaction.branch_id == branch_id)
    pay_rows = session.execute(pay_stmt).all()
    total_tx = len(pay_rows)
    failed_tx = sum(1 for st, _m, _a in pay_rows if st == "failed")
    failed_amt = sum(
        (Decimal(str(a or 0)) for st, _m, a in pay_rows if st == "failed"),
        Decimal("0"),
    )
    failure_rate = (
        (Decimal(failed_tx) / Decimal(total_tx) * Decimal("100")).quantize(Decimal("0.01"))
        if total_tx > 0
        else Decimal("0.00")
    )

    top_exp_cat = expenses.by_category[0] if expenses.by_category else None
    return {
        "agent": "Finance Agent",
        "currency": expenses.currency,
        "sales_revenue": sales_rev,
        "total_expenses": total_exp,
        "waste_cost": waste_cost,
        "net_profit": net_profit,
        "profit_margin_pct": profit_margin,
        "top_expense_category": top_exp_cat.category if top_exp_cat else None,
        "top_expense_amount": top_exp_cat.total_amount if top_exp_cat else Decimal("0"),
        "best_profit_month": (
            {"month": best_month[0], "net_profit": best_month[1]} if best_month else None
        ),
        "payment_total_count": total_tx,
        "payment_failed_count": failed_tx,
        "payment_failed_amount": failed_amt,
        "payment_failure_rate_pct": failure_rate,
        "summary": (
            f"Expenses {expenses.currency} {_dec_str(total_exp)}, waste "
            f"{expenses.currency} {_dec_str(waste_cost)}, net profit "
            f"{expenses.currency} {_dec_str(net_profit)}"
            + (f" ({profit_margin}% margin)" if profit_margin is not None else "")
            + f"; {failed_tx}/{total_tx} failed payment(s)."
        ),
    }


def run_marketing_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> dict[str, Any]:
    stmt = select(MarketingCampaign).where(
        MarketingCampaign.restaurant_id == restaurant_id,
        MarketingCampaign.campaign_date >= start_date,
        MarketingCampaign.campaign_date <= end_date,
    )
    if branch_id is not None:
        stmt = stmt.where(
            (MarketingCampaign.branch_id == branch_id) | (MarketingCampaign.branch_id.is_(None))
        )
    campaigns = session.scalars(stmt.order_by(MarketingCampaign.campaign_date.asc())).all()
    total_spend = sum((c.spend for c in campaigns), Decimal("0"))
    total_clicks = sum(c.clicks for c in campaigns)
    total_conv = sum(c.conversions for c in campaigns)
    conv_rate = (
        (Decimal(total_conv) / Decimal(total_clicks) * Decimal("100")).quantize(Decimal("0.01"))
        if total_clicks > 0
        else Decimal("0.00")
    )

    conv_shift_pct: Decimal | None = None
    if len(campaigns) >= 2:
        early = campaigns[: len(campaigns) // 2]
        late = campaigns[len(campaigns) // 2 :]
        early_clicks = sum(c.clicks for c in early)
        late_clicks = sum(c.clicks for c in late)
        early_rate = (sum(c.conversions for c in early) / early_clicks) if early_clicks > 0 else 0.0
        late_rate = (sum(c.conversions for c in late) / late_clicks) if late_clicks > 0 else 0.0
        if early_rate > 0:
            conv_shift_pct = Decimal(
                str(round(((late_rate - early_rate) / early_rate) * 100, 2))
            )

    return {
        "agent": "Marketing Agent",
        "campaign_count": len(campaigns),
        "total_spend": total_spend,
        "total_clicks": total_clicks,
        "total_conversions": total_conv,
        "conversion_rate_pct": conv_rate,
        "conversion_shift_pct": conv_shift_pct,
        "campaigns": [
            {
                "name": c.campaign_name,
                "channel": c.channel,
                "spend": c.spend,
                "clicks": c.clicks,
                "conversions": c.conversions,
            }
            for c in campaigns
        ],
        "summary": (
            f"{len(campaigns)} campaign(s): {total_clicks} clicks, {total_conv} conversions "
            f"({conv_rate}% conversion rate)."
            if campaigns
            else "No marketing campaign records in selected period."
        ),
    }


def run_root_cause_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    sales_data: dict[str, Any],
    customer_data: dict[str, Any],
    inventory_data: dict[str, Any],
    finance_data: dict[str, Any],
    marketing_data: dict[str, Any],
) -> list[RootCauseFinding]:
    findings: list[RootCauseFinding] = []
    cur = finance_data["currency"]

    open_anomalies = session.scalars(
        select(BusinessAnomaly)
        .where(
            BusinessAnomaly.restaurant_id == restaurant_id,
            BusinessAnomaly.status == "open",
        )
        .order_by(BusinessAnomaly.detected_at.desc())
        .limit(10)
    ).all()

    # 1. Sudden revenue drop or decreased sales
    rev_delta = sales_data.get("recent_7d_change_pct")
    if rev_delta is not None and rev_delta <= Decimal("-10"):
        hypotheses = [
            "Reduced recent order velocity compared to the preceding 7-day baseline."
        ]
        if inventory_data["out_of_stock_count"] > 0 or inventory_data["low_stock_count"] > 0:
            hypotheses.append(
                f"Active stockouts/low-stock ({inventory_data['low_stock_count']} item(s)) "
                "may be restricting availability of popular dishes."
            )
        if finance_data["payment_failed_count"] > 0:
            hypotheses.append(
                f"{finance_data['payment_failed_count']} failed payment transaction(s) "
                "coincide with the recent revenue dip."
            )
        if (
            marketing_data.get("conversion_shift_pct") is not None
            and marketing_data["conversion_shift_pct"] < Decimal("-15")
        ):
            hypotheses.append(
                f"Campaign conversion rate shifted by {marketing_data['conversion_shift_pct']}%."
            )
        conf: ConfidenceLevel = "high" if len(hypotheses) >= 3 else "medium"
        findings.append(
            RootCauseFinding(
                id="rca-revenue-drop",
                detected_problem="Recent 7-day revenue drop",
                affected_metric="7-day Sales Revenue",
                supporting_data=(
                    f"Recent 7d revenue {cur} {_dec_str(sales_data['recent_7d_revenue'])} vs "
                    f"prior 7d {cur} {_dec_str(sales_data['prior_7d_revenue'])} ({rev_delta}%)."
                ),
                possible_root_causes=hypotheses,
                confidence_level=conf,
                recommended_actions=[
                    "Replenish out-of-stock / critical ingredients immediately.",
                    "Inspect failed payment logs in Sales & Orders.",
                    "Promote high-margin Dishes via top-performing channels.",
                ],
            )
        )

    # 2. Inventory shortages
    if inventory_data["low_stock_count"] > 0 or inventory_data["out_of_stock_count"] > 0:
        shortage_names = ", ".join(
            f"{i['name']} ({i['current_stock']} {i['unit']})"
            for i in inventory_data["low_stock_items"][:5]
        )
        hypotheses = [
            "Stock levels dropped at or below configured thresholds (<=5 units) without restock."
        ]
        if inventory_data["overdue_po_count"] > 0:
            hypotheses.append(
                f"{inventory_data['overdue_po_count']} open/overdue supplier purchase order(s) "
                "have not yet been received."
            )
        findings.append(
            RootCauseFinding(
                id="rca-inventory-shortage",
                detected_problem="Inventory shortages and stockout risk",
                affected_metric="Branch Ingredient Stock Levels",
                supporting_data=(
                    f"{inventory_data['low_stock_count']} low-stock balance(s), "
                    f"{inventory_data['out_of_stock_count']} out-of-stock: {shortage_names}."
                ),
                possible_root_causes=hypotheses,
                confidence_level="high",
                recommended_actions=[
                    "Follow up on pending/overdue supplier deliveries.",
                    "Create or submit purchase orders for depleted ingredients.",
                ],
            )
        )

    # 3. Increased expenses / low profit margin
    margin = finance_data.get("profit_margin_pct")
    if finance_data["total_expenses"] > 0 and (
        finance_data["net_profit"] < 0 or (margin is not None and margin < Decimal("15"))
    ):
        findings.append(
            RootCauseFinding(
                id="rca-expense-pressure",
                detected_problem="Elevated expenses compressing net operating margin",
                affected_metric="Net Profit & Profit Margin",
                supporting_data=(
                    f"Expenses {cur} {_dec_str(finance_data['total_expenses'])} + waste "
                    f"{cur} {_dec_str(finance_data['waste_cost'])} vs revenue "
                    f"{cur} {_dec_str(finance_data['sales_revenue'])} "
                    f"(margin: {margin if margin is not None else 'N/A'}%)."
                ),
                possible_root_causes=[
                    f"Highest expense category is '{finance_data['top_expense_category']}' "
                    f"({cur} {_dec_str(finance_data['top_expense_amount'])}).",
                    "Fixed overhead and ingredient waste are compressing net operating margin.",
                ],
                confidence_level="high" if finance_data["net_profit"] < 0 else "medium",
                recommended_actions=[
                    "Audit recurring expenses in the top cost category.",
                    "Tighten batch prep controls to reduce ingredient spoilage.",
                ],
            )
        )

    # 4. Payment failures
    if finance_data["payment_failed_count"] > 0:
        findings.append(
            RootCauseFinding(
                id="rca-payment-failures",
                detected_problem="Failed customer payment transactions",
                affected_metric="Payment Success Rate",
                supporting_data=(
                    f"{finance_data['payment_failed_count']} failed transaction(s) out of "
                    f"{finance_data['payment_total_count']} "
                    f"({finance_data['payment_failure_rate_pct']}%, value {cur} "
                    f"{_dec_str(finance_data['payment_failed_amount'])})."
                ),
                possible_root_causes=[
                    "Transient UPI/gateway timeouts or unrecovered abandoned online checkouts."
                ],
                confidence_level="high" if finance_data["payment_failed_count"] >= 2 else "medium",
                recommended_actions=[
                    "Verify POS UPI QR and online payment gateway retry handling.",
                ],
            )
        )

    # 5. Customer retention / at-risk loss
    at_risk = customer_data.get("at_risk_count", 0)
    cust_growth = customer_data.get("customer_growth_pct")
    if at_risk > 0 or (cust_growth is not None and cust_growth < 0):
        findings.append(
            RootCauseFinding(
                id="rca-customer-loss",
                detected_problem="Customer retention & acquisition slowdown signal",
                affected_metric="Active & At-Risk Customers",
                supporting_data=(
                    f"{at_risk} customer(s) flagged 'at_risk' out of "
                    f"{customer_data['total_customers']} total; new acquisitions: "
                    f"{customer_data['new_customers_in_period']} vs "
                    f"{customer_data['new_customers_prior_period']} prior."
                ),
                possible_root_causes=[
                    "Repeat customers may have paused ordering after stockouts or delays "
                    "(hypothesis requiring outreach confirmation)."
                ],
                confidence_level="medium" if at_risk >= 2 else "low",
                recommended_actions=[
                    "Run targeted win-back offers for at-risk patrons on top-margin items.",
                ],
            )
        )

    # 6. Marketing conversion shift
    conv_shift = marketing_data.get("conversion_shift_pct")
    if conv_shift is not None and conv_shift <= Decimal("-20"):
        findings.append(
            RootCauseFinding(
                id="rca-marketing-shift",
                detected_problem="Marketing campaign conversion rate decline",
                affected_metric="Campaign Conversion Rate",
                supporting_data=(
                    f"Latest campaigns shifted {conv_shift}% vs earlier campaigns in period "
                    f"(overall {marketing_data['conversion_rate_pct']}% across "
                    f"{marketing_data['total_clicks']} clicks)."
                ),
                possible_root_causes=[
                    "Ad creative fatigue or lower conversion on generic search compared to combos."
                ],
                confidence_level="medium",
                recommended_actions=[
                    "Reallocate spend toward higher-converting channels (e.g. weekend combos).",
                ],
            )
        )

    # Include any ML anomaly detections as additional supporting signals if none fired
    if open_anomalies and not findings:
        first_a = open_anomalies[0]
        findings.append(
            RootCauseFinding(
                id="rca-ml-anomaly",
                detected_problem=f"Statistical anomaly detected on {first_a.metric_name}",
                affected_metric=first_a.metric_name,
                supporting_data=(
                    f"Observed {first_a.observed_value} vs expected {first_a.expected_value}. "
                    f"{first_a.explanation}"
                ),
                possible_root_causes=[first_a.explanation],
                confidence_level="medium",
                recommended_actions=[
                    "Inspect Intelligence Radar for branch-level anomaly context."
                ],
            )
        )

    return findings


def run_recommendation_agent(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    rca_findings: list[RootCauseFinding],
) -> list[dict[str, str]]:
    base_recs = build_recommendations(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    recs = [
        {
            "priority": r.priority,
            "domain": r.domain,
            "title": r.title,
            "rationale": r.rationale,
            "evidence": r.evidence,
        }
        for r in base_recs.recommendations
    ]
    for finding in rca_findings:
        if finding.recommended_actions and not any(
            finding.detected_problem.lower() in r["title"].lower() for r in recs
        ):
            recs.append(
                {
                    "priority": "high" if finding.confidence_level == "high" else "medium",
                    "domain": "root_cause",
                    "title": finding.recommended_actions[0],
                    "rationale": finding.detected_problem,
                    "evidence": finding.supporting_data,
                }
            )
    return recs[:8]


def run_multi_agent_analysis(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    role: str = "owner",
) -> tuple[dict[str, Any], RootCauseAnalysisResponse]:
    """Coordinate all 7 domain/RCA/recommendation agents and return structured results."""
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    sales_data = run_sales_agent(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    customer_data = run_customer_agent(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    inventory_data = run_inventory_agent(
        session, restaurant_id, branch_id=branch_id, role=role
    )
    finance_data = run_finance_agent(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    marketing_data = run_marketing_agent(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    rca_findings = run_root_cause_agent(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        sales_data=sales_data,
        customer_data=customer_data,
        inventory_data=inventory_data,
        finance_data=finance_data,
        marketing_data=marketing_data,
    )
    recommendations = run_recommendation_agent(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        rca_findings=rca_findings,
    )

    agent_summaries = [
        AgentSummaryItem(agent="Sales Agent", summary=sales_data["summary"]),
        AgentSummaryItem(agent="Customer Agent", summary=customer_data["summary"]),
        AgentSummaryItem(agent="Inventory Agent", summary=inventory_data["summary"]),
        AgentSummaryItem(agent="Finance Agent", summary=finance_data["summary"]),
        AgentSummaryItem(agent="Marketing Agent", summary=marketing_data["summary"]),
        AgentSummaryItem(
            agent="Root Cause Analysis Agent",
            summary=f"Identified {len(rca_findings)} cross-domain issue(s).",
        ),
        AgentSummaryItem(
            agent="Recommendation Agent",
            summary=f"Generated {len(recommendations)} prioritized action(s).",
        ),
    ]

    rca_response = RootCauseAnalysisResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=sales_data["currency"],
        agents=agent_summaries,
        findings=rca_findings,
    )

    bundle = {
        "sales_agent": sales_data,
        "customer_agent": customer_data,
        "inventory_agent": inventory_data,
        "finance_agent": finance_data,
        "marketing_agent": marketing_data,
        "root_cause_findings": [f.model_dump() for f in rca_findings],
        "recommendation_agent": recommendations,
        "agent_summaries": [a.model_dump() for a in agent_summaries],
    }
    return bundle, rca_response
