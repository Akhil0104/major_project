from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import CurrentUser, DatabaseSession
from app.core.config import Settings, get_settings
from app.schemas.chart_analytics import (
    AiReportRequest,
    AiReportResponse,
    AnalyticsChartsResponse,
)
from app.services.ai_reports import export_ai_report_xlsx, generate_ai_report
from app.services.chart_analytics import build_analytics_charts
from app.services.restaurants import require_restaurant_membership

router = APIRouter(prefix="/restaurants/{restaurant_id}/analytics", tags=["chart-analytics"])


@router.get("/charts", response_model=AnalyticsChartsResponse)
def get_analytics_charts(
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    granularity: Literal["daily", "weekly", "monthly", "yearly"] = "daily",
) -> AnalyticsChartsResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return build_analytics_charts(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        granularity=granularity,
    )


@router.post("/ai-report", response_model=AiReportResponse)
async def create_ai_report(
    restaurant_id: UUID,
    payload: AiReportRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiReportResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return await generate_ai_report(session, settings, restaurant_id, payload)


@router.post("/ai-report/export")
async def export_ai_report(
    restaurant_id: UUID,
    payload: AiReportRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    report = await generate_ai_report(session, settings, restaurant_id, payload)
    content = export_ai_report_xlsx(report)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bizmind_ai_report.xlsx"'},
    )
