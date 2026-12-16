from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import ForecastRun, WasteDailyObservation
from app.db.session import commit_session
from app.schemas.waste import (
    WasteRecordCreate,
    WasteRecordListResponse,
    WasteResponse,
    WasteSummaryResponse,
)
from app.schemas.waste_prediction import (
    PreparationSuggestion,
    WasteDailyObservationInput,
    WasteDailyObservationResponse,
    WastePredictionResponse,
)
from app.services.restaurants import require_restaurant_membership
from app.services.waste import calculate_waste_summary, create_waste_entry, list_waste_records
from app.services.waste_prediction import (
    MINIMUM_OBSERVATION_DAYS,
    build_preparation_suggestions,
)

router = APIRouter(prefix="/restaurants/{restaurant_id}/waste", tags=["waste"])


@router.get("", response_model=WasteRecordListResponse)
def get_waste_records(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    reason: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> WasteRecordListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return WasteRecordListResponse(
        items=list_waste_records(
            session,
            restaurant_id,
            branch_id=branch_id,
            start_date=start_date,
            end_date=end_date,
            reason=reason,
            limit=limit,
        )
    )


@router.post("", response_model=WasteResponse, status_code=status.HTTP_201_CREATED)
def create_waste_record(
    restaurant_id: UUID,
    payload: WasteRecordCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> WasteResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    if role not in {"owner", "manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This restaurant role cannot modify waste records.",
        )
    return create_waste_entry(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.get("/summary", response_model=WasteSummaryResponse)
def get_waste_summary(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> WasteSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return calculate_waste_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )


@router.post(
    "/observations",
    response_model=WasteDailyObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_waste_observation(
    restaurant_id: UUID,
    payload: WasteDailyObservationInput,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> WasteDailyObservationResponse:
    role = require_restaurant_membership(session, current_user.id, restaurant_id)
    if role not in {"owner", "manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This restaurant role cannot modify waste observations.",
        )
    existing = session.scalar(
        select(WasteDailyObservation.id).where(
            WasteDailyObservation.restaurant_id == restaurant_id,
            WasteDailyObservation.business_date == payload.business_date,
            func.lower(WasteDailyObservation.item_name) == payload.item_name.lower(),
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An observation for this item and date already exists.",
        )
    observation = WasteDailyObservation(
        restaurant_id=restaurant_id,
        created_by=current_user.id,
        business_date=payload.business_date,
        item_name=payload.item_name.strip(),
        prepared_quantity=payload.prepared_quantity,
        discarded_quantity=payload.discarded_quantity,
    )
    session.add(observation)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An observation for this item and date already exists.",
        ) from None
    session.refresh(observation)
    return WasteDailyObservationResponse(status="recorded", observation_id=observation.id)


@router.post("/predictions", response_model=WastePredictionResponse)
def get_preparation_suggestions(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> WastePredictionResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    forecast_run = session.scalar(
        select(ForecastRun)
        .where(
            ForecastRun.restaurant_id == restaurant_id,
            ForecastRun.status == "ready",
        )
        .order_by(ForecastRun.created_at.desc())
        .limit(1)
    )
    if forecast_run is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A data-sufficient demand forecast is required before preparation planning.",
        )
    suggestions = build_preparation_suggestions(session, restaurant_id, forecast_run)
    return WastePredictionResponse(
        forecast_run_id=forecast_run.id,
        minimum_observation_days=MINIMUM_OBSERVATION_DAYS,
        suggestions=[PreparationSuggestion(**item) for item in suggestions],
    )
