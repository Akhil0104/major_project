import json
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.ingestion import (
    DatasetConfirmRequest,
    DatasetConfirmResponse,
    DatasetImportResponse,
    DatasetPreviewRequest,
    DatasetPreviewResponse,
    DatasetValidateRequest,
    DatasetValidateResponse,
    DataSourceCreate,
    DataSourceResponse,
    ImportErrorResponse,
    IngestionDatasetType,
    TrainingDatasetSummaryResponse,
)
from app.services.data_ingestion import (
    confirm_dataset_import,
    create_data_source,
    delete_uncommitted_import,
    get_import_status,
    list_data_sources,
    list_import_errors,
    list_import_history,
    list_training_datasets,
    preview_dataset,
    upload_dataset,
    validate_dataset_import,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/ingestion", tags=["data-ingestion"])
WRITE_ROLES = ("owner", "manager")


def _parse_mapping_json(raw: str | None) -> dict[str, str] | None:
    if not raw or not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="column_mapping must be valid JSON.",
        ) from None
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="column_mapping must map target fields to column names.",
        )
    return parsed


@router.get("/sources", response_model=list[DataSourceResponse])
def get_sources(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[DataSourceResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_data_sources(session, restaurant_id)


@router.post("/sources", response_model=DataSourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(
    restaurant_id: UUID,
    payload: DataSourceCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> DataSourceResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot configure data sources.",
    )
    return create_data_source(session, restaurant_id, current_user.id, payload)


@router.post(
    "/imports/upload",
    response_model=DatasetImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    file: UploadFile = File(...),
    data_source_id: UUID = Form(...),
    dataset_type: IngestionDatasetType = Form("sales"),
    branch_id: UUID | None = Form(None),
    selected_sheet: str | None = Form(None),
    column_mapping: str | None = Form(None),
) -> DatasetImportResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot upload datasets.",
    )
    content = await file.read()
    return upload_dataset(
        session,
        restaurant_id,
        current_user.id,
        data_source_id=data_source_id,
        dataset_type=dataset_type,
        filename=file.filename or "dataset.csv",
        content=content,
        branch_id=branch_id,
        selected_sheet=selected_sheet,
        column_mapping=_parse_mapping_json(column_mapping),
    )


@router.post("/imports/{import_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    payload: DatasetPreviewRequest | None = None,
) -> DatasetPreviewResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return preview_dataset(
        session,
        restaurant_id,
        import_id,
        column_mapping=payload.column_mapping if payload else None,
    )


@router.post("/imports/{import_id}/validate", response_model=DatasetValidateResponse)
def validate_import_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    payload: DatasetValidateRequest | None = None,
) -> DatasetValidateResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return validate_dataset_import(
        session,
        restaurant_id,
        import_id,
        column_mapping=payload.column_mapping if payload else None,
    )


@router.post("/imports/{import_id}/confirm", response_model=DatasetConfirmResponse)
def confirm_import_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    payload: DatasetConfirmRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> DatasetConfirmResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot confirm dataset imports.",
    )
    return confirm_dataset_import(
        session,
        restaurant_id,
        import_id,
        confirm=payload.confirm,
    )


@router.get("/imports", response_model=list[DatasetImportResponse])
def list_imports_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[DatasetImportResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_import_history(session, restaurant_id, limit=limit)


@router.get("/imports/{import_id}", response_model=DatasetImportResponse)
def get_import_status_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> DatasetImportResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_import_status(session, restaurant_id, import_id)


@router.get("/imports/{import_id}/errors", response_model=list[ImportErrorResponse])
def list_import_errors_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[ImportErrorResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_import_errors(session, restaurant_id, import_id)


@router.delete(
    "/imports/{import_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_uncommitted_import_endpoint(
    restaurant_id: UUID,
    import_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot delete dataset imports.",
    )
    delete_uncommitted_import(session, restaurant_id, import_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/training-datasets", response_model=TrainingDatasetSummaryResponse)
def list_training_datasets_endpoint(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> TrainingDatasetSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return list_training_datasets(session, restaurant_id)
