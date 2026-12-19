from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.bi_analytics import BiDashboardResponse
from app.services.bi_analytics import build_bi_dashboard
from app.services.restaurants import require_restaurant_membership

router = APIRouter(prefix="/restaurants/{restaurant_id}/analytics", tags=["bi-analytics"])


@router.get("/bi-dashboard", response_model=BiDashboardResponse)
def get_bi_dashboard(
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    category_id: UUID | None = None,
    item_name: str | None = None,
    granularity: Literal["daily", "weekly", "monthly", "yearly"] = "daily",
) -> BiDashboardResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return build_bi_dashboard(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        category_id=category_id,
        item_name=item_name,
        granularity=granularity,
    )
