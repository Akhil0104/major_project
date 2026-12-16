from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, DatabaseSession
from app.db.models import (
    BranchIngredientStock,
    ForecastPoint,
    ForecastRun,
    Ingredient,
    MenuItem,
    Recipe,
    RecipeIngredient,
)
from app.db.session import commit_session
from app.schemas.menu import (
    IngredientCreate,
    IngredientEntityResponse,
    IngredientPlanItem,
    IngredientPlanResponse,
    IngredientResponse,
    IngredientUpdate,
    MenuItemCreate,
    MenuItemEntityResponse,
    MenuItemListResponse,
    MenuItemResponse,
    MenuItemUpdate,
    MenuProfitabilityResponse,
    RecipeDetailResponse,
    RecipeIngredientCreate,
    RecipeIngredientUpdate,
    RecipeUpdate,
    StockUpdate,
)
from app.services.branches import get_restaurant_branch_or_404
from app.services.menu import (
    add_recipe_ingredient_record,
    calculate_menu_profitability,
    create_menu_item_record,
    delete_recipe_ingredient_record,
    get_menu_item_detail,
    get_menu_item_recipe_detail,
    list_menu_items,
    update_ingredient_record,
    update_menu_item_recipe_record,
    update_menu_item_record,
    update_recipe_ingredient_record,
)
from app.services.restaurants import require_restaurant_membership

router = APIRouter(prefix="/restaurants/{restaurant_id}", tags=["menu"])


