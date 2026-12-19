from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import Restaurant, RestaurantMembership
from app.db.session import commit_session
from app.schemas.restaurants import RestaurantCreate, RestaurantResponse, RestaurantUpdate
from app.services.restaurants import (
    delete_restaurant_completely,
    get_restaurant_for_member,
    require_restaurant_role,
)

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


def serialize_restaurant(
    restaurant: Restaurant,
    role: str,
    assigned_branch_id: UUID | None = None,
) -> RestaurantResponse:
    return RestaurantResponse(
        id=restaurant.id,
        name=restaurant.name,
        timezone=restaurant.timezone,
        currency=restaurant.currency,
        role=role,
        assigned_branch_id=assigned_branch_id,
        created_at=restaurant.created_at,
        updated_at=restaurant.updated_at,
    )


@router.get("", response_model=list[RestaurantResponse])
def list_restaurants(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[RestaurantResponse]:
    rows = session.execute(
        select(Restaurant, RestaurantMembership.role, RestaurantMembership.branch_id)
        .join(RestaurantMembership, RestaurantMembership.restaurant_id == Restaurant.id)
        .where(RestaurantMembership.user_id == current_user.id)
        .order_by(Restaurant.name)
    )
    return [
        serialize_restaurant(restaurant, role, branch_id)
        for restaurant, role, branch_id in rows
    ]


@router.post("", response_model=RestaurantResponse, status_code=status.HTTP_201_CREATED)
def create_restaurant(
    payload: RestaurantCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RestaurantResponse:
    restaurant = Restaurant(
        name=payload.name.strip(),
        timezone=payload.timezone.strip(),
        currency=payload.currency,
    )
    session.add(restaurant)
    session.flush()
    session.add(
        RestaurantMembership(
            user_id=current_user.id,
            restaurant_id=restaurant.id,
            role="owner",
        )
    )
    commit_session(session)
    session.refresh(restaurant)
    return serialize_restaurant(restaurant, "owner")


@router.get("/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RestaurantResponse:
    restaurant, role = get_restaurant_for_member(session, current_user.id, restaurant_id)
    membership_branch_id = session.scalar(
        select(RestaurantMembership.branch_id).where(
            RestaurantMembership.user_id == current_user.id,
            RestaurantMembership.restaurant_id == restaurant_id,
        )
    )
    return serialize_restaurant(restaurant, role, membership_branch_id)


@router.patch("/{restaurant_id}", response_model=RestaurantResponse)
def update_restaurant(
    restaurant_id: UUID,
    payload: RestaurantUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RestaurantResponse:
    role = require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can update restaurant settings.",
    )
    restaurant, _ = get_restaurant_for_member(session, current_user.id, restaurant_id)

    if "name" in payload.model_fields_set and payload.name is not None:
        restaurant.name = payload.name
    if "timezone" in payload.model_fields_set and payload.timezone is not None:
        restaurant.timezone = payload.timezone
    if "currency" in payload.model_fields_set and payload.currency is not None:
        restaurant.currency = payload.currency
    restaurant.updated_at = datetime.now(UTC)

    commit_session(session)
    session.refresh(restaurant)
    membership_branch_id = session.scalar(
        select(RestaurantMembership.branch_id).where(
            RestaurantMembership.user_id == current_user.id,
            RestaurantMembership.restaurant_id == restaurant_id,
        )
    )
    return serialize_restaurant(restaurant, role, membership_branch_id)


@router.delete("/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_restaurant(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner"},
        detail="Only restaurant owners can delete restaurants.",
    )
    get_restaurant_for_member(session, current_user.id, restaurant_id)
    delete_restaurant_completely(session, restaurant_id)
    commit_session(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
