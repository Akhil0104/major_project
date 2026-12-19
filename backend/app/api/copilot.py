import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.agents.copilot import (
    LLMProviderError,
    LLMProviderNotConfiguredError,
    _sanitize_llm_base_url,
    answer_sales_question,
    build_deterministic_copilot_answer,
)
from app.api.dependencies import CurrentUser, DatabaseSession
from app.core.config import Settings, get_settings
from app.db.models import RestaurantMembership
from app.schemas.copilot import (
    CopilotActionLink,
    CopilotRequest,
    CopilotResponse,
    CopilotSource,
    GlobalCopilotRequest,
)
from app.services.restaurants import get_membership_for_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/restaurants/{restaurant_id}/copilot", tags=["copilot"])
global_router = APIRouter(prefix="/copilot", tags=["copilot"])


def _resolve_global_restaurant_id(
    session: DatabaseSession, user_id: UUID, requested_restaurant_id: UUID | None
) -> UUID:
    if requested_restaurant_id is not None:
        return requested_restaurant_id
    restaurant_id = session.scalar(
        select(RestaurantMembership.restaurant_id)
        .where(RestaurantMembership.user_id == user_id)
        .order_by(RestaurantMembership.created_at.asc())
        .limit(1)
    )
    if restaurant_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No authorized restaurant workspace found for this account.",
        )
    return restaurant_id


def _resolve_scoped_branch_id(
    membership: RestaurantMembership,
    requested_branch_id: UUID | None,
) -> UUID | None:
    if membership.branch_id is not None:
        if requested_branch_id is not None and requested_branch_id != membership.branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role is restricted to an assigned branch.",
            )
        return membership.branch_id
    return requested_branch_id


@router.post("/chat", response_model=CopilotResponse)
async def ask_copilot(
    restaurant_id: UUID,
    payload: CopilotRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopilotResponse:
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    effective_branch_id = _resolve_scoped_branch_id(membership, payload.branch_id)
    if not settings.is_llm_provider_configured:
        logger.warning(
            "Copilot chat requested while LLM provider is not configured.",
            extra={
                "event": "copilot.chat.not_configured",
                "llm_model": settings.llm_model or "unconfigured",
                "llm_base_url": _sanitize_llm_base_url(settings.llm_base_url),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The copilot LLM provider is not configured.",
        )
    try:
        answer = await answer_sales_question(
            session=session,
            settings=settings,
            restaurant_id=restaurant_id,
            question=payload.question,
            history=[message.model_dump() for message in payload.history],
            start_date=payload.start_date,
            end_date=payload.end_date,
            branch_id=effective_branch_id,
            role=membership.role,
            current_page=payload.current_page,
        )
    except LLMProviderNotConfiguredError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The copilot LLM provider is not configured.",
        ) from None
    except LLMProviderError as exc:
        logger.warning(
            "Copilot chat failed due to upstream LLM provider error.",
            extra={
                "event": "copilot.chat.provider_error",
                "llm_model": settings.llm_model or "unconfigured",
                "llm_base_url": _sanitize_llm_base_url(settings.llm_base_url),
                "http_status_category": f"{exc.status_code // 100}xx",
            },
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.user_detail,
        ) from None
    except SQLAlchemyError:
        logger.exception("Database error while retrieving copilot evidence.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve restaurant data from PostgreSQL.",
        ) from None

    return CopilotResponse(
        answer=str(answer["answer"]),
        restaurant_id=restaurant_id,
        actions=[CopilotActionLink(**item) for item in answer.get("actions", [])],
        faq_sources=list(answer.get("faq_sources", [])),
        source=CopilotSource(
            record_type=str(answer["record_type"]),
            start_date=payload.start_date,
            end_date=payload.end_date,
            currency=str(answer["currency"]),
            sales_line_count=int(answer["sales_line_count"]),
            branch_id=effective_branch_id,
            domains=list(answer.get("domains", [])),
        ),
    )


@router.post("/insights", response_model=CopilotResponse)
def ask_copilot_insights(
    restaurant_id: UUID,
    payload: CopilotRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> CopilotResponse:
    """Return a deterministic, database-grounded answer without requiring an external LLM."""
    membership = get_membership_for_user(session, current_user.id, restaurant_id)
    effective_branch_id = _resolve_scoped_branch_id(membership, payload.branch_id)
    result = build_deterministic_copilot_answer(
        session=session,
        restaurant_id=restaurant_id,
        question=payload.question,
        start_date=payload.start_date,
        end_date=payload.end_date,
        branch_id=effective_branch_id,
        role=membership.role,
        current_page=payload.current_page,
    )
    return CopilotResponse(
        answer=str(result["answer"]),
        restaurant_id=restaurant_id,
        actions=[CopilotActionLink(**item) for item in result.get("actions", [])],
        faq_sources=list(result.get("faq_sources", [])),
        source=CopilotSource(
            record_type=str(result["record_type"]),
            start_date=payload.start_date,
            end_date=payload.end_date,
            currency=str(result["currency"]),
            sales_line_count=int(result["sales_line_count"]),
            branch_id=effective_branch_id,
            domains=list(result.get("domains", [])),
        ),
    )


@global_router.post("/chat", response_model=CopilotResponse)
async def ask_global_copilot(
    payload: GlobalCopilotRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopilotResponse:
    target_restaurant_id = _resolve_global_restaurant_id(
        session, current_user.id, payload.restaurant_id
    )
    return await ask_copilot(
        restaurant_id=target_restaurant_id,
        payload=payload,
        current_user=current_user,
        session=session,
        settings=settings,
    )


@global_router.post("/insights", response_model=CopilotResponse)
def ask_global_copilot_insights(
    payload: GlobalCopilotRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> CopilotResponse:
    target_restaurant_id = _resolve_global_restaurant_id(
        session, current_user.id, payload.restaurant_id
    )
    return ask_copilot_insights(
        restaurant_id=target_restaurant_id,
        payload=payload,
        current_user=current_user,
        session=session,
    )