@router.get("/ingredients", response_model=list[IngredientResponse])
def list_ingredients(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[IngredientResponse]:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    ingredients = session.scalars(
        select(Ingredient)
        .where(Ingredient.restaurant_id == restaurant_id)
        .order_by(Ingredient.name)
    ).all()
    return [
        IngredientResponse(
            id=ingredient.id,
            name=ingredient.name,
            unit=ingredient.unit,
            unit_cost=ingredient.unit_cost,
            current_stock=ingredient.current_stock,
        )
        for ingredient in ingredients
    ]


def require_write_role(role: str) -> None:
    if role not in {"owner", "manager"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This restaurant role cannot modify menu or inventory data.",
        )


@router.post("/ingredients", response_model=IngredientResponse, status_code=status.HTTP_201_CREATED)
def create_ingredient(
    restaurant_id: UUID,
    payload: IngredientCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> IngredientResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    duplicate = session.scalar(
        select(Ingredient.id).where(
            Ingredient.restaurant_id == restaurant_id,
            func.lower(Ingredient.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ingredient with this name already exists.",
        )
    ingredient = Ingredient(restaurant_id=restaurant_id, **payload.model_dump())
    session.add(ingredient)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ingredient with this name already exists.",
        ) from None
    session.refresh(ingredient)
    return IngredientResponse(
        id=ingredient.id,
        name=ingredient.name,
        unit=ingredient.unit,
        unit_cost=ingredient.unit_cost,
        current_stock=ingredient.current_stock,
    )


@router.patch("/ingredients/{ingredient_id}", response_model=IngredientEntityResponse)
def update_ingredient(
    restaurant_id: UUID,
    ingredient_id: UUID,
    payload: IngredientUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> IngredientEntityResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return update_ingredient_record(session, restaurant_id, ingredient_id, payload)


@router.patch("/ingredients/{ingredient_id}/stock", response_model=IngredientResponse)
def update_ingredient_stock(
    restaurant_id: UUID,
    ingredient_id: UUID,
    payload: StockUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> IngredientResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    ingredient = session.scalar(
        select(Ingredient).where(
            Ingredient.id == ingredient_id,
            Ingredient.restaurant_id == restaurant_id,
        )
    )
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient was not found.",
        )
    ingredient.current_stock = payload.current_stock
    commit_session(session)
    return IngredientResponse(
        id=ingredient.id,
        name=ingredient.name,
        unit=ingredient.unit,
        unit_cost=ingredient.unit_cost,
        current_stock=ingredient.current_stock,
    )


@router.get("/menu-items", response_model=MenuItemListResponse)
def list_restaurant_menu_items(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    category_id: UUID | None = None,
    uncategorized: bool = False,
    search: str | None = None,
) -> MenuItemListResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    items = list_menu_items(
        session,
        restaurant_id,
        category_id=category_id,
        uncategorized=uncategorized,
        search=search,
    )
    return MenuItemListResponse(items=items)


@router.post("/menu-items", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED)
def create_menu_item(
    restaurant_id: UUID,
    payload: MenuItemCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuItemResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return create_menu_item_record(session, restaurant_id, payload)


@router.get("/menu-items/{menu_item_id}", response_model=MenuItemEntityResponse)
def get_menu_item(
    restaurant_id: UUID,
    menu_item_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuItemEntityResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_menu_item_detail(session, restaurant_id, menu_item_id)


@router.patch("/menu-items/{menu_item_id}", response_model=MenuItemEntityResponse)
def update_menu_item(
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: MenuItemUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> MenuItemEntityResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return update_menu_item_record(session, restaurant_id, menu_item_id, payload)


@router.get("/menu-items/{menu_item_id}/recipe", response_model=RecipeDetailResponse)
def get_menu_item_recipe(
    restaurant_id: UUID,
    menu_item_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RecipeDetailResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return get_menu_item_recipe_detail(session, restaurant_id, menu_item_id)


@router.patch("/menu-items/{menu_item_id}/recipe", response_model=RecipeDetailResponse)
def update_menu_item_recipe(
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: RecipeUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RecipeDetailResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return update_menu_item_recipe_record(session, restaurant_id, menu_item_id, payload)


@router.post(
    "/menu-items/{menu_item_id}/recipe/ingredients",
    response_model=RecipeDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_recipe_ingredient(
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: RecipeIngredientCreate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RecipeDetailResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return add_recipe_ingredient_record(session, restaurant_id, menu_item_id, payload)


@router.patch(
    "/menu-items/{menu_item_id}/recipe/ingredients/{ingredient_id}",
    response_model=RecipeDetailResponse,
)
def update_recipe_ingredient(
    restaurant_id: UUID,
    menu_item_id: UUID,
    ingredient_id: UUID,
    payload: RecipeIngredientUpdate,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RecipeDetailResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return update_recipe_ingredient_record(
        session, restaurant_id, menu_item_id, ingredient_id, payload
    )


@router.delete(
    "/menu-items/{menu_item_id}/recipe/ingredients/{ingredient_id}",
    response_model=RecipeDetailResponse,
)
def delete_recipe_ingredient(
    restaurant_id: UUID,
    menu_item_id: UUID,
    ingredient_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> RecipeDetailResponse:
    require_write_role(require_restaurant_membership(session, current_user.id, restaurant_id))
    return delete_recipe_ingredient_record(session, restaurant_id, menu_item_id, ingredient_id)


@router.get("/menu/profitability", response_model=MenuProfitabilityResponse)
def get_menu_profitability(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    start_date: date,
    end_date: date,
    branch_id: UUID | None = None,
    category_id: UUID | None = None,
    quadrant: str | None = None,
    search: str | None = None,
) -> MenuProfitabilityResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    return calculate_menu_profitability(
        session,
        restaurant_id,
        start_date,
        end_date,
        branch_id=branch_id,
        category_id=category_id,
        quadrant=quadrant,
        search=search,
    )


@router.get("/ingredient-plan", response_model=IngredientPlanResponse)
def get_ingredient_plan(
    restaurant_id: UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
    branch_id: UUID | None = None,
) -> IngredientPlanResponse:
    require_restaurant_membership(session, current_user.id, restaurant_id)
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    run_query = select(ForecastRun).where(ForecastRun.restaurant_id == restaurant_id)
    if branch_id is not None:
        run_query = run_query.where(ForecastRun.branch_id == branch_id)
    else:
        run_query = run_query.where(ForecastRun.branch_id.is_(None))

    run = session.scalar(run_query.order_by(ForecastRun.created_at.desc()).limit(1))
    if run is None or run.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A data-sufficient demand forecast is required before ingredient planning.",
        )
    forecast_points = session.scalars(
        select(ForecastPoint).where(ForecastPoint.forecast_run_id == run.id)
    ).all()
    demand_by_item: dict[str, Decimal] = {}
    for point in forecast_points:
        demand_by_item[point.item_name.casefold()] = (
            demand_by_item.get(point.item_name.casefold(), Decimal("0"))
            + point.expected_quantity
        )

    recipe_rows = session.execute(
        select(
            MenuItem.name,
            RecipeIngredient.quantity,
            Recipe.yield_quantity,
            Ingredient,
        )
        .join(
            RecipeIngredient,
            (RecipeIngredient.menu_item_id == MenuItem.id)
            & (RecipeIngredient.restaurant_id == MenuItem.restaurant_id),
        )
        .outerjoin(
            Recipe,
            (Recipe.menu_item_id == MenuItem.id)
            & (Recipe.restaurant_id == MenuItem.restaurant_id),
        )
        .join(
            Ingredient,
            (Ingredient.id == RecipeIngredient.ingredient_id)
            & (Ingredient.restaurant_id == RecipeIngredient.restaurant_id),
        )
        .where(MenuItem.restaurant_id == restaurant_id)
    ).all()
    requirement_by_ingredient: dict[UUID, tuple[Ingredient, Decimal]] = {}
    menu_items_with_recipe: set[str] = set()
    for item_name, recipe_quantity, yield_quantity, ingredient in recipe_rows:
        forecast_demand = demand_by_item.get(item_name.casefold())
        if forecast_demand is None:
            continue
        menu_items_with_recipe.add(item_name)
        effective_yield = (
            yield_quantity
            if yield_quantity is not None and yield_quantity > 0
            else Decimal("1")
        )
        per_serving_qty = recipe_quantity / effective_yield
        current = requirement_by_ingredient.get(
            ingredient.id, (ingredient, Decimal("0"))
        )[1]
        requirement_by_ingredient[ingredient.id] = (
            ingredient,
            current + forecast_demand * per_serving_qty,
        )

    forecasted_names = set(demand_by_item)
    planned_names = {name.casefold() for name in menu_items_with_recipe}
    unplanned = sorted(forecasted_names - planned_names)
    branch_stock_map: dict[UUID, Decimal] = {}
    if branch_id is not None and requirement_by_ingredient:
        stock_rows = session.scalars(
            select(BranchIngredientStock).where(
                BranchIngredientStock.restaurant_id == restaurant_id,
                BranchIngredientStock.branch_id == branch_id,
                BranchIngredientStock.ingredient_id.in_(list(requirement_by_ingredient.keys())),
            )
        ).all()
        branch_stock_map = {row.ingredient_id: row.current_stock for row in stock_rows}

    items = []
    for ingredient, requirement in requirement_by_ingredient.values():
        requirement = requirement.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        available_stock = (
            branch_stock_map.get(ingredient.id, Decimal("0.0000"))
            if branch_id is not None
            else ingredient.current_stock
        )
        items.append(
            IngredientPlanItem(
                ingredient_id=ingredient.id,
                name=ingredient.name,
                unit=ingredient.unit,
                forecast_requirement=requirement,
                current_stock=available_stock,
                suggested_purchase_quantity=max(
                    requirement - available_stock, Decimal("0")
                ),
            )
        )
    return IngredientPlanResponse(
        forecast_run_id=run.id,
        horizon_days=run.horizon_days,
        items=items,
        menu_items_without_recipe=unplanned,
    )
