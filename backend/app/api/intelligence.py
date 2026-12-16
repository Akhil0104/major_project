from datetime import date
from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.intelligence import IntelligenceRadarResponse, RecommendationsResponse
from app.services.intelligence import build_intelligence_radar, build_recommendations
from app.services.restaurants import require_restaurant_membership

router = APIRouter(prefix="/restaurants/{restaurant_id}/intelligence", tags=["intelligence"])


@router.get("/radar", response_model=IntelligenceRadarResponse)
def get_intelligence_radar(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> IntelligenceRadarResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return build_intelligence_radar(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )


@router.get("/recommendations", response_model=RecommendationsResponse)
def get_recommendations(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> RecommendationsResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return build_recommendations(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
