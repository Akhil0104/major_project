from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Branch, Expense, Ingredient, Restaurant, SaleLine, WasteRecord
from app.db.session import commit_session
from app.schemas.expenses import (
    ExpenseBranchMetric,
    ExpenseCategoryMetric,
    ExpenseCreate,
    ExpenseMonthlyMetric,
    ExpenseResponse,
    ExpenseSummaryResponse,
    ExpenseUpdate,
)
from app.services.audit import record_audit_event
from app.services.branches import get_restaurant_branch_or_404

MONEY_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _quantize_pct(value: Decimal) -> Decimal:
    return value.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)


def _share_pct(part: Decimal, total: Decimal) -> Decimal:
    if total <= 0 or part <= 0:
        return Decimal("0.00")
    return _quantize_pct((part / total) * Decimal("100"))


def _serialize_expense(expense: Expense, branch_name: str | None) -> ExpenseResponse:
    return ExpenseResponse(
        id=expense.id,
        restaurant_id=expense.restaurant_id,
        branch_id=expense.branch_id,
        category=expense.category,
        amount=expense.amount,
        currency=expense.currency,
        expense_date=expense.expense_date,
        description=expense.description,
        receipt_reference=expense.receipt_reference,
        voided_at=expense.voided_at,
        created_at=expense.created_at,
        branch_name=branch_name,
    )


def list_expenses(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    include_voided: bool = False,
    limit: int = 200,
) -> list[ExpenseResponse]:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    statement = (
        select(Expense, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == Expense.branch_id) & (Branch.restaurant_id == Expense.restaurant_id),
        )
        .where(Expense.restaurant_id == restaurant_id)
    )
    if not include_voided:
        statement = statement.where(Expense.voided_at.is_(None))
    if branch_id is not None:
        statement = statement.where(Expense.branch_id == branch_id)
    if category and category.strip():
        statement = statement.where(
            func.lower(Expense.category) == category.strip().lower()
        )
    if start_date is not None:
        statement = statement.where(Expense.expense_date >= start_date)
    if end_date is not None:
        statement = statement.where(Expense.expense_date <= end_date)

    rows = session.execute(
        statement.order_by(Expense.expense_date.desc(), Expense.created_at.desc()).limit(limit)
    ).all()
    return [_serialize_expense(exp, b_name) for exp, b_name in rows]


def create_expense_record(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: ExpenseCreate,
    *,
    actor_email: str | None = None,
) -> ExpenseResponse:
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    branch_name: str | None = None
    if payload.branch_id is not None:
        branch = get_restaurant_branch_or_404(
            session, restaurant_id, payload.branch_id, require_active=True
        )
        branch_name = branch.name

    expense = Expense(
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        created_by_id=user_id,
        category=payload.category,
        amount=_quantize_money(payload.amount),
        currency=currency,
        expense_date=payload.expense_date,
        description=payload.description,
        receipt_reference=payload.receipt_reference,
    )
    session.add(expense)
    session.flush()
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="expense",
        entity_id=expense.id,
        action="create",
        changes={
            "branch_id": str(expense.branch_id) if expense.branch_id else None,
            "category": expense.category,
            "amount": str(expense.amount),
            "expense_date": expense.expense_date.isoformat(),
        },
    )
    commit_session(session)
    session.refresh(expense)
    return _serialize_expense(expense, branch_name)


def update_expense_record(
    session: Session,
    restaurant_id: UUID,
    expense_id: UUID,
    payload: ExpenseUpdate,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> ExpenseResponse:
    row = session.execute(
        select(Expense, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == Expense.branch_id) & (Branch.restaurant_id == Expense.restaurant_id),
        )
        .where(Expense.id == expense_id, Expense.restaurant_id == restaurant_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense was not found.",
        )
    expense, branch_name = row
    if expense.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Voided expenses cannot be edited.",
        )

    changes: dict[str, object] = {}
    if "description" in payload.model_fields_set:
        if payload.description != expense.description:
            changes["description"] = {"from": expense.description, "to": payload.description}
        expense.description = payload.description
    if "receipt_reference" in payload.model_fields_set:
        if payload.receipt_reference != expense.receipt_reference:
            changes["receipt_reference"] = {
                "from": expense.receipt_reference,
                "to": payload.receipt_reference,
            }
        expense.receipt_reference = payload.receipt_reference

    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="expense",
        entity_id=expense.id,
        action="update",
        changes=changes or None,
    )
    commit_session(session)
    session.refresh(expense)
    return _serialize_expense(expense, branch_name)


