from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, select

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import Branch, RestaurantMembership, User
from app.db.session import commit_session
from app.schemas.memberships import MembershipCreate, MembershipResponse, MembershipUpdate
from app.services.restaurants import require_restaurant_role

router = APIRouter(prefix="/restaurants/{restaurant_id}/memberships", tags=["memberships"])


def _serialize_membership(
    membership: RestaurantMembership,
    user: User,
    branch_name: str | None,
) -> MembershipResponse:
    return MembershipResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=membership.role,
        branch_id=membership.branch_id,
        branch_name=branch_name,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    )


def _validate_branch_for_restaurant(
    session: DatabaseSession,
    restaurant_id: UUID,
    branch_id: UUID | None,
) -> str | None:
    if branch_id is None:
        return None
    branch = session.scalar(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.restaurant_id == restaurant_id,
        )
    )
    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch was not found for this restaurant.",
        )
    return branch.name


def _count_owners(session: DatabaseSession, restaurant_id: UUID) -> int:
    count = session.scalar(
        select(func.count(RestaurantMembership.user_id)).where(
            RestaurantMembership.restaurant_id == restaurant_id,
            RestaurantMembership.role == "owner",
        )
    )
    return int(count or 0)


@router.get("", response_model=list[MembershipResponse])
def list_memberships(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MembershipResponse]:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can view team memberships.",
    )
    rows = session.execute(
        select(RestaurantMembership, User, Branch.name)
        .join(User, User.id == RestaurantMembership.user_id)
        .outerjoin(Branch, Branch.id == RestaurantMembership.branch_id)
        .where(RestaurantMembership.restaurant_id == restaurant_id)
        .order_by(RestaurantMembership.role, User.email)
    )
    return [
        _serialize_membership(membership, user, branch_name)
        for membership, user, branch_name in rows
    ]


@router.post("", response_model=MembershipResponse, status_code=status.HTTP_201_CREATED)
def assign_membership(
    restaurant_id: UUID,
    payload: MembershipCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MembershipResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can assign team memberships.",
    )
    email = str(payload.email).strip().lower()
    target_user = session.scalar(select(User).where(User.email == email))
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered account found for that email. Have them sign up first.",
        )

    existing = session.scalar(
        select(RestaurantMembership).where(
            RestaurantMembership.restaurant_id == restaurant_id,
            RestaurantMembership.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User already has a membership in this restaurant.",
        )

    branch_name = _validate_branch_for_restaurant(session, restaurant_id, payload.branch_id)
    now = datetime.now(UTC)
    membership = RestaurantMembership(
        user_id=target_user.id,
        restaurant_id=restaurant_id,
        role=payload.role,
        branch_id=payload.branch_id,
        created_at=now,
        updated_at=now,
    )
    session.add(membership)
    commit_session(session)
    session.refresh(membership)
    return _serialize_membership(membership, target_user, branch_name)


@router.patch("/{member_user_id}", response_model=MembershipResponse)
def update_membership(
    restaurant_id: UUID,
    member_user_id: UUID,
    payload: MembershipUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MembershipResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can update team memberships.",
    )
    row = session.execute(
        select(RestaurantMembership, User)
        .join(User, User.id == RestaurantMembership.user_id)
        .where(
            RestaurantMembership.restaurant_id == restaurant_id,
            RestaurantMembership.user_id == member_user_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team membership was not found.",
        )
    membership, target_user = row

    fields_set = payload.model_fields_set
    if "role" in fields_set and payload.role is not None:
        if membership.role == "owner" and payload.role != "owner":
            if _count_owners(session, restaurant_id) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot demote the last owner of the restaurant.",
                )
        membership.role = payload.role

    branch_name: str | None = None
    if "branch_id" in fields_set:
        branch_name = _validate_branch_for_restaurant(session, restaurant_id, payload.branch_id)
        membership.branch_id = payload.branch_id
    elif membership.branch_id is not None:
        branch_name = session.scalar(select(Branch.name).where(Branch.id == membership.branch_id))

    membership.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(membership)
    return _serialize_membership(membership, target_user, branch_name)


@router.delete("/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_membership(
    restaurant_id: UUID,
    member_user_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can remove team memberships.",
    )
    membership = session.scalar(
        select(RestaurantMembership).where(
            RestaurantMembership.restaurant_id == restaurant_id,
            RestaurantMembership.user_id == member_user_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team membership was not found.",
        )
    if membership.role == "owner" and _count_owners(session, restaurant_id) <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot remove the last owner of the restaurant.",
        )
    session.delete(membership)
    commit_session(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
