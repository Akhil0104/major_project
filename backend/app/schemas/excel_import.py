from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

DatasetType = Literal["sales", "inventory", "expenses", "purchases", "customers"]


class ExcelRowError(BaseModel):
    row: int
    field: str | None = None
    message: str


class ExcelPreviewResponse(BaseModel):
    dataset_type: DatasetType
    filename: str
    file_type: Literal["xlsx", "csv"]
    sheets: list[str]
    selected_sheet: str
    columns: list[str]
    inferred_types: dict[str, str]
    suggested_mapping: dict[str, str]
    required_fields: list[str]
    optional_fields: list[str]
    sample_rows: list[dict[str, Any]]
    total_rows: int
    valid_rows: int
    rejected_rows: int
    duplicate_rows: int
    is_duplicate_batch: bool
    can_import: bool
    row_errors: list[ExcelRowError]


class ExcelCommitResponse(BaseModel):
    import_batch_id: UUID
    dataset_type: DatasetType
    filename: str
    selected_sheet: str
    branch_id: UUID | None
    imported_rows: int
    skipped_duplicates: int
    created_at: datetime
