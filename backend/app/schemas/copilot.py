from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class CopilotMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2_000)


class CopilotRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2_000)
    start_date: date
    end_date: date
    branch_id: UUID | None = None
    current_page: str | None = Field(default=None, max_length=120)
    history: list[CopilotMessage] = Field(default_factory=list, max_length=8)

    @field_validator("question")
    @classmethod
    def reject_blank_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("question cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_date_range(self) -> "CopilotRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date.")
        if (self.end_date - self.start_date).days > 365:
            raise ValueError("The requested date range cannot exceed 366 days.")
        return self


class GlobalCopilotRequest(CopilotRequest):
    restaurant_id: UUID | None = None


class CopilotSource(BaseModel):
    record_type: str
    start_date: date
    end_date: date
    currency: str
    sales_line_count: int
    branch_id: UUID | None = None
    domains: list[str] = Field(default_factory=list)


class CopilotActionLink(BaseModel):
    label: str
    path: str
    description: str = ""


class CopilotResponse(BaseModel):
    answer: str
    source: CopilotSource
    restaurant_id: UUID
    actions: list[CopilotActionLink] = Field(default_factory=list)
    faq_sources: list[str] = Field(default_factory=list)
