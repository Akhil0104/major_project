from abc import ABC, abstractmethod
from typing import Any

from fastapi import HTTPException, status

from app.schemas.ingestion import DataSourceType

FORBIDDEN_METADATA_KEYS = {
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "refresh_token",
    "private_key",
    "connection_string",
    "database_url",
    "credential",
    "credentials",
}


def sanitize_source_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Reject credential-like keys so secrets are never stored in data_sources metadata."""
    if not metadata:
        return {}
    sanitized: dict[str, Any] = {}
    for key, value in metadata.items():
        normalized = key.strip().lower()
        if any(forbidden in normalized for forbidden in FORBIDDEN_METADATA_KEYS):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Source metadata cannot contain sensitive key '{key}'.",
            )
        if isinstance(value, dict):
            sanitized[key] = sanitize_source_metadata(value)
        else:
            sanitized[key] = value
    return sanitized


class BaseDataSourceAdapter(ABC):
    """Extensible connector interface for restaurant data ingestion sources."""

    source_type: DataSourceType
    is_synthetic: bool = False

    def validate_configuration(self, metadata: dict[str, Any] | None) -> dict[str, Any]:
        return sanitize_source_metadata(metadata)

    @abstractmethod
    def describe_capabilities(self) -> dict[str, Any]:
        """Return supported ingestion capabilities for this adapter."""


class CsvUploadAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "csv_upload"

    def describe_capabilities(self) -> dict[str, Any]:
        return {"file_types": ["csv"], "supports_sheets": False, "requires_upload": True}


class ExcelUploadAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "excel_upload"

    def describe_capabilities(self) -> dict[str, Any]:
        return {"file_types": ["xlsx"], "supports_sheets": True, "requires_upload": True}


class PostgresExistingAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "postgres_existing"

    def describe_capabilities(self) -> dict[str, Any]:
        return {"file_types": ["postgres"], "supports_sheets": False, "requires_upload": False}


class ManualEntryAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "manual_entry"

    def describe_capabilities(self) -> dict[str, Any]:
        return {"file_types": ["manual"], "supports_sheets": False, "requires_upload": False}


class ExternalPosApiAdapter(BaseDataSourceAdapter):
    """Connector interface for external POS APIs (requires provider credentials & docs)."""

    source_type: DataSourceType = "external_pos_api"

    def describe_capabilities(self) -> dict[str, Any]:
        return {
            "file_types": ["api"],
            "supports_sheets": False,
            "requires_upload": False,
            "status": "connector_interface_only",
        }

    def fetch_remote_records(self, provider: str) -> list[dict[str, Any]]:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                f"External POS provider '{provider}' is not configured. "
                "Register a concrete provider with documented API credentials."
            ),
        )


class PublicDatasetAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "public_dataset"

    def describe_capabilities(self) -> dict[str, Any]:
        return {"file_types": ["csv", "xlsx"], "supports_sheets": True, "requires_upload": True}


class SyntheticDemoAdapter(BaseDataSourceAdapter):
    source_type: DataSourceType = "synthetic_demo"
    is_synthetic: bool = True

    def describe_capabilities(self) -> dict[str, Any]:
        return {
            "file_types": ["synthetic", "csv", "xlsx"],
            "supports_sheets": True,
            "is_synthetic": True,
        }


ADAPTER_REGISTRY: dict[DataSourceType, BaseDataSourceAdapter] = {
    "csv_upload": CsvUploadAdapter(),
    "excel_upload": ExcelUploadAdapter(),
    "postgres_existing": PostgresExistingAdapter(),
    "manual_entry": ManualEntryAdapter(),
    "external_pos_api": ExternalPosApiAdapter(),
    "public_dataset": PublicDatasetAdapter(),
    "synthetic_demo": SyntheticDemoAdapter(),
}


def get_data_source_adapter(source_type: DataSourceType) -> BaseDataSourceAdapter:
    return ADAPTER_REGISTRY[source_type]
