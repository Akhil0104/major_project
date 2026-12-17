import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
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
from app.schemas.copilot import CopilotRequest, CopilotResponse, CopilotSource
from app.services.restaurants import require_restaurant_membership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/restaurants/{restaurant_id}/copilot", tags=["copilot"])


@router.post("/chat", response_model=CopilotResponse)
async def ask_copilot(
    restaurant_id: UUID,
    payload: CopilotRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopilotResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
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
            branch_id=payload.branch_id,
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
        source=CopilotSource(
            record_type=str(answer["record_type"]),
            start_date=payload.start_date,
            end_date=payload.end_date,
            currency=str(answer["currency"]),
            sales_line_count=int(answer["sales_line_count"]),
            branch_id=payload.branch_id,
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
    require_restaurant_membership(session, current_user.id, restaurant_id)
    result = build_deterministic_copilot_answer(
        session=session,
        restaurant_id=restaurant_id,
        question=payload.question,
        start_date=payload.start_date,
        end_date=payload.end_date,
        branch_id=payload.branch_id,
    )
    return CopilotResponse(
        answer=str(result["answer"]),
        restaurant_id=restaurant_id,
        source=CopilotSource(
            record_type=str(result["record_type"]),
            start_date=payload.start_date,
            end_date=payload.end_date,
            currency=str(result["currency"]),
            sales_line_count=int(result["sales_line_count"]),
            branch_id=payload.branch_id,
            domains=list(result.get("domains", [])),
        ),
    )
