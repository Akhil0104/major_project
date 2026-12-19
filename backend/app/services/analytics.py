import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Branch, MenuCategory, MenuItem, Order, OrderItem, Restaurant, SaleLine
from app.schemas.sales import (
    AnalyticsGranularity,
    BranchPerformanceMetric,
    CategoryPerformanceMetric,
    ItemSalesPerformanceMetric,
    PeriodComparisonSummary,
    SalesAnalyticsResponse,
    SalesReportType,
    SalesSourceMetric,
    SalesTimeSeriesPoint,
)
from app.services.branches import get_restaurant_branch_or_404

MONEY_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")
MAX_ANALYTICS_DAYS = 366
MAX_EXPORT_LINES = 10_000
VALID_GRANULARITIES = {"daily", "weekly", "monthly", "yearly"}
VALID_REPORT_TYPES = {
    "daily_summary",
    "branch_comparison",
    "item_performance",
    "category_performance",
    "sales_lines",
}
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _quantize_pct(value: Decimal) -> Decimal:
    return value.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)


def _compute_share_pct(part: Decimal, total: Decimal) -> Decimal:
    if total <= 0 or part <= 0:
        return Decimal("0.00")
    return _quantize_pct((part / total) * Decimal("100"))


def _compute_change_pct(current_val: Decimal, previous_val: Decimal) -> Decimal | None:
    if previous_val <= 0:
        return None
    return _quantize_pct(((current_val - previous_val) / previous_val) * Decimal("100"))


def _validate_date_range(start_date: date, end_date: date) -> None:
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if (end_date - start_date).days + 1 > MAX_ANALYTICS_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Analytics date range cannot exceed {MAX_ANALYTICS_DAYS} days.",
        )


def _bucket_bounds(day: date, granularity: AnalyticsGranularity) -> tuple[date, date, str]:
    if granularity == "daily":
        return day, day, day.isoformat()
    if granularity == "weekly":
        week_start = day - timedelta(days=day.weekday())
        week_end = week_start + timedelta(days=6)
        return week_start, week_end, f"Week of {week_start.isoformat()}"
    if granularity == "yearly":
        year_start = date(day.year, 1, 1)
        year_end = date(day.year, 12, 31)
        return year_start, year_end, str(day.year)
    month_start = day.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    month_end = next_month - timedelta(days=1)
    return month_start, month_end, month_start.strftime("%b %Y")


def _iter_period_buckets(
    start_date: date,
    end_date: date,
    granularity: AnalyticsGranularity,
) -> list[tuple[date, date, str]]:
    buckets: list[tuple[date, date, str]] = []
    seen_starts: set[date] = set()
    cursor = start_date
    while cursor <= end_date:
        b_start, b_end, label = _bucket_bounds(cursor, granularity)
        if b_start not in seen_starts:
            seen_starts.add(b_start)
            clamped_start = max(b_start, start_date)
            clamped_end = min(b_end, end_date)
            buckets.append((clamped_start, clamped_end, label))
        if granularity == "daily":
            cursor = cursor + timedelta(days=1)
        elif granularity == "weekly":
            cursor = b_end + timedelta(days=1)
        else:
            cursor = b_end + timedelta(days=1)
    return buckets


