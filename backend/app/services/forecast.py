from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import sqrt
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ForecastPoint, ForecastRun, Restaurant, SaleLine
from app.db.session import commit_session
from app.schemas.forecast import ForecastMethod
from app.services.branches import get_restaurant_branch_or_404

HISTORY_DAYS = 28
MINIMUM_COVERAGE_DAYS = 24
MODEL_VERSION = "daily-average-baseline-v1"
DOW_MODEL_VERSION = "day-of-week-baseline-v1"
QTY_QUANT = Decimal("0.0001")


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def compute_backtest_accuracy(
    sales: list[SaleLine],
    history_start: date,
    history_end: date,
    model_version: str,
) -> tuple[Decimal | None, Decimal | None]:
    """Compute deterministic 7-day holdout MAE and RMSE over the 28-day history window."""
    if not sales:
        return None, None

    split_date = history_end - timedelta(days=6)
    train_days = (split_date - history_start).days
    if train_days <= 0:
        return None, None

    train_daily: dict[str, dict[date, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    holdout_daily: dict[str, dict[date, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    all_items: set[str] = set()

    for sale in sales:
        all_items.add(sale.item_name)
        if sale.business_date < split_date:
            train_daily[sale.item_name][sale.business_date] += sale.quantity
        else:
            holdout_daily[sale.item_name][sale.business_date] += sale.quantity

    abs_errors: list[Decimal] = []
    sq_errors: list[Decimal] = []

    for item_name in all_items:
        item_train = train_daily[item_name]
        item_holdout = holdout_daily[item_name]

        for offset in range(7):
            eval_day = split_date + timedelta(days=offset)
            actual = item_holdout.get(eval_day, Decimal("0"))
            if model_version == DOW_MODEL_VERSION:
                weekday = eval_day.weekday()
                matching_days = [
                    history_start + timedelta(days=i)
                    for i in range(train_days)
                    if (history_start + timedelta(days=i)).weekday() == weekday
                ]
                if matching_days:
                    pred = sum(
                        (item_train.get(d, Decimal("0")) for d in matching_days),
                        Decimal("0"),
                    ) / Decimal(len(matching_days))
                else:
                    pred = Decimal("0")
            else:
                pred = sum(item_train.values(), Decimal("0")) / Decimal(train_days)

            err = abs(actual - pred)
            abs_errors.append(err)
            sq_errors.append(err * err)

    if not abs_errors:
        return None, None
    n = Decimal(len(abs_errors))
    mae = _quantize(sum(abs_errors, Decimal("0")) / n)
    mse = sum(sq_errors, Decimal("0")) / n
    rmse = _quantize(Decimal(str(sqrt(float(mse)))))
    return mae, rmse


def build_demand_forecast(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    horizon_days: int,
    *,
    branch_id: UUID | None = None,
    method: ForecastMethod = "daily_average",
) -> tuple[ForecastRun, list[ForecastPoint], Decimal | None, Decimal | None]:
    timezone_name = session.scalar(
        select(Restaurant.timezone).where(Restaurant.id == restaurant_id)
    )
    if timezone_name is None:
        raise ValueError("Restaurant was not found.")
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    today = datetime.now(ZoneInfo(timezone_name)).date()
    history_start = today - timedelta(days=HISTORY_DAYS - 1)

    conditions = [
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.voided_at.is_(None),
        SaleLine.business_date >= history_start,
        SaleLine.business_date <= today,
    ]
    if branch_id is not None:
        conditions.append(SaleLine.branch_id == branch_id)

    sales = list(session.scalars(select(SaleLine).where(*conditions)).all())
    coverage_days = len({sale.business_date for sale in sales})
    model_version = DOW_MODEL_VERSION if method == "day_of_week" else MODEL_VERSION

    run = ForecastRun(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        created_by=user_id,
        history_start=history_start,
        history_end=today,
        horizon_days=horizon_days,
        coverage_days=coverage_days,
        model_version=model_version,
        status="ready" if coverage_days >= MINIMUM_COVERAGE_DAYS else "insufficient_data",
    )
    session.add(run)
    session.flush()

    points: list[ForecastPoint] = []
    mae: Decimal | None = None
    rmse: Decimal | None = None

    if run.status == "ready":
        daily_quantities: dict[str, dict[date, Decimal]] = defaultdict(
            lambda: defaultdict(Decimal)
        )
        for sale in sales:
            daily_quantities[sale.item_name][sale.business_date] += sale.quantity

        mae, rmse = compute_backtest_accuracy(sales, history_start, today, model_version)

        for item_name, quantities in daily_quantities.items():
            total = sum(quantities.values(), Decimal("0"))
            observed_minimum = min(
                quantities.get(history_start + timedelta(days=offset), Decimal("0"))
                for offset in range(HISTORY_DAYS)
            )
            observed_maximum = max(quantities.values())

            for offset in range(1, horizon_days + 1):
                target_date = today + timedelta(days=offset)
                if method == "day_of_week":
                    weekday = target_date.weekday()
                    matching_days = [
                        history_start + timedelta(days=i)
                        for i in range(HISTORY_DAYS)
                        if (history_start + timedelta(days=i)).weekday() == weekday
                    ]
                    expected = _quantize(
                        sum((quantities.get(d, Decimal("0")) for d in matching_days), Decimal("0"))
                        / Decimal(len(matching_days))
                    )
                else:
                    expected = _quantize(total / Decimal(HISTORY_DAYS))

                points.append(
                    ForecastPoint(
                        forecast_run_id=run.id,
                        item_name=item_name,
                        forecast_date=target_date,
                        expected_quantity=expected,
                        observed_minimum=observed_minimum,
                        observed_maximum=observed_maximum,
                    )
                )
        session.add_all(points)
    commit_session(session)
    session.refresh(run)
    return run, points, mae, rmse


def get_latest_forecast(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
) -> tuple[ForecastRun, list[ForecastPoint], Decimal | None, Decimal | None] | None:
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    statement = select(ForecastRun).where(ForecastRun.restaurant_id == restaurant_id)
    if branch_id is not None:
        statement = statement.where(ForecastRun.branch_id == branch_id)
    else:
        statement = statement.where(ForecastRun.branch_id.is_(None))

    run = session.scalar(statement.order_by(ForecastRun.created_at.desc()).limit(1))
    if run is None:
        return None

    points = list(
        session.scalars(
            select(ForecastPoint)
            .where(ForecastPoint.forecast_run_id == run.id)
            .order_by(ForecastPoint.forecast_date.asc(), ForecastPoint.item_name.asc())
        ).all()
    )
    mae: Decimal | None = None
    rmse: Decimal | None = None
    if run.status == "ready":
        conditions = [
            SaleLine.restaurant_id == restaurant_id,
            SaleLine.voided_at.is_(None),
            SaleLine.business_date >= run.history_start,
            SaleLine.business_date <= run.history_end,
        ]
        if run.branch_id is not None:
            conditions.append(SaleLine.branch_id == run.branch_id)
        sales = list(session.scalars(select(SaleLine).where(*conditions)).all())
        mae, rmse = compute_backtest_accuracy(
            sales, run.history_start, run.history_end, run.model_version
        )
    return run, points, mae, rmse
