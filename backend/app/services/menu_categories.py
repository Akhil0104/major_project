from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import MenuCategory
from app.db.session import commit_session
from app.schemas.tenancy import MenuCategoryCreate, MenuCategoryUpdate


def list_menu_categories(
    session: Session,
    restaurant_id: UUID,
    is_active: bool | None = None,
    search: str | None = None,
) -> list[MenuCategory]:
    statement = select(MenuCategory).where(MenuCategory.restaurant_id == restaurant_id)
    if is_active is not None:
        statement = statement.where(MenuCategory.is_active == is_active)

    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            or_(
                func.lower(MenuCategory.name).contains(normalized_search, autoescape=True),
                func.lower(func.coalesce(MenuCategory.description, "")).contains(
                    normalized_search, autoescape=True
                ),
            )
        )

    statement = statement.order_by(
        MenuCategory.display_order.asc(),
        func.lower(MenuCategory.name).asc(),
    )
    return list(session.scalars(statement).all())


def get_menu_category_or_404(
    session: Session,
    restaurant_id: UUID,
    category_id: UUID,
) -> MenuCategory:
    category = session.scalar(
        select(MenuCategory).where(
            MenuCategory.id == category_id,
            MenuCategory.restaurant_id == restaurant_id,
        )
    )
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu category was not found.",
        )
    return category


def create_menu_category(
    session: Session,
    restaurant_id: UUID,
    payload: MenuCategoryCreate,
) -> MenuCategory:
    duplicate = session.scalar(
        select(MenuCategory.id).where(
            MenuCategory.restaurant_id == restaurant_id,
            func.lower(MenuCategory.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu category with this name already exists.",
        )

    category = MenuCategory(
        restaurant_id=restaurant_id,
        name=payload.name,
        description=payload.description,
        display_order=payload.display_order,
    )
    session.add(category)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu category with this name already exists.",
        ) from None
    session.refresh(category)
    return category


def update_menu_category(
    session: Session,
    restaurant_id: UUID,
    category_id: UUID,
    payload: MenuCategoryUpdate,
) -> MenuCategory:
    category = get_menu_category_or_404(session, restaurant_id, category_id)

    if "name" in payload.model_fields_set and payload.name is not None:
        duplicate = session.scalar(
            select(MenuCategory.id).where(
                MenuCategory.restaurant_id == restaurant_id,
                MenuCategory.id != category_id,
                func.lower(MenuCategory.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A menu category with this name already exists.",
            )
        category.name = payload.name

    if "description" in payload.model_fields_set:
        category.description = payload.description
    if "display_order" in payload.model_fields_set and payload.display_order is not None:
        category.display_order = payload.display_order
    if "is_active" in payload.model_fields_set and payload.is_active is not None:
        category.is_active = payload.is_active

    category.updated_at = datetime.now(UTC)

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu category with this name already exists.",
        ) from None
    session.refresh(category)
    return category