def _sanitize_csv_text(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


@dataclass(frozen=True)
class SalesSummary:
    currency: str
    revenue: Decimal
    units_sold: Decimal
    sales_line_count: int
    latest_business_date: date | None


def calculate_sales_summary(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> SalesSummary | None:
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        return None

    conditions = [
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.voided_at.is_(None),
        SaleLine.business_date >= start_date,
        SaleLine.business_date <= end_date,
    ]
    if branch_id is not None:
        conditions.append(SaleLine.branch_id == branch_id)

    row = session.execute(
        select(
            func.coalesce(func.sum(SaleLine.total_amount), Decimal("0")),
            func.coalesce(func.sum(SaleLine.quantity), Decimal("0")),
            func.count(SaleLine.id),
            func.max(SaleLine.business_date),
        ).where(*conditions)
    ).one()
    return SalesSummary(
        currency=currency,
        revenue=row[0],
        units_sold=row[1],
        sales_line_count=row[2],
        latest_business_date=row[3],
    )


def calculate_sales_analytics(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    granularity: AnalyticsGranularity = "daily",
    item_limit: int = 10,
) -> SalesAnalyticsResponse:
    """Compute SQL-backed time-series, comparison, branch, item, and category analytics."""
    _validate_date_range(start_date, end_date)
    if granularity not in VALID_GRANULARITIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid analytics granularity.",
        )

    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    period_days = (end_date - start_date).days + 1
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=period_days - 1)

    sale_conditions = [
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.voided_at.is_(None),
        SaleLine.business_date >= start_date,
        SaleLine.business_date <= end_date,
    ]
    if branch_id is not None:
        sale_conditions.append(SaleLine.branch_id == branch_id)

    grouped_sales = session.execute(
        select(
            SaleLine.business_date,
            SaleLine.branch_id,
            SaleLine.source,
            func.coalesce(func.sum(SaleLine.total_amount), Decimal("0")),
            func.coalesce(func.sum(SaleLine.quantity), Decimal("0")),
            func.count(SaleLine.id),
        )
        .where(*sale_conditions)
        .group_by(SaleLine.business_date, SaleLine.branch_id, SaleLine.source)
    ).all()

    total_revenue = Decimal("0")
    total_units_sold = Decimal("0")
    total_sales_line_count = 0

    bucket_sales: dict[date, tuple[Decimal, Decimal, int]] = {}
    source_totals: dict[str, tuple[Decimal, Decimal, int]] = {}
    branch_sale_totals: dict[UUID | None, tuple[Decimal, Decimal, int]] = {}

    for b_date, row_branch_id, source, row_rev, row_qty, row_count in grouped_sales:
        total_revenue += row_rev
        total_units_sold += row_qty
        total_sales_line_count += int(row_count)

        bucket_start, _, _ = _bucket_bounds(b_date, granularity)
        b_rev, b_qty, b_cnt = bucket_sales.get(bucket_start, (Decimal("0"), Decimal("0"), 0))
        bucket_sales[bucket_start] = (b_rev + row_rev, b_qty + row_qty, b_cnt + int(row_count))

        s_rev, s_qty, s_cnt = source_totals.get(source, (Decimal("0"), Decimal("0"), 0))
        source_totals[source] = (s_rev + row_rev, s_qty + row_qty, s_cnt + int(row_count))

        br_rev, br_qty, br_cnt = branch_sale_totals.get(
            row_branch_id, (Decimal("0"), Decimal("0"), 0)
        )
        branch_sale_totals[row_branch_id] = (
            br_rev + row_rev,
            br_qty + row_qty,
            br_cnt + int(row_count),
        )

    total_revenue = _quantize_money(total_revenue)
    total_units_sold = _quantize_money(total_units_sold)

    # Completed order counts and financial totals (by date & branch)
    order_conditions = [
        Order.restaurant_id == restaurant_id,
        Order.status == "completed",
        Order.business_date >= start_date,
        Order.business_date <= end_date,
    ]
    if branch_id is not None:
        order_conditions.append(Order.branch_id == branch_id)

    order_count_rows = session.execute(
        select(Order.business_date, Order.branch_id, func.count(Order.id))
        .where(*order_conditions)
        .group_by(Order.business_date, Order.branch_id)
    ).all()

    completed_orders = 0
    bucket_orders: dict[date, int] = defaultdict(int)
    branch_order_counts: dict[UUID, int] = defaultdict(int)
    for b_date, ord_branch_id, cnt in order_count_rows:
        int_cnt = int(cnt)
        completed_orders += int_cnt
        b_start, _, _ = _bucket_bounds(b_date, granularity)
        bucket_orders[b_start] += int_cnt
        branch_order_counts[ord_branch_id] += int_cnt

    order_item_rows = session.execute(
        select(
            Order.branch_id,
            OrderItem.quantity,
            OrderItem.unit_price,
            OrderItem.discount_amount,
            OrderItem.tax_amount,
        )
        .join(
            OrderItem,
            (OrderItem.order_id == Order.id)
            & (OrderItem.restaurant_id == Order.restaurant_id),
        )
        .where(*order_conditions)
    ).all()

    completed_revenue = Decimal("0")
    branch_order_financials: dict[UUID, tuple[Decimal, Decimal]] = {}
    for ord_branch_id, qty, unit_price, discount_amount, tax_amount in order_item_rows:
        line_subtotal = _quantize_money(qty * unit_price)
        line_net = max(_quantize_money(line_subtotal - discount_amount), Decimal("0"))
        line_total = _quantize_money(line_net + tax_amount)
        completed_revenue += line_total
        prev_gross, prev_net = branch_order_financials.get(
            ord_branch_id, (Decimal("0"), Decimal("0"))
        )
        branch_order_financials[ord_branch_id] = (prev_gross + line_total, prev_net + line_net)

    completed_revenue = _quantize_money(completed_revenue)
    average_order_value = (
        _quantize_money(completed_revenue / Decimal(completed_orders))
        if completed_orders > 0
        else None
    )

    # Previous-period comparison
    prev_summary = calculate_sales_summary(
        session, restaurant_id, prev_start, prev_end, branch_id=branch_id
    )
    assert prev_summary is not None
    prev_orders_conditions = [
        Order.restaurant_id == restaurant_id,
        Order.status == "completed",
        Order.business_date >= prev_start,
        Order.business_date <= prev_end,
    ]
    if branch_id is not None:
        prev_orders_conditions.append(Order.branch_id == branch_id)
    prev_completed_orders = int(
        session.scalar(select(func.count(Order.id)).where(*prev_orders_conditions)) or 0
    )

    comparison = PeriodComparisonSummary(
        previous_start_date=prev_start,
        previous_end_date=prev_end,
        previous_revenue=_quantize_money(prev_summary.revenue),
        previous_units_sold=_quantize_money(prev_summary.units_sold),
        previous_sales_line_count=prev_summary.sales_line_count,
        previous_completed_orders=prev_completed_orders,
        revenue_change_pct=_compute_change_pct(total_revenue, prev_summary.revenue),
        units_change_pct=_compute_change_pct(total_units_sold, prev_summary.units_sold),
        orders_change_pct=_compute_change_pct(
            Decimal(completed_orders), Decimal(prev_completed_orders)
        ),
    )

    # Time series across continuous buckets
    time_series: list[SalesTimeSeriesPoint] = []
    for clamped_start, clamped_end, label in _iter_period_buckets(
        start_date, end_date, granularity
    ):
        bucket_key, _, _ = _bucket_bounds(clamped_start, granularity)
        b_rev, b_qty, b_cnt = bucket_sales.get(bucket_key, (Decimal("0"), Decimal("0"), 0))
        time_series.append(
            SalesTimeSeriesPoint(
                period_start=clamped_start,
                period_end=clamped_end,
                label=label,
                revenue=_quantize_money(b_rev),
                units_sold=_quantize_money(b_qty),
                sales_line_count=b_cnt,
                completed_orders=bucket_orders.get(bucket_key, 0),
            )
        )

    # Source mix
    source_breakdown: list[SalesSourceMetric] = []
    for source_name in ("order", "import", "manual"):
        s_rev, s_qty, s_cnt = source_totals.get(source_name, (Decimal("0"), Decimal("0"), 0))
        source_breakdown.append(
            SalesSourceMetric(
                source=source_name,  # type: ignore[arg-type]
                revenue=_quantize_money(s_rev),
                units_sold=_quantize_money(s_qty),
                sales_line_count=s_cnt,
                revenue_share_pct=_compute_share_pct(s_rev, total_revenue),
            )
        )

    # Branch comparison
    branch_query = select(Branch).where(Branch.restaurant_id == restaurant_id)
    if branch_id is not None:
        branch_query = branch_query.where(Branch.id == branch_id)
    branches = list(session.scalars(branch_query.order_by(func.lower(Branch.name).asc())).all())

    branch_comparison: list[BranchPerformanceMetric] = []
    for branch in branches:
        br_rev, br_qty, br_cnt = branch_sale_totals.get(branch.id, (Decimal("0"), Decimal("0"), 0))
        ord_count = branch_order_counts.get(branch.id, 0)
        ord_gross, ord_net = branch_order_financials.get(branch.id, (Decimal("0"), Decimal("0")))
        ord_gross = _quantize_money(ord_gross)
        ord_net = _quantize_money(ord_net)
        branch_comparison.append(
            BranchPerformanceMetric(
                branch_id=branch.id,
                branch_name=branch.name,
                is_active=branch.is_active,
                revenue=_quantize_money(br_rev),
                units_sold=_quantize_money(br_qty),
                sales_line_count=br_cnt,
                completed_orders=ord_count,
                completed_revenue=ord_gross,
                net_revenue=ord_net,
                average_order_value=(
                    _quantize_money(ord_gross / Decimal(ord_count)) if ord_count > 0 else None
                ),
                revenue_share_pct=_compute_share_pct(br_rev, total_revenue),
            )
        )

    branch_comparison.sort(
        key=lambda row: (-row.revenue, -row.completed_orders, row.branch_name.casefold())
    )
    if branch_id is None and None in branch_sale_totals:
        un_rev, un_qty, un_cnt = branch_sale_totals[None]
        branch_comparison.append(
            BranchPerformanceMetric(
                branch_id=None,
                branch_name="Unassigned / Historical",
                is_active=None,
                revenue=_quantize_money(un_rev),
                units_sold=_quantize_money(un_qty),
                sales_line_count=un_cnt,
                completed_orders=0,
                completed_revenue=Decimal("0.0000"),
                net_revenue=Decimal("0.0000"),
                average_order_value=None,
                revenue_share_pct=_compute_share_pct(un_rev, total_revenue),
            )
        )

    # Item & Category performance across all SaleLine records matched case-insensitively to MenuItem
    menu_rows = session.execute(
        select(MenuItem, MenuCategory.id, MenuCategory.name)
        .outerjoin(
            MenuCategory,
            (MenuCategory.id == MenuItem.category_id)
            & (MenuCategory.restaurant_id == MenuItem.restaurant_id),
        )
        .where(MenuItem.restaurant_id == restaurant_id)
    ).all()
    menu_by_name: dict[str, tuple[MenuItem, UUID | None, str]] = {}
    for menu_item, cat_id, cat_name in menu_rows:
        menu_by_name[menu_item.name.casefold()] = (
            menu_item,
            cat_id,
            cat_name if cat_name is not None else "Uncategorized",
        )

    item_rows = session.execute(
        select(
            func.lower(SaleLine.item_name),
            func.min(SaleLine.item_name),
            func.coalesce(func.sum(SaleLine.quantity), Decimal("0")),
            func.coalesce(func.sum(SaleLine.total_amount), Decimal("0")),
            func.count(SaleLine.id),
        )
        .where(*sale_conditions)
        .group_by(func.lower(SaleLine.item_name))
    ).all()

    sold_items: list[ItemSalesPerformanceMetric] = []
    sold_names_seen: set[str] = set()
    category_totals: dict[tuple[UUID | None, str], tuple[Decimal, Decimal, int]] = {}

    for lower_name, display_name, qty, rev, cnt in item_rows:
        norm_name = str(lower_name)
        sold_names_seen.add(norm_name)
        matched = menu_by_name.get(norm_name)
        menu_item_id = matched[0].id if matched is not None else None
        cat_id = matched[1] if matched is not None else None
        cat_label = matched[2] if matched is not None else "Unlinked / Other"
        canonical_name = matched[0].name if matched is not None else str(display_name)
        q_rev = _quantize_money(rev)
        q_qty = _quantize_money(qty)

        sold_items.append(
            ItemSalesPerformanceMetric(
                item_name=canonical_name,
                menu_item_id=menu_item_id,
                category_name=cat_label,
                units_sold=q_qty,
                revenue=q_rev,
                sales_line_count=int(cnt),
                revenue_share_pct=_compute_share_pct(q_rev, total_revenue),
            )
        )

        cat_key = (cat_id, cat_label)
        c_qty, c_rev, c_cnt = category_totals.get(cat_key, (Decimal("0"), Decimal("0"), 0))
        category_totals[cat_key] = (c_qty + q_qty, c_rev + q_rev, c_cnt + int(cnt))

    top_items = sorted(
        sold_items,
        key=lambda item: (-item.units_sold, -item.revenue, item.item_name.casefold()),
    )[:item_limit]

    # Include zero-sale configured menu items in low_items so underperforming menu entries surface.
    low_pool = list(sold_items)
    for norm_name, (menu_item, _, cat_label) in menu_by_name.items():
        if norm_name not in sold_names_seen:
            low_pool.append(
                ItemSalesPerformanceMetric(
                    item_name=menu_item.name,
                    menu_item_id=menu_item.id,
                    category_name=cat_label,
                    units_sold=Decimal("0.0000"),
                    revenue=Decimal("0.0000"),
                    sales_line_count=0,
                    revenue_share_pct=Decimal("0.00"),
                )
            )
    low_items = sorted(
        low_pool,
        key=lambda item: (item.units_sold, item.revenue, item.item_name.casefold()),
    )[:item_limit]

    category_breakdown = [
        CategoryPerformanceMetric(
            category_id=cat_id,
            category_name=cat_label,
            units_sold=_quantize_money(c_qty),
            revenue=_quantize_money(c_rev),
            sales_line_count=c_cnt,
            revenue_share_pct=_compute_share_pct(c_rev, total_revenue),
        )
        for (cat_id, cat_label), (c_qty, c_rev, c_cnt) in sorted(
            category_totals.items(),
            key=lambda pair: (-pair[1][1], -pair[1][0], pair[0][1].casefold()),
        )
    ]

    return SalesAnalyticsResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        currency=currency,
        total_revenue=total_revenue,
        total_units_sold=total_units_sold,
        total_sales_line_count=total_sales_line_count,
        completed_orders=completed_orders,
        completed_revenue=completed_revenue,
        average_order_value=average_order_value,
        comparison=comparison,
        time_series=time_series,
        source_breakdown=source_breakdown,
        branch_comparison=branch_comparison,
        top_items=top_items,
        low_items=low_items,
        category_breakdown=category_breakdown,
    )


