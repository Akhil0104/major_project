from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.agents.domain_agents import run_multi_agent_analysis
from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.intelligence import (
    IntelligenceRadarResponse,
    RecommendationsResponse,
    RootCauseAnalysisResponse,
)
from app.services.intelligence import build_intelligence_radar, build_recommendations
from app.services.restaurants import get_membership_for_user, require_restaurant_membership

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


@router.get("/root-cause", response_model=RootCauseAnalysisResponse)
def get_root_cause_analysis(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> RootCauseAnalysisResponse:
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    if membership.branch_id is not None:
        if branch_id is not None and branch_id != membership.branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role is restricted to an assigned branch.",
            )
        effective_branch = membership.branch_id
    else:
        effective_branch = branch_id
    _, rca = run_multi_agent_analysis(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=effective_branch,
        role=membership.role,
    )
    return rca
