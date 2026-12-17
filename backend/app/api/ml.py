from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.session import get_session_factory
from app.schemas.ml import (
    BusinessAnomalyResponse,
    BusinessAnomalyStatusUpdate,
    MenuPerformanceAnalysisResponse,
    MlForecastGenerateRequest,
    MlModelVersionResponse,
    MlPredictionComparisonResponse,
    MlPredictionResponse,
    MlTrainingRunCreate,
    MlTrainingRunResponse,
)
from app.services.ml_pipeline import (
    activate_model_version,
    analyze_menu_performance,
    compare_predictions_with_actuals,
    execute_training_run,
    generate_ml_forecasts,
    get_training_run,
    list_anomalies,
    list_model_versions,
    list_predictions,
    list_training_runs,
    queue_training_run,
    update_anomaly_status,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/ml", tags=["ml"])
WRITE_ROLES = ("owner", "manager")


def _run_training_job(run_id: UUID, include_synthetic: bool, auto_activate: bool) -> None:
    factory = get_session_factory()
    with factory() as session:
        execute_training_run(
            session,
            run_id,
            include_synthetic=include_synthetic,
            auto_activate=auto_activate,
        )


@router.post(
    "/training-runs",
    response_model=MlTrainingRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_training_run(
    restaurant_id: UUID,
    payload: MlTrainingRunCreate,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MlTrainingRunResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot start ML training runs.",
    )
    run = queue_training_run(session, restaurant_id, payload)
    background_tasks.add_task(
        _run_training_job,
        run.id,
        payload.include_synthetic,
        payload.auto_activate,
    )
    return run


@router.get("/training-runs", response_model=list[MlTrainingRunResponse])
def get_training_runs(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MlTrainingRunResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_training_runs(session, restaurant_id)


@router.get("/training-runs/{run_id}", response_model=MlTrainingRunResponse)
def get_training_run_status(
    restaurant_id: UUID,
    run_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MlTrainingRunResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_training_run(session, restaurant_id, run_id)


@router.get("/models", response_model=list[MlModelVersionResponse])
def get_model_versions(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MlModelVersionResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_model_versions(session, restaurant_id)


@router.post("/models/{model_id}/activate", response_model=MlModelVersionResponse)
def activate_model(
    restaurant_id: UUID,
    model_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MlModelVersionResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot activate ML models.",
    )
    return activate_model_version(session, restaurant_id, model_id)


@router.post("/forecasts", response_model=list[MlPredictionResponse])
def generate_forecasts_endpoint(
    restaurant_id: UUID,
    payload: MlForecastGenerateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MlPredictionResponse]:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot generate ML forecasts.",
    )
    return generate_ml_forecasts(
        session,
        restaurant_id,
        model_type=payload.model_type,
        horizon_days=payload.horizon_days,
        branch_id=payload.branch_id,
    )


@router.get("/predictions", response_model=list[MlPredictionResponse])
def get_predictions_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[MlPredictionResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_predictions(session, restaurant_id, limit=limit)


@router.get("/predictions/compare", response_model=list[MlPredictionComparisonResponse])
def compare_predictions_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MlPredictionComparisonResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return compare_predictions_with_actuals(session, restaurant_id)


@router.get("/anomalies", response_model=list[BusinessAnomalyResponse])
def get_anomalies_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[BusinessAnomalyResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_anomalies(session, restaurant_id)


@router.patch("/anomalies/{anomaly_id}", response_model=BusinessAnomalyResponse)
def update_anomaly_status_endpoint(
    restaurant_id: UUID,
    anomaly_id: UUID,
    payload: BusinessAnomalyStatusUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> BusinessAnomalyResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot update anomaly status.",
    )
    return update_anomaly_status(session, restaurant_id, anomaly_id, payload.status)


@router.get("/menu-performance", response_model=MenuPerformanceAnalysisResponse)
def get_menu_performance_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = Query(default=None),
) -> MenuPerformanceAnalysisResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return analyze_menu_performance(session, restaurant_id, branch_id=branch_id)
