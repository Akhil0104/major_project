from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order, OrderItem
from app.schemas.chart_analytics import (
    AnalyticsChartsResponse,
    ChartDataset,
    StructuredChart,
)
from app.services.analytics import calculate_sales_analytics
from app.services.branches import get_restaurant_branch_or_404
from app.services.expenses import calculate_expense_summary
from app.services.forecast import get_latest_forecast
from app.services.inventory import get_branch_inventory
from app.services.procurement_analytics import get_procurement_analytics


def build_analytics_charts(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    granularity: Literal["daily", "weekly", "monthly", "yearly"] = "daily",
) -> AnalyticsChartsResponse:
    """Build deterministic structured charts from verified PostgreSQL operational tables."""
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    sales = calculate_sales_analytics(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity=granularity,
    )
    expenses = calculate_expense_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
    inventory = get_branch_inventory(session, restaurant_id, branch_id=branch_id)
    procurement = get_procurement_analytics(
        session, restaurant_id, branch_id=branch_id, start_date=start_date, end_date=end_date
    )
    latest_forecast = get_latest_forecast(session, restaurant_id, branch_id=branch_id)

    charts: list[StructuredChart] = []

    # 1. Sales Trend (Line)
    charts.append(
        StructuredChart(
            id="sales-trend",
            chart_type="line",
            title=f"{granularity.capitalize()} sales revenue trend",
            labels=[p.label for p in sales.time_series],
            datasets=[
                ChartDataset(
                    label=f"Revenue ({sales.currency})",
                    data=[float(p.revenue) for p in sales.time_series],
                ),
                ChartDataset(
                    label="Units sold",
                    data=[float(p.units_sold) for p in sales.time_series],
                ),
            ],
            unit=sales.currency,
        )
    )

    # 2. Revenue vs Expenses vs Waste vs Net Operating (Bar)
    charts.append(
        StructuredChart(
            id="revenue-profit-summary",
            chart_type="bar",
            title="Revenue, operating costs & net result",
            labels=["Revenue", "Expenses", "Waste cost", "Net operating"],
            datasets=[
                ChartDataset(
                    label=sales.currency,
                    data=[
                        float(sales.total_revenue),
                        float(expenses.total_expenses),
                        float(expenses.waste_cost),
                        float(expenses.net_operating_result),
                    ],
                )
            ],
            unit=sales.currency,
        )
    )

    # 3. Top Products (Bar)
    charts.append(
        StructuredChart(
            id="top-products",
            chart_type="bar",
            title="Top-selling products by revenue",
            labels=[item.item_name for item in sales.top_items[:8]],
            datasets=[
                ChartDataset(
                    label=f"Revenue ({sales.currency})",
                    data=[float(item.revenue) for item in sales.top_items[:8]],
                )
            ],
            unit=sales.currency,
        )
    )

    # 4. Branch Comparison (Bar)
    charts.append(
        StructuredChart(
            id="branch-comparison",
            chart_type="bar",
            title="Branch revenue comparison",
            labels=[b.branch_name for b in sales.branch_comparison],
            datasets=[
                ChartDataset(
                    label=f"Revenue ({sales.currency})",
                    data=[float(b.revenue) for b in sales.branch_comparison],
                )
            ],
            unit=sales.currency,
        )
    )

    # 5. Expense Breakdown (Donut)
    charts.append(
        StructuredChart(
            id="expense-breakdown",
            chart_type="donut",
            title="Expense breakdown by category",
            labels=[c.category for c in expenses.by_category],
            datasets=[
                ChartDataset(
                    label=sales.currency,
                    data=[float(c.total_amount) for c in expenses.by_category],
                )
            ],
            unit=sales.currency,
        )
    )

    # 6. Inventory & Low-Stock Analysis (Bar)
    top_inv = sorted(inventory.items, key=lambda i: i.current_stock)[:8]
    charts.append(
        StructuredChart(
            id="inventory-stock-levels",
            chart_type="bar",
            title="Branch inventory stock vs reorder level",
            labels=[i.ingredient_name for i in top_inv],
            datasets=[
                ChartDataset(
                    label="Current stock",
                    data=[float(i.current_stock) for i in top_inv],
                ),
                ChartDataset(
                    label="Reorder level",
                    data=[float(i.reorder_level or 0) for i in top_inv],
                ),
            ],
        )
    )

    # 7. Supplier & Purchase Spend (Bar)
    charts.append(
        StructuredChart(
            id="supplier-spend",
            chart_type="bar",
            title="Supplier purchase spend",
            labels=[s.supplier_name for s in procurement.by_supplier[:8]],
            datasets=[
                ChartDataset(
                    label=f"Ordered ({sales.currency})",
                    data=[float(s.ordered_spend) for s in procurement.by_supplier[:8]],
                ),
                ChartDataset(
                    label=f"Received ({sales.currency})",
                    data=[float(s.received_spend) for s in procurement.by_supplier[:8]],
                ),
            ],
            unit=sales.currency,
        )
    )

    # 8. Customer Purchase Trends (Bar)
    cust_spend_expr = func.coalesce(func.sum(OrderItem.quantity * OrderItem.unit_price), 0)
    cust_stmt = (
        select(Customer.name, cust_spend_expr)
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
            Order.restaurant_id == restaurant_id,
            Order.status == "completed",
            Order.business_date >= start_date,
            Order.business_date <= end_date,
        )
        .group_by(Customer.id, Customer.name)
        .order_by(cust_spend_expr.desc())
        .limit(8)
    )
    if branch_id is not None:
        cust_stmt = cust_stmt.where(Order.branch_id == branch_id)
    cust_rows = session.execute(cust_stmt).all()
    charts.append(
        StructuredChart(
            id="customer-purchase-trends",
            chart_type="bar",
            title="Top customers by completed order spend",
            labels=[str(name) for name, _ in cust_rows],
            datasets=[
                ChartDataset(
                    label=f"Spend ({sales.currency})",
                    data=[float(total) for _, total in cust_rows],
                )
            ],
            unit=sales.currency,
        )
    )

    # 9. Demand Forecast Trend (Line)
    if latest_forecast is not None and latest_forecast[1]:
        pts = latest_forecast[1][:14]
        charts.append(
            StructuredChart(
                id="demand-forecast-trend",
                chart_type="line",
                title=f"Demand forecast ({latest_forecast[0].model_version})",
                labels=[f"{p.forecast_date.isoformat()} · {p.item_name}" for p in pts],
                datasets=[
                    ChartDataset(
                        label="Expected units",
                        data=[float(p.expected_quantity) for p in pts],
                    )
                ],
                unit="units",
            )
        )

    return AnalyticsChartsResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        currency=sales.currency,
        charts=charts,
    )
