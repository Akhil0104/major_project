from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import ForecastPoint, ForecastRun
from app.schemas.forecast import (
    ForecastPointResponse,
    ForecastRequest,
    ForecastResponse,
)
from app.services.forecast import (
    DOW_MODEL_VERSION,
    MINIMUM_COVERAGE_DAYS,
    build_demand_forecast,
    get_latest_forecast,
)
from app.services.restaurants import require_restaurant_membership

router = APIRouter(prefix="/restaurants/{restaurant_id}/forecast", tags=["forecast"])


def serialize_run(
    run: ForecastRun,
    points: list[ForecastPoint],
    mae: Decimal | None = None,
    rmse: Decimal | None = None,
) -> ForecastResponse:
    status_text = "ready" if run.status == "ready" else "insufficient_data"
    if status_text == "ready":
        if run.model_version == DOW_MODEL_VERSION:
            explanation = (
                "Day-of-week baseline from the previous 28 calendar days. Observed min and max "
                "are historical ranges, not confidence intervals."
            )
        else:
            explanation = (
                "Daily-average baseline from the previous 28 calendar days. Observed min and max "
                "are historical ranges, not confidence intervals."
            )
    else:
        explanation = (
            f"Forecast withheld: at least {MINIMUM_COVERAGE_DAYS} distinct sales dates in the "
            "28-day history window are required."
        )
    return ForecastResponse(
        run_id=run.id,
        branch_id=run.branch_id,
        status=status_text,
        model_version=run.model_version,
        history_start=run.history_start,
        history_end=run.history_end,
        coverage_days=run.coverage_days,
        minimum_coverage_days=MINIMUM_COVERAGE_DAYS,
        horizon_days=run.horizon_days,
        explanation=explanation,
        mae=mae,
        rmse=rmse,
        points=[
            ForecastPointResponse(
                item_name=point.item_name,
                forecast_date=point.forecast_date,
                expected_quantity=point.expected_quantity,
                observed_minimum=point.observed_minimum,
                observed_maximum=point.observed_maximum,
            )
            for point in points
        ],
        created_at=run.created_at,
    )


@router.post("/demand", response_model=ForecastResponse)
def forecast_demand(
    restaurant_id: UUID,
    payload: ForecastRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ForecastResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    run, points, mae, rmse = build_demand_forecast(
        session,
        restaurant_id,
        current_user.id,
        payload.horizon_days,
        branch_id=payload.branch_id,
        method=payload.method,
    )
    return serialize_run(run, points, mae=mae, rmse=rmse)


@router.get("/latest", response_model=ForecastResponse)
def latest_forecast(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
) -> ForecastResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    found = get_latest_forecast(session, restaurant_id, branch_id=branch_id)
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No forecast run has been recorded for this scope yet.",
        )
    run, points, mae, rmse = found
    return serialize_run(run, points, mae=mae, rmse=rmse)
