from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

SignalSeverity = Literal["info", "warning", "critical"]
ConfidenceLevel = Literal["high", "medium", "low"]
SignalDomain = Literal[
    "sales", "inventory", "waste", "expenses", "menu", "forecast", "procurement"
]
RecommendationPriority = Literal["high", "medium", "low"]


class IntelligenceSignal(BaseModel):
    id: str
    domain: SignalDomain
    severity: SignalSeverity
    title: str
    summary: str
    metric_label: str
    metric_value: str
    action_route: str


class IntelligenceRadarResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    currency: str
    critical_count: int
    warning_count: int
    info_count: int
    signals: list[IntelligenceSignal]


class ActionRecommendation(BaseModel):
    id: str
    priority: RecommendationPriority
    domain: SignalDomain
    title: str
    rationale: str
    evidence: str
    target_route: str
    target_label: str


class RecommendationsResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    currency: str
    recommendations: list[ActionRecommendation]


class AgentSummaryItem(BaseModel):
    agent: str
    summary: str


class RootCauseFinding(BaseModel):
    id: str
    detected_problem: str
    affected_metric: str
    supporting_data: str
    possible_root_causes: list[str]
    confidence_level: ConfidenceLevel
    recommended_actions: list[str]


class RootCauseAnalysisResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None
    start_date: date
    end_date: date
    currency: str
    agents: list[AgentSummaryItem]
    findings: list[RootCauseFinding]
