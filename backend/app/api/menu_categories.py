from uuid import UUID

from fastapi import APIRouter, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.schemas.tenancy import (
    MenuCategoryCreate,
    MenuCategoryListResponse,
    MenuCategoryResponse,
    MenuCategoryUpdate,
)
from app.services.menu_categories import (
    create_menu_category,
    get_menu_category_or_404,
    list_menu_categories,
    update_menu_category,
)
from app.services.restaurants import (
    require_restaurant_membership,
    require_restaurant_role,
)

router = APIRouter(
    prefix="/restaurants/{restaurant_id}/menu-categories",
    tags=["menu"],
)


@router.get("", response_model=MenuCategoryListResponse)
def list_categories(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    is_active: bool | None = None,
    search: str | None = None,
) -> MenuCategoryListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    categories = list_menu_categories(
        session,
        restaurant_id,
        is_active=is_active,
        search=search,
    )
    return MenuCategoryListResponse(
        items=[MenuCategoryResponse.model_validate(category) for category in categories]
    )


@router.post("", response_model=MenuCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    restaurant_id: UUID,
    payload: MenuCategoryCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuCategoryResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner", "manager"},
        detail="This restaurant role cannot manage menu categories.",
    )
    category = create_menu_category(session, restaurant_id, payload)
    return MenuCategoryResponse.model_validate(category)


@router.get("/{category_id}", response_model=MenuCategoryResponse)
def get_category(
    restaurant_id: UUID,
    category_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuCategoryResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    category = get_menu_category_or_404(session, restaurant_id, category_id)
    return MenuCategoryResponse.model_validate(category)


@router.patch("/{category_id}", response_model=MenuCategoryResponse)
def update_category(
    restaurant_id: UUID,
    category_id: UUID,
    payload: MenuCategoryUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuCategoryResponse:
    require_restaurant_role(
        session,
        current_user.id,
        restaurant_id,
        {"owner", "manager"},
        detail="This restaurant role cannot manage menu categories.",
    )
    category = update_menu_category(session, restaurant_id, category_id, payload)
    return MenuCategoryResponse.model_validate(category)