def void_expense_record(
    session: Session,
    restaurant_id: UUID,
    expense_id: UUID,
    *,
    actor_id: UUID,
    actor_email: str | None = None,
) -> ExpenseResponse:
    row = session.execute(
        select(Expense, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == Expense.branch_id) & (Branch.restaurant_id == Expense.restaurant_id),
        )
        .where(Expense.id == expense_id, Expense.restaurant_id == restaurant_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense was not found.",
        )
    expense, branch_name = row
    if expense.voided_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Expense is already voided.",
        )

    expense.voided_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="expense",
        entity_id=expense.id,
        action="void",
        changes={"amount": str(expense.amount), "category": expense.category},
    )
    commit_session(session)
    session.refresh(expense)
    return _serialize_expense(expense, branch_name)


def calculate_expense_summary(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> ExpenseSummaryResponse:
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    conditions = [
        Expense.restaurant_id == restaurant_id,
        Expense.expense_date >= start_date,
        Expense.expense_date <= end_date,
    ]
    if branch_id is not None:
        conditions.append(Expense.branch_id == branch_id)

    rows = session.execute(
        select(Expense, Branch.name)
        .outerjoin(
            Branch,
            (Branch.id == Expense.branch_id) & (Branch.restaurant_id == Expense.restaurant_id),
        )
        .where(*conditions)
    ).all()

    total_expenses = Decimal("0")
    active_count = 0
    voided_count = 0
    cat_totals: dict[str, tuple[Decimal, int]] = defaultdict(lambda: (Decimal("0"), 0))
    branch_totals: dict[tuple[UUID | None, str], tuple[Decimal, int]] = defaultdict(
        lambda: (Decimal("0"), 0)
    )
    month_totals: dict[str, tuple[Decimal, int]] = defaultdict(lambda: (Decimal("0"), 0))

    for exp, b_name in rows:
        if exp.voided_at is not None:
            voided_count += 1
            continue
        active_count += 1
        total_expenses += exp.amount

        c_amt, c_cnt = cat_totals[exp.category]
        cat_totals[exp.category] = (c_amt + exp.amount, c_cnt + 1)

        b_key = (exp.branch_id, b_name if b_name is not None else "Restaurant-wide / Unassigned")
        b_amt, b_cnt = branch_totals[b_key]
        branch_totals[b_key] = (b_amt + exp.amount, b_cnt + 1)

        month_key = exp.expense_date.strftime("%Y-%m")
        m_amt, m_cnt = month_totals[month_key]
        month_totals[month_key] = (m_amt + exp.amount, m_cnt + 1)

    total_expenses = _quantize_money(total_expenses)

    # Combined deterministic financial context: sales revenue & ingredient-linked waste cost
    sale_conditions = [
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.business_date >= start_date,
        SaleLine.business_date <= end_date,
    ]
    waste_conditions = [
        WasteRecord.restaurant_id == restaurant_id,
        WasteRecord.business_date >= start_date,
        WasteRecord.business_date <= end_date,
    ]
    if branch_id is not None:
        sale_conditions.append(SaleLine.branch_id == branch_id)
        waste_conditions.append(WasteRecord.branch_id == branch_id)

    sales_revenue = _quantize_money(
        session.scalar(
            select(func.coalesce(func.sum(SaleLine.total_amount), Decimal("0"))).where(
                *sale_conditions
            )
        )
        or Decimal("0")
    )
    waste_cost = _quantize_money(
        session.scalar(
            select(
                func.coalesce(
                    func.sum(WasteRecord.quantity * Ingredient.unit_cost), Decimal("0")
                )
            )
            .join(
                Ingredient,
                (Ingredient.id == WasteRecord.ingredient_id)
                & (Ingredient.restaurant_id == WasteRecord.restaurant_id),
            )
            .where(*waste_conditions)
        )
        or Decimal("0")
    )
    net_operating_result = _quantize_money(sales_revenue - total_expenses - waste_cost)

    by_category = [
        ExpenseCategoryMetric(
            category=cat,
            total_amount=_quantize_money(amt),
            record_count=cnt,
            share_pct=_share_pct(amt, total_expenses),
        )
        for cat, (amt, cnt) in sorted(
            cat_totals.items(), key=lambda pair: (-pair[1][0], pair[0].casefold())
        )
    ]
    by_branch = [
        ExpenseBranchMetric(
            branch_id=b_id,
            branch_name=b_label,
            total_amount=_quantize_money(amt),
            record_count=cnt,
            share_pct=_share_pct(amt, total_expenses),
        )
        for (b_id, b_label), (amt, cnt) in sorted(
            branch_totals.items(), key=lambda pair: (-pair[1][0], pair[0][1].casefold())
        )
    ]
    by_month = [
        ExpenseMonthlyMetric(
            month=month_key,
            total_amount=_quantize_money(amt),
            record_count=cnt,
        )
        for month_key, (amt, cnt) in sorted(month_totals.items())
    ]

    return ExpenseSummaryResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=currency,
        total_expenses=total_expenses,
        expense_count=active_count,
        voided_count=voided_count,
        sales_revenue=sales_revenue,
        waste_cost=waste_cost,
        net_operating_result=net_operating_result,
        by_category=by_category,
        by_branch=by_branch,
        by_month=by_month,
    )