def generate_sales_report_csv(
    session: Session,
    restaurant_id: UUID,
    report_type: SalesReportType,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    granularity: AnalyticsGranularity = "daily",
) -> tuple[str, str]:
    """Generate a formula-safe UTF-8 CSV report and download filename."""
    if report_type not in VALID_REPORT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid sales report type.",
        )

    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    filename = f"bizmind-{report_type}-{start_date.isoformat()}-to-{end_date.isoformat()}.csv"

    if report_type == "sales_lines":
        _validate_date_range(start_date, end_date)
        restaurant_exists = session.scalar(
            select(Restaurant.id).where(Restaurant.id == restaurant_id)
        )
        if restaurant_exists is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Restaurant was not found.",
            )
        if branch_id is not None:
            get_restaurant_branch_or_404(session, restaurant_id, branch_id)

        conditions = [
            SaleLine.restaurant_id == restaurant_id,
            SaleLine.business_date >= start_date,
            SaleLine.business_date <= end_date,
        ]
        if branch_id is not None:
            conditions.append(SaleLine.branch_id == branch_id)

        rows = session.execute(
            select(SaleLine, Branch.name)
            .outerjoin(
                Branch,
                (Branch.id == SaleLine.branch_id)
                & (Branch.restaurant_id == SaleLine.restaurant_id),
            )
            .where(*conditions)
            .order_by(SaleLine.business_date.desc(), func.lower(SaleLine.item_name).asc())
            .limit(MAX_EXPORT_LINES)
        ).all()

        writer.writerow(
            [
                "business_date",
                "branch_name",
                "source",
                "item_name",
                "quantity",
                "unit_price",
                "total_amount",
            ]
        )
        for sale, branch_name in rows:
            writer.writerow(
                [
                    sale.business_date.isoformat(),
                    _sanitize_csv_text(branch_name or "Unassigned"),
                    _sanitize_csv_text(sale.source),
                    _sanitize_csv_text(sale.item_name),
                    str(sale.quantity),
                    str(sale.unit_price),
                    str(sale.total_amount),
                ]
            )
        return buffer.getvalue(), filename

    analytics = calculate_sales_analytics(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity=granularity,
        item_limit=500,
    )

    if report_type == "daily_summary":
        writer.writerow(
            [
                "period_start",
                "period_end",
                "label",
                "currency",
                "revenue",
                "units_sold",
                "sales_line_count",
                "completed_orders",
            ]
        )
        for point in analytics.time_series:
            writer.writerow(
                [
                    point.period_start.isoformat(),
                    point.period_end.isoformat(),
                    _sanitize_csv_text(point.label),
                    analytics.currency,
                    str(point.revenue),
                    str(point.units_sold),
                    str(point.sales_line_count),
                    str(point.completed_orders),
                ]
            )
    elif report_type == "branch_comparison":
        writer.writerow(
            [
                "branch_name",
                "is_active",
                "currency",
                "revenue",
                "revenue_share_pct",
                "units_sold",
                "sales_line_count",
                "completed_orders",
                "completed_revenue",
                "net_revenue",
                "average_order_value",
            ]
        )
        for entry in analytics.branch_comparison:
            writer.writerow(
                [
                    _sanitize_csv_text(entry.branch_name),
                    "Historical" if entry.is_active is None else str(entry.is_active),
                    analytics.currency,
                    str(entry.revenue),
                    str(entry.revenue_share_pct),
                    str(entry.units_sold),
                    str(entry.sales_line_count),
                    str(entry.completed_orders),
                    str(entry.completed_revenue),
                    str(entry.net_revenue),
                    "" if entry.average_order_value is None else str(entry.average_order_value),
                ]
            )
    elif report_type == "item_performance":
        writer.writerow(
            [
                "item_name",
                "category_name",
                "currency",
                "units_sold",
                "revenue",
                "revenue_share_pct",
                "sales_line_count",
            ]
        )
        for entry in analytics.top_items:
            writer.writerow(
                [
                    _sanitize_csv_text(entry.item_name),
                    _sanitize_csv_text(entry.category_name or "Unlinked / Other"),
                    analytics.currency,
                    str(entry.units_sold),
                    str(entry.revenue),
                    str(entry.revenue_share_pct),
                    str(entry.sales_line_count),
                ]
            )
    else:
        writer.writerow(
            [
                "category_name",
                "currency",
                "units_sold",
                "revenue",
                "revenue_share_pct",
                "sales_line_count",
            ]
        )
        for entry in analytics.category_breakdown:
            writer.writerow(
                [
                    _sanitize_csv_text(entry.category_name),
                    analytics.currency,
                    str(entry.units_sold),
                    str(entry.revenue),
                    str(entry.revenue_share_pct),
                    str(entry.sales_line_count),
                ]
            )

    return buffer.getvalue(), filename
