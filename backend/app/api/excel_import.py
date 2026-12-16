import json
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.excel_import import (
    DatasetType,
    ExcelCommitResponse,
    ExcelPreviewResponse,
)
from app.services.excel_import import (
    build_template_workbook,
    commit_excel_import,
    preview_excel_import,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/data-import", tags=["data-import"])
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


@router.get("/templates/{dataset_type}")
def download_import_template(
    restaurant_id: UUID,
    dataset_type: DatasetType,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    content = build_template_workbook(dataset_type)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="bizmind_{dataset_type}_template.xlsx"'
        },
    )


@router.post("/preview", response_model=ExcelPreviewResponse)
async def preview_data_import(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    file: UploadFile = File(...),
    dataset_type: DatasetType = Form("sales"),
    sheet_name: str | None = Form(None),
    branch_id: UUID | None = Form(None),
    column_mapping: str | None = Form(None),
) -> ExcelPreviewResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    content = await file.read()
    return preview_excel_import(
        session,
        restaurant_id,
        filename=file.filename or "upload.xlsx",
        content=content,
        dataset_type=dataset_type,
        sheet_name=sheet_name,
        branch_id=branch_id,
        column_mapping=_parse_mapping_json(column_mapping),
    )


@router.post("/commit", response_model=ExcelCommitResponse, status_code=status.HTTP_201_CREATED)
async def commit_data_import(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    file: UploadFile = File(...),
    dataset_type: DatasetType = Form("sales"),
    sheet_name: str | None = Form(None),
    branch_id: UUID | None = Form(None),
    column_mapping: str | None = Form(None),
) -> ExcelCommitResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot import business data.",
    )
    content = await file.read()
    return commit_excel_import(
        session,
        restaurant_id,
        current_user.id,
        filename=file.filename or "upload.xlsx",
        content=content,
        dataset_type=dataset_type,
        sheet_name=sheet_name,
        branch_id=branch_id,
        column_mapping=_parse_mapping_json(column_mapping),
    )
