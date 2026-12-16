from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Branch
from app.db.session import commit_session
from app.schemas.tenancy import BranchCreate, BranchUpdate


def list_restaurant_branches(
    session: Session,
    restaurant_id: UUID,
    is_active: bool | None = None,
    search: str | None = None,
) -> list[Branch]:
    statement = select(Branch).where(Branch.restaurant_id == restaurant_id)
    if is_active is not None:
        statement = statement.where(Branch.is_active == is_active)

    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            or_(
                func.lower(Branch.name).contains(normalized_search, autoescape=True),
                func.lower(func.coalesce(Branch.address, "")).contains(
                    normalized_search, autoescape=True
                ),
                func.lower(func.coalesce(Branch.phone, "")).contains(
                    normalized_search, autoescape=True
                ),
            )
        )

    statement = statement.order_by(Branch.is_active.desc(), Branch.name.asc())
    return list(session.scalars(statement).all())


def get_restaurant_branch_or_404(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
    require_active: bool = False,
) -> Branch:
    branch = session.scalar(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.restaurant_id == restaurant_id,
        )
    )
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch was not found.",
        )
    if require_active and not branch.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Selected branch is inactive.",
        )
    return branch


def create_restaurant_branch(
    session: Session,
    restaurant_id: UUID,
    payload: BranchCreate,
) -> Branch:
    duplicate = session.scalar(
        select(Branch.id).where(
            Branch.restaurant_id == restaurant_id,
            func.lower(Branch.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A branch with this name already exists.",
        )

    branch = Branch(
        restaurant_id=restaurant_id,
        name=payload.name,
        timezone=payload.timezone,
        address=payload.address,
        phone=payload.phone,
    )
    session.add(branch)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A branch with this name already exists.",
        ) from None
    session.refresh(branch)
    return branch


def update_restaurant_branch(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
    payload: BranchUpdate,
) -> Branch:
    branch = get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    if "name" in payload.model_fields_set and payload.name is not None:
        duplicate = session.scalar(
            select(Branch.id).where(
                Branch.restaurant_id == restaurant_id,
                Branch.id != branch_id,
                func.lower(Branch.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A branch with this name already exists.",
            )
        branch.name = payload.name

    if "timezone" in payload.model_fields_set:
        branch.timezone = payload.timezone
    if "address" in payload.model_fields_set:
        branch.address = payload.address
    if "phone" in payload.model_fields_set:
        branch.phone = payload.phone
    if "is_active" in payload.model_fields_set and payload.is_active is not None:
        branch.is_active = payload.is_active

    branch.updated_at = datetime.now(UTC)

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A branch with this name already exists.",
        ) from None
    session.refresh(branch)
    return branch
