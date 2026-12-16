import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO

from pydantic import ValidationError

from app.schemas.sales import ImportIssue, SaleEntry

MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_ROWS = 5_000
REQUIRED_COLUMNS = ("business_date", "item_name", "quantity", "unit_price")


@dataclass(frozen=True)
class ParsedSalesImport:
    rows: list[SaleEntry]
    issues: list[ImportIssue]


def parse_sales_csv(content: bytes) -> ParsedSalesImport:
    if len(content) > MAX_IMPORT_BYTES:
        return ParsedSalesImport(
            rows=[],
            issues=[ImportIssue(row=0, message="CSV exceeds the 1 MB size limit.")],
        )

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ParsedSalesImport(
            rows=[],
            issues=[ImportIssue(row=0, message="CSV must use UTF-8 encoding.")],
        )

    entries: list[SaleEntry] = []
    issues: list[ImportIssue] = []
    try:
        reader = csv.DictReader(StringIO(text, newline=""))
        if reader.fieldnames is None or tuple(reader.fieldnames) != REQUIRED_COLUMNS:
            return ParsedSalesImport(
                rows=[],
                issues=[
                    ImportIssue(
                        row=1,
                        message=f"CSV headers must be exactly: {', '.join(REQUIRED_COLUMNS)}.",
                    )
                ],
            )

        for row_number, row in enumerate(reader, start=2):
            if row_number > MAX_IMPORT_ROWS + 1:
                issues.append(
                    ImportIssue(
                        row=row_number,
                        message=f"CSV exceeds {MAX_IMPORT_ROWS} data rows.",
                    )
                )
                break
            if None in row or any(value is None for value in row.values()):
                issues.append(
                    ImportIssue(row=row_number, message="Row has missing or extra columns.")
                )
                continue
            if all(not value.strip() for value in row.values()):
                continue

            try:
                entries.append(
                    SaleEntry(
                        business_date=date.fromisoformat(row["business_date"].strip()),
                        item_name=row["item_name"].strip(),
                        quantity=Decimal(row["quantity"].strip()),
                        unit_price=Decimal(row["unit_price"].strip()),
                    )
                )
            except (ValueError, InvalidOperation, ValidationError) as error:
                issues.append(ImportIssue(row=row_number, message=f"Invalid row: {error}"))
    except csv.Error:
        issues.append(ImportIssue(row=0, message="CSV could not be parsed."))

    if not entries and not issues:
        issues.append(ImportIssue(row=0, message="CSV contains no data rows."))
    return ParsedSalesImport(rows=entries, issues=issues)
