from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.expenses import (
    ExpenseCreate,
    ExpenseListResponse,
    ExpenseResponse,
    ExpenseSummaryResponse,
    ExpenseUpdate,
)
from app.services.expenses import (
    calculate_expense_summary,
    create_expense_record,
    list_expenses,
    update_expense_record,
    void_expense_record,
)
from app.services.restaurants import require_restaurant_membership, require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/expenses", tags=["expenses"])
WRITE_ROLES = ("owner", "manager")


def _require_expense_write_access(
    session: DatabaseSession, user_id: UUID, restaurant_id: UUID
) -> None:
    require_restaurant_role(
        session,
        user_id,
        restaurant_id,
        WRITE_ROLES,
        detail="This restaurant role cannot modify expense data.",
    )


@router.get("", response_model=ExpenseListResponse)
def get_expenses(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    include_voided: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
) -> ExpenseListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return ExpenseListResponse(
        items=list_expenses(
            session,
            restaurant_id,
            branch_id=branch_id,
            category=category,
            start_date=start_date,
            end_date=end_date,
            include_voided=include_voided,
            limit=limit,
        )
    )


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    restaurant_id: UUID,
    payload: ExpenseCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ExpenseResponse:
    _require_expense_write_access(session, current_user.id, restaurant_id)
    return create_expense_record(
        session,
        restaurant_id,
        current_user.id,
        payload,
        actor_email=current_user.email,
    )


@router.patch("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    restaurant_id: UUID,
    expense_id: UUID,
    payload: ExpenseUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ExpenseResponse:
    _require_expense_write_access(session, current_user.id, restaurant_id)
    return update_expense_record(
        session,
        restaurant_id,
        expense_id,
        payload,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.post("/{expense_id}/void", response_model=ExpenseResponse)
def void_expense(
    restaurant_id: UUID,
    expense_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ExpenseResponse:
    _require_expense_write_access(session, current_user.id, restaurant_id)
    return void_expense_record(
        session,
        restaurant_id,
        expense_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
    )


@router.get("/summary", response_model=ExpenseSummaryResponse)
def get_expenses_summary(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
) -> ExpenseSummaryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return calculate_expense_summary(
        session, restaurant_id, start_date, end_date, branch_id=branch_id
    )
