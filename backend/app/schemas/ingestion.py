from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

DataSourceType = Literal[
    "excel_upload",
    "csv_upload",
    "postgres_existing",
    "manual_entry",
    "external_pos_api",
    "public_dataset",
    "synthetic_demo",
]

IngestionDatasetType = Literal[
    "sales",
    "orders",
    "menu_items",
    "inventory",
    "ingredients",
    "procurement",
    "expenses",
    "customer_activity",
]

ImportStatus = Literal[
    "uploaded",
    "previewed",
    "validated",
    "confirmed",
    "completed",
    "failed",
    "cancelled",
]

ImportFileType = Literal["csv", "xlsx", "postgres", "manual", "api", "synthetic"]


class DataSourceCreate(BaseModel):
    source_name: str = Field(..., min_length=1, max_length=160)
    source_type: DataSourceType
    branch_id: UUID | None = None
    description: str | None = Field(default=None, max_length=1000)
    configuration_metadata: dict[str, Any] = Field(default_factory=dict)
    is_synthetic: bool = False


class DataSourceResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    source_name: str
    source_type: DataSourceType
    description: str | None
    configuration_metadata: dict[str, Any]
    created_by: UUID
    is_active: bool
    is_synthetic: bool
    created_at: datetime


class ImportErrorResponse(BaseModel):
    id: UUID
    import_id: UUID
    row_number: int
    column_name: str | None
    error_code: str
    error_message: str
    created_at: datetime


class DatasetImportResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    branch_id: UUID | None
    data_source_id: UUID
    created_by: UUID
    dataset_type: IngestionDatasetType
    filename: str
    file_hash: str
    file_size: int
    file_type: ImportFileType
    selected_sheet: str | None
    column_mapping: dict[str, str]
    status: ImportStatus
    is_synthetic: bool
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    date_range_start: date | None
    date_range_end: date | None
    created_at: datetime
    completed_at: datetime | None


class DatasetPreviewRequest(BaseModel):
    selected_sheet: str | None = None
    column_mapping: dict[str, str] | None = None


class DatasetPreviewResponse(BaseModel):
    import_id: UUID
    dataset_type: IngestionDatasetType
    filename: str
    file_type: ImportFileType
    sheets: list[str]
    selected_sheet: str
    columns: list[str]
    inferred_types: dict[str, str]
    suggested_mapping: dict[str, str]
    required_fields: list[str]
    optional_fields: list[str]
    sample_rows: list[dict[str, Any]]
    total_rows: int
    status: ImportStatus


class DatasetValidateRequest(BaseModel):
    selected_sheet: str | None = None
    column_mapping: dict[str, str] | None = None


class DatasetValidateResponse(BaseModel):
    import_id: UUID
    status: ImportStatus
    dataset_type: IngestionDatasetType
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    duplicate_rows: int
    is_duplicate_file: bool
    can_confirm: bool
    date_range_start: date | None
    date_range_end: date | None
    errors: list[ImportErrorResponse]


class DatasetConfirmRequest(BaseModel):
    confirm: bool = True


class DatasetConfirmResponse(BaseModel):
    import_id: UUID
    status: ImportStatus
    dataset_type: IngestionDatasetType
    accepted_rows: int
    rejected_rows: int
    training_records_created: int
    operational_records_created: int
    skipped_duplicates: int
    completed_at: datetime


class TrainingDatasetSummaryResponse(BaseModel):
    restaurant_id: UUID
    sales_daily_count: int
    inventory_daily_count: int
    synthetic_sales_count: int
    synthetic_inventory_count: int
    sales_date_range_start: date | None
    sales_date_range_end: date | None
    inventory_date_range_start: date | None
    inventory_date_range_end: date | None
    completed_imports_count: int
    sources: list[DataSourceResponse]
