from collections.abc import Iterable
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Restaurant, RestaurantMembership


def require_restaurant_membership(
    session: Session,
    user_id: UUID,
    restaurant_id: UUID,
) -> str:
    role = session.scalar(
        select(RestaurantMembership.role).where(
            RestaurantMembership.user_id == user_id,
            RestaurantMembership.restaurant_id == restaurant_id,
        )
    )
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    return role


def require_restaurant_role(
    session: Session,
    user_id: UUID,
    restaurant_id: UUID,
    allowed_roles: Iterable[str],
    detail: str = "This restaurant role cannot perform this action.",
) -> str:
    role = require_restaurant_membership(session, user_id, restaurant_id)
    if role not in set(allowed_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )
    return role


def get_restaurant_for_member(
    session: Session,
    user_id: UUID,
    restaurant_id: UUID,
) -> tuple[Restaurant, str]:
    row = session.execute(
        select(Restaurant, RestaurantMembership.role)
        .join(RestaurantMembership, RestaurantMembership.restaurant_id == Restaurant.id)
        .where(
            Restaurant.id == restaurant_id,
            RestaurantMembership.user_id == user_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    restaurant, role = row
    return restaurant, role


def get_membership_for_user(
    session: Session,
    user_id: UUID,
    restaurant_id: UUID,
) -> RestaurantMembership:
    membership = session.scalar(
        select(RestaurantMembership).where(
            RestaurantMembership.user_id == user_id,
            RestaurantMembership.restaurant_id == restaurant_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    return membership


def require_branch_access(
    session: Session,
    user_id: UUID,
    restaurant_id: UUID,
    branch_id: UUID,
) -> RestaurantMembership:
    membership = get_membership_for_user(session, user_id, restaurant_id)
    if membership.branch_id is not None and membership.branch_id != branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role is restricted to an assigned branch.",
        )
    return membership
