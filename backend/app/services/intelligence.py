from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ForecastRun, PurchaseOrder
from app.schemas.intelligence import (
    ActionRecommendation,
    IntelligenceRadarResponse,
    IntelligenceSignal,
    RecommendationsResponse,
)
from app.services.analytics import calculate_sales_analytics
from app.services.branches import get_restaurant_branch_or_404
from app.services.expenses import calculate_expense_summary
from app.services.inventory import get_branch_inventory
from app.services.menu import calculate_menu_profitability


def build_intelligence_radar(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> IntelligenceRadarResponse:
    """Synthesize deterministic signals across sales, inventory, waste, expenses, menu, and POs."""
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    analytics = calculate_sales_analytics(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    inventory = get_branch_inventory(session, restaurant_id, branch_id=branch_id)
    expenses = calculate_expense_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    profitability = calculate_menu_profitability(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )

    forecast_stmt = select(ForecastRun).where(ForecastRun.restaurant_id == restaurant_id)
    if branch_id is not None:
        forecast_stmt = forecast_stmt.where(ForecastRun.branch_id == branch_id)
    else:
        forecast_stmt = forecast_stmt.where(ForecastRun.branch_id.is_(None))
    latest_forecast = session.scalar(
        forecast_stmt.order_by(ForecastRun.created_at.desc()).limit(1)
    )

    overdue_po_stmt = select(func.count(PurchaseOrder.id)).where(
        PurchaseOrder.restaurant_id == restaurant_id,
        PurchaseOrder.status.in_(["submitted", "partially_received"]),
        PurchaseOrder.expected_at.is_not(None),
        PurchaseOrder.expected_at < datetime.now(UTC),
    )
    if branch_id is not None:
        overdue_po_stmt = overdue_po_stmt.where(PurchaseOrder.branch_id == branch_id)
    overdue_po_count = int(session.scalar(overdue_po_stmt) or 0)

    signals: list[IntelligenceSignal] = []

    # 1. Sales momentum signal
    rev_change = analytics.comparison.revenue_change_pct
    if analytics.total_sales_line_count == 0:
        signals.append(
            IntelligenceSignal(
                id="sales-empty",
                domain="sales",
                severity="warning",
                title="No sales recorded in period",
                summary="No sales lines or completed orders were found in the selected range.",
                metric_label="Period revenue",
                metric_value=f"{analytics.currency} 0.00",
                action_route="/sales",
            )
        )
    elif rev_change is not None and rev_change < Decimal("-10"):
        signals.append(
            IntelligenceSignal(
                id="sales-decline",
                domain="sales",
                severity="warning",
                title="Revenue declined vs prior period",
                summary=(
                    f"Revenue dropped {rev_change}% compared to "
                    f"{analytics.comparison.previous_start_date}..{analytics.comparison.previous_end_date}."
                ),
                metric_label="Revenue change",
                metric_value=f"{rev_change}%",
                action_route="/analytics",
            )
        )
    else:
        signals.append(
            IntelligenceSignal(
                id="sales-active",
                domain="sales",
                severity="info",
                title="Sales activity tracked",
                summary=(
                    f"{analytics.completed_orders} completed orders and "
                    f"{analytics.total_sales_line_count} sales lines recorded."
                ),
                metric_label="Total revenue",
                metric_value=f"{analytics.currency} {analytics.total_revenue:.2f}",
                action_route="/analytics",
            )
        )

    # 2. Inventory low-stock signal
    if inventory.low_stock_count > 0:
        signals.append(
            IntelligenceSignal(
                id="inventory-low-stock",
                domain="inventory",
                severity="critical",
                title="Low-stock branch alerts active",
                summary=(
                    f"{inventory.low_stock_count} branch ingredient balance(s) are at or below "
                    "their low-stock threshold."
                ),
                metric_label="Low-stock items",
                metric_value=str(inventory.low_stock_count),
                action_route="/inventory",
            )
        )
    elif inventory.reorder_count > 0:
        signals.append(
            IntelligenceSignal(
                id="inventory-reorder",
                domain="inventory",
                severity="warning",
                title="Reorder levels reached",
                summary=f"{inventory.reorder_count} branch ingredient(s) reached reorder level.",
                metric_label="Reorder items",
                metric_value=str(inventory.reorder_count),
                action_route="/purchases",
            )
        )
    else:
        signals.append(
            IntelligenceSignal(
                id="inventory-healthy",
                domain="inventory",
                severity="info",
                title="Branch inventory within thresholds",
                summary=f"Tracking {inventory.total_items} branch ingredient balance(s).",
                metric_label="Stock value",
                metric_value=f"{inventory.currency} {inventory.total_stock_value:.2f}",
                action_route="/inventory",
            )
        )

    # 3. Waste & Expense operating pressure
    if expenses.net_operating_result < 0:
        signals.append(
            IntelligenceSignal(
                id="finance-negative-net",
                domain="expenses",
                severity="critical",
                title="Expenses and waste exceed sales revenue",
                summary=(
                    f"Operational expenses ({expenses.currency} {expenses.total_expenses:.2f}) and "
                    f"waste ({expenses.currency} {expenses.waste_cost:.2f}) exceed sales revenue."
                ),
                metric_label="Net operating",
                metric_value=f"{expenses.currency} {expenses.net_operating_result:.2f}",
                action_route="/expenses",
            )
        )
    if expenses.waste_cost > 0:
        signals.append(
            IntelligenceSignal(
                id="waste-cost",
                domain="waste",
                severity="warning"
                if analytics.total_revenue > 0
                and (expenses.waste_cost / analytics.total_revenue) > Decimal("0.05")
                else "info",
                title="Ingredient waste cost recorded",
                summary=(
                    "Linked waste records contributed measurable ingredient cost in this period."
                ),
                metric_label="Waste cost",
                metric_value=f"{expenses.currency} {expenses.waste_cost:.2f}",
                action_route="/waste",
            )
        )

    # 4. Menu profitability & recipe coverage
    uncosted_count = profitability.quadrant_counts.get("uncosted", 0)
    dog_count = profitability.quadrant_counts.get("dog", 0)
    if uncosted_count > 0:
        signals.append(
            IntelligenceSignal(
                id="menu-uncosted",
                domain="menu",
                severity="warning",
                title="Menu items missing recipe costing",
                summary=f"{uncosted_count} menu item(s) lack complete recipe ingredient costs.",
                metric_label="Uncosted items",
                metric_value=str(uncosted_count),
                action_route="/recipes",
            )
        )
    if dog_count > 0:
        signals.append(
            IntelligenceSignal(
                id="menu-dogs",
                domain="menu",
                severity="warning",
                title="Low-popularity, low-margin menu items",
                summary=f"{dog_count} menu item(s) fall in the Menu Engineering 'Dog' quadrant.",
                metric_label="Dog items",
                metric_value=str(dog_count),
                action_route="/menu-profitability",
            )
        )

    # 5. Forecast readiness
    if latest_forecast is None or latest_forecast.status != "ready":
        signals.append(
            IntelligenceSignal(
                id="forecast-unready",
                domain="forecast",
                severity="info",
                title="Demand forecast needs more history",
                summary=(
                    "At least 24 distinct sales days in a 28-day window are required "
                    "for forecasting."
                ),
                metric_label="Forecast status",
                metric_value="Pending data",
                action_route="/forecasts",
            )
        )

    # 6. Overdue purchase orders
    if overdue_po_count > 0:
        signals.append(
            IntelligenceSignal(
                id="procurement-overdue-pos",
                domain="procurement",
                severity="warning",
                title="Overdue supplier purchase orders",
                summary=(
                    f"{overdue_po_count} open purchase order(s) passed their "
                    "expected delivery date."
                ),
                metric_label="Overdue POs",
                metric_value=str(overdue_po_count),
                action_route="/purchases",
            )
        )

    return IntelligenceRadarResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=analytics.currency,
        critical_count=sum(1 for s in signals if s.severity == "critical"),
        warning_count=sum(1 for s in signals if s.severity == "warning"),
        info_count=sum(1 for s in signals if s.severity == "info"),
        signals=signals,
    )


def build_recommendations(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> RecommendationsResponse:
    """Generate prioritized, evidence-backed recommendations from verified operational signals."""
    radar = build_intelligence_radar(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    recs: list[ActionRecommendation] = []
    signal_ids = {s.id: s for s in radar.signals}

    if "inventory-low-stock" in signal_ids or "inventory-reorder" in signal_ids:
        sig = signal_ids.get("inventory-low-stock") or signal_ids["inventory-reorder"]
        recs.append(
            ActionRecommendation(
                id="rec-reorder-stock",
                priority="high" if sig.severity == "critical" else "medium",
                domain="inventory",
                title="Create purchase orders for low-stock ingredients",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/purchases",
                target_label="Open purchases",
            )
        )

    if "finance-negative-net" in signal_ids:
        sig = signal_ids["finance-negative-net"]
        recs.append(
            ActionRecommendation(
                id="rec-review-expenses",
                priority="high",
                domain="expenses",
                title="Audit branch expenses and overhead",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/expenses",
                target_label="Review expenses",
            )
        )

    if "waste-cost" in signal_ids and signal_ids["waste-cost"].severity == "warning":
        sig = signal_ids["waste-cost"]
        recs.append(
            ActionRecommendation(
                id="rec-reduce-waste",
                priority="high",
                domain="waste",
                title="Review high-waste ingredients and prep quantities",
                rationale="Waste cost exceeds 5% of recorded sales revenue in this period.",
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/waste",
                target_label="Inspect waste",
            )
        )

    if "menu-uncosted" in signal_ids:
        sig = signal_ids["menu-uncosted"]
        recs.append(
            ActionRecommendation(
                id="rec-complete-recipes",
                priority="medium",
                domain="menu",
                title="Complete missing menu item recipes",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/recipes",
                target_label="Edit recipes",
            )
        )

    if "menu-dogs" in signal_ids:
        sig = signal_ids["menu-dogs"]
        recs.append(
            ActionRecommendation(
                id="rec-reprice-dogs",
                priority="medium",
                domain="menu",
                title="Re-evaluate pricing or recipe cost on Dog menu items",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/menu-profitability",
                target_label="Menu profitability",
            )
        )

    if "sales-decline" in signal_ids:
        sig = signal_ids["sales-decline"]
        recs.append(
            ActionRecommendation(
                id="rec-investigate-sales",
                priority="medium",
                domain="sales",
                title="Inspect branch and category sales trends",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/analytics",
                target_label="Open analytics",
            )
        )

    if "forecast-unready" in signal_ids:
        sig = signal_ids["forecast-unready"]
        recs.append(
            ActionRecommendation(
                id="rec-import-history",
                priority="low",
                domain="forecast",
                title="Import historical sales to unlock demand forecasting",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/data",
                target_label="Import sales CSV",
            )
        )

    if "procurement-overdue-pos" in signal_ids:
        sig = signal_ids["procurement-overdue-pos"]
        recs.append(
            ActionRecommendation(
                id="rec-follow-up-overdue-pos",
                priority="high",
                domain="procurement",
                title="Follow up on overdue supplier deliveries",
                rationale=sig.summary,
                evidence=f"{sig.metric_label}: {sig.metric_value}",
                target_route="/purchases",
                target_label="Open purchases",
            )
        )

    return RecommendationsResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=radar.currency,
        recommendations=recs,
    )
