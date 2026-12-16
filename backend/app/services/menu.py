from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Ingredient,
    MenuCategory,
    MenuItem,
    Recipe,
    RecipeIngredient,
    SaleLine,
)
from app.db.session import commit_session
from app.schemas.menu import (
    IngredientEntityResponse,
    IngredientUpdate,
    MenuItemCreate,
    MenuItemEntityResponse,
    MenuItemResponse,
    MenuItemUpdate,
    MenuProfitabilityItem,
    MenuProfitabilityResponse,
    RecipeDetailResponse,
    RecipeIngredientCreate,
    RecipeIngredientDetailResponse,
    RecipeIngredientUpdate,
    RecipeUpdate,
)
from app.services.branches import get_restaurant_branch_or_404

MONEY_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _quantize_pct(value: Decimal) -> Decimal:
    return value.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)


def _validate_restaurant_category(
    session: Session,
    restaurant_id: UUID,
    category_id: UUID,
    require_active: bool = True,
) -> MenuCategory:
    category = session.scalar(
        select(MenuCategory).where(
            MenuCategory.id == category_id,
            MenuCategory.restaurant_id == restaurant_id,
        )
    )
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Menu category was not found in this restaurant.",
        )
    if require_active and not category.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Selected menu category is inactive.",
        )
    return category


def _serialize_menu_item_entity(
    session: Session,
    item: MenuItem,
    category_name: str | None,
    recipe_line_count: int,
) -> MenuItemEntityResponse:
    return MenuItemEntityResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        category_id=item.category_id,
        category_name=category_name,
        name=item.name,
        selling_price=item.selling_price,
        recipe_line_count=recipe_line_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _load_menu_item_metadata(
    session: Session,
    restaurant_id: UUID,
    menu_item_ids: list[UUID],
) -> tuple[dict[UUID, str], dict[UUID, int]]:
    if not menu_item_ids:
        return {}, {}

    recipe_counts = {
        menu_item_id: count
        for menu_item_id, count in session.execute(
            select(RecipeIngredient.menu_item_id, func.count(RecipeIngredient.ingredient_id))
            .where(
                RecipeIngredient.restaurant_id == restaurant_id,
                RecipeIngredient.menu_item_id.in_(menu_item_ids),
            )
            .group_by(RecipeIngredient.menu_item_id)
        ).all()
    }
    return recipe_counts, {}


def list_menu_items(
    session: Session,
    restaurant_id: UUID,
    category_id: UUID | None = None,
    uncategorized: bool = False,
    search: str | None = None,
) -> list[MenuItemEntityResponse]:
    statement = (
        select(MenuItem, MenuCategory.name)
        .outerjoin(
            MenuCategory,
            (MenuCategory.id == MenuItem.category_id)
            & (MenuCategory.restaurant_id == MenuItem.restaurant_id),
        )
        .where(MenuItem.restaurant_id == restaurant_id)
    )
    if uncategorized:
        statement = statement.where(MenuItem.category_id.is_(None))
    elif category_id is not None:
        statement = statement.where(MenuItem.category_id == category_id)

    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            func.lower(MenuItem.name).contains(normalized_search, autoescape=True)
        )

    statement = statement.order_by(func.lower(MenuItem.name).asc())
    rows = session.execute(statement).all()
    item_ids = [item.id for item, _ in rows]
    recipe_counts, _ = _load_menu_item_metadata(session, restaurant_id, item_ids)

    return [
        _serialize_menu_item_entity(
            session,
            item,
            category_name,
            recipe_counts.get(item.id, 0),
        )
        for item, category_name in rows
    ]


def get_menu_item_or_404(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
) -> tuple[MenuItem, str | None, int]:
    row = session.execute(
        select(MenuItem, MenuCategory.name)
        .outerjoin(
            MenuCategory,
            (MenuCategory.id == MenuItem.category_id)
            & (MenuCategory.restaurant_id == MenuItem.restaurant_id),
        )
        .where(
            MenuItem.id == menu_item_id,
            MenuItem.restaurant_id == restaurant_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu item was not found.",
        )
    item, category_name = row
    recipe_line_count = (
        session.scalar(
            select(func.count(RecipeIngredient.ingredient_id)).where(
                RecipeIngredient.restaurant_id == restaurant_id,
                RecipeIngredient.menu_item_id == item.id,
            )
        )
        or 0
    )
    return item, category_name, recipe_line_count


def get_menu_item_detail(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
) -> MenuItemEntityResponse:
    item, category_name, recipe_line_count = get_menu_item_or_404(
        session, restaurant_id, menu_item_id
    )
    return _serialize_menu_item_entity(session, item, category_name, recipe_line_count)


def create_menu_item_record(
    session: Session,
    restaurant_id: UUID,
    payload: MenuItemCreate,
) -> MenuItemResponse:
    duplicate = session.scalar(
        select(MenuItem.id).where(
            MenuItem.restaurant_id == restaurant_id,
            func.lower(MenuItem.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu item with this name already exists.",
        )

    category_name: str | None = None
    if payload.category_id is not None:
        category = _validate_restaurant_category(session, restaurant_id, payload.category_id)
        category_name = category.name

    ingredient_ids = {line.ingredient_id for line in payload.recipe}
    ingredients = (
        session.scalars(
            select(Ingredient).where(
                Ingredient.restaurant_id == restaurant_id,
                Ingredient.id.in_(ingredient_ids),
            )
        ).all()
        if ingredient_ids
        else []
    )
    if len(ingredients) != len(ingredient_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Every recipe ingredient must belong to this restaurant.",
        )

    item = MenuItem(
        restaurant_id=restaurant_id,
        category_id=payload.category_id,
        name=payload.name,
        selling_price=payload.selling_price,
    )
    session.add(item)
    session.flush()
    session.add(Recipe(restaurant_id=restaurant_id, menu_item_id=item.id))
    session.flush()
    if payload.recipe:
        session.add_all(
            [
                RecipeIngredient(
                    restaurant_id=restaurant_id,
                    menu_item_id=item.id,
                    ingredient_id=line.ingredient_id,
                    quantity=line.quantity,
                )
                for line in payload.recipe
            ]
        )
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu item with this name already exists.",
        ) from None
    session.refresh(item)
    return MenuItemResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        category_id=item.category_id,
        category_name=category_name,
        name=item.name,
        selling_price=item.selling_price,
        recipe_line_count=len(payload.recipe),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def update_menu_item_record(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: MenuItemUpdate,
) -> MenuItemEntityResponse:
    item, category_name, recipe_line_count = get_menu_item_or_404(
        session, restaurant_id, menu_item_id
    )

    if "name" in payload.model_fields_set and payload.name is not None:
        duplicate = session.scalar(
            select(MenuItem.id).where(
                MenuItem.restaurant_id == restaurant_id,
                MenuItem.id != menu_item_id,
                func.lower(MenuItem.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A menu item with this name already exists.",
            )
        item.name = payload.name

    if "selling_price" in payload.model_fields_set and payload.selling_price is not None:
        item.selling_price = payload.selling_price

    if "category_id" in payload.model_fields_set:
        if payload.category_id is None:
            item.category_id = None
            category_name = None
        elif payload.category_id != item.category_id:
            category = _validate_restaurant_category(
                session, restaurant_id, payload.category_id, require_active=True
            )
            item.category_id = category.id
            category_name = category.name

    item.updated_at = datetime.now(UTC)

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A menu item with this name already exists.",
        ) from None
    session.refresh(item)
    return _serialize_menu_item_entity(session, item, category_name, recipe_line_count)


def update_ingredient_record(
    session: Session,
    restaurant_id: UUID,
    ingredient_id: UUID,
    payload: IngredientUpdate,
) -> IngredientEntityResponse:
    """Update editable fields (name, unit, unit_cost) on an authorized restaurant ingredient."""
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

    if "name" in payload.model_fields_set and payload.name is not None:
        duplicate = session.scalar(
            select(Ingredient.id).where(
                Ingredient.restaurant_id == restaurant_id,
                Ingredient.id != ingredient_id,
                func.lower(Ingredient.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An ingredient with this name already exists.",
            )
        ingredient.name = payload.name

    if "unit" in payload.model_fields_set and payload.unit is not None:
        ingredient.unit = payload.unit

    if "unit_cost" in payload.model_fields_set and payload.unit_cost is not None:
        ingredient.unit_cost = payload.unit_cost

    ingredient.updated_at = datetime.now(UTC)

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ingredient with this name already exists.",
        ) from None
    session.refresh(ingredient)
    return IngredientEntityResponse.model_validate(ingredient)


def compute_recipe_cost_summary(
    selling_price: Decimal,
    yield_quantity: Decimal,
    line_rows: list[tuple[RecipeIngredient, Ingredient]],
) -> tuple[
    Decimal | None,
    Decimal | None,
    Decimal | None,
    Decimal | None,
    Decimal | None,
]:
    """Compute deterministic recipe total cost, cost per serving, contribution,
    and food cost metrics."""
    if not line_rows:
        return None, None, None, None, None

    total_recipe_cost = _quantize_money(
        sum(
            (line.quantity * ingredient.unit_cost for line, ingredient in line_rows),
            Decimal("0"),
        )
    )
    effective_yield = yield_quantity if yield_quantity > 0 else Decimal("1")
    cost_per_serving = _quantize_money(total_recipe_cost / effective_yield)
    contribution_per_unit = _quantize_money(selling_price - cost_per_serving)
    if selling_price > 0:
        food_cost_ratio = _quantize_money(cost_per_serving / selling_price)
        food_cost_percentage = _quantize_pct((cost_per_serving / selling_price) * Decimal("100"))
    else:
        food_cost_ratio = None
        food_cost_percentage = None
    return (
        total_recipe_cost,
        cost_per_serving,
        contribution_per_unit,
        food_cost_ratio,
        food_cost_percentage,
    )


def _get_or_create_recipe_for_menu_item(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
) -> tuple[MenuItem, Recipe]:
    item = session.scalar(
        select(MenuItem).where(
            MenuItem.id == menu_item_id,
            MenuItem.restaurant_id == restaurant_id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu item was not found.",
        )
    recipe = session.scalar(
        select(Recipe).where(
            Recipe.restaurant_id == restaurant_id,
            Recipe.menu_item_id == menu_item_id,
        )
    )
    if recipe is None:
        recipe = Recipe(restaurant_id=restaurant_id, menu_item_id=menu_item_id)
        session.add(recipe)
        commit_session(session)
        session.refresh(recipe)
    return item, recipe


def _build_recipe_detail_response(
    session: Session,
    item: MenuItem,
    recipe: Recipe,
) -> RecipeDetailResponse:
    line_rows = list(
        session.execute(
            select(RecipeIngredient, Ingredient)
            .join(
                Ingredient,
                (Ingredient.id == RecipeIngredient.ingredient_id)
                & (Ingredient.restaurant_id == RecipeIngredient.restaurant_id),
            )
            .where(
                RecipeIngredient.restaurant_id == item.restaurant_id,
                RecipeIngredient.menu_item_id == item.id,
            )
            .order_by(func.lower(Ingredient.name).asc())
        ).all()
    )
    line_tuples = [(line, ingredient) for line, ingredient in line_rows]
    (
        total_recipe_cost,
        cost_per_serving,
        contribution_per_unit,
        food_cost_ratio,
        food_cost_percentage,
    ) = compute_recipe_cost_summary(item.selling_price, recipe.yield_quantity, line_tuples)

    ingredients_detail: list[RecipeIngredientDetailResponse] = []
    for line, ingredient in line_tuples:
        line_cost = _quantize_money(line.quantity * ingredient.unit_cost)
        cost_share_ratio = (
            _quantize_money(line_cost / total_recipe_cost)
            if total_recipe_cost is not None and total_recipe_cost > 0
            else None
        )
        ingredients_detail.append(
            RecipeIngredientDetailResponse(
                restaurant_id=line.restaurant_id,
                menu_item_id=line.menu_item_id,
                ingredient_id=line.ingredient_id,
                ingredient_name=ingredient.name,
                unit=ingredient.unit,
                unit_cost=ingredient.unit_cost,
                quantity=line.quantity,
                line_cost=line_cost,
                cost_share_ratio=cost_share_ratio,
            )
        )

    return RecipeDetailResponse(
        id=recipe.id,
        restaurant_id=recipe.restaurant_id,
        menu_item_id=recipe.menu_item_id,
        menu_item_name=item.name,
        selling_price=item.selling_price,
        yield_quantity=recipe.yield_quantity,
        yield_unit=recipe.yield_unit,
        instructions=recipe.instructions,
        recipe_complete=bool(ingredients_detail),
        total_recipe_cost=total_recipe_cost,
        cost_per_serving=cost_per_serving,
        contribution_per_unit=contribution_per_unit,
        food_cost_ratio=food_cost_ratio,
        food_cost_percentage=food_cost_percentage,
        ingredients=ingredients_detail,
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
    )


def get_menu_item_recipe_detail(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
) -> RecipeDetailResponse:
    """Return recipe header, ingredient lines, and deterministic recipe costing for a menu item."""
    item, recipe = _get_or_create_recipe_for_menu_item(session, restaurant_id, menu_item_id)
    return _build_recipe_detail_response(session, item, recipe)


def update_menu_item_recipe_record(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: RecipeUpdate,
) -> RecipeDetailResponse:
    """Update yield and instruction metadata for a menu item's recipe."""
    item, recipe = _get_or_create_recipe_for_menu_item(session, restaurant_id, menu_item_id)

    if "yield_quantity" in payload.model_fields_set and payload.yield_quantity is not None:
        recipe.yield_quantity = payload.yield_quantity
    if "yield_unit" in payload.model_fields_set and payload.yield_unit is not None:
        recipe.yield_unit = payload.yield_unit
    if "instructions" in payload.model_fields_set:
        recipe.instructions = payload.instructions

    recipe.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(recipe)
    return _build_recipe_detail_response(session, item, recipe)


def add_recipe_ingredient_record(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
    payload: RecipeIngredientCreate,
) -> RecipeDetailResponse:
    """Link an existing same-restaurant ingredient and quantity to a menu item's recipe."""
    item, recipe = _get_or_create_recipe_for_menu_item(session, restaurant_id, menu_item_id)

    ingredient = session.scalar(
        select(Ingredient).where(
            Ingredient.id == payload.ingredient_id,
            Ingredient.restaurant_id == restaurant_id,
        )
    )
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Every recipe ingredient must belong to this restaurant.",
        )

    existing = session.scalar(
        select(RecipeIngredient).where(
            RecipeIngredient.restaurant_id == restaurant_id,
            RecipeIngredient.menu_item_id == menu_item_id,
            RecipeIngredient.ingredient_id == payload.ingredient_id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ingredient is already in the recipe.",
        )

    session.add(
        RecipeIngredient(
            restaurant_id=restaurant_id,
            menu_item_id=menu_item_id,
            ingredient_id=payload.ingredient_id,
            quantity=payload.quantity,
        )
    )
    recipe.updated_at = datetime.now(UTC)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This ingredient is already in the recipe.",
        ) from None
    session.refresh(recipe)
    return _build_recipe_detail_response(session, item, recipe)


def update_recipe_ingredient_record(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
    ingredient_id: UUID,
    payload: RecipeIngredientUpdate,
) -> RecipeDetailResponse:
    """Update the quantity of an existing ingredient line in a menu item's recipe."""
    item, recipe = _get_or_create_recipe_for_menu_item(session, restaurant_id, menu_item_id)
    line = session.scalar(
        select(RecipeIngredient).where(
            RecipeIngredient.restaurant_id == restaurant_id,
            RecipeIngredient.menu_item_id == menu_item_id,
            RecipeIngredient.ingredient_id == ingredient_id,
        )
    )
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recipe ingredient was not found.",
        )
    if "quantity" in payload.model_fields_set and payload.quantity is not None:
        line.quantity = payload.quantity
    recipe.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(recipe)
    return _build_recipe_detail_response(session, item, recipe)


def delete_recipe_ingredient_record(
    session: Session,
    restaurant_id: UUID,
    menu_item_id: UUID,
    ingredient_id: UUID,
) -> RecipeDetailResponse:
    """Remove an ingredient line from a menu item's recipe and return updated recipe costs."""
    item, recipe = _get_or_create_recipe_for_menu_item(session, restaurant_id, menu_item_id)
    line = session.scalar(
        select(RecipeIngredient).where(
            RecipeIngredient.restaurant_id == restaurant_id,
            RecipeIngredient.menu_item_id == menu_item_id,
            RecipeIngredient.ingredient_id == ingredient_id,
        )
    )
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recipe ingredient was not found.",
        )
    session.delete(line)
    recipe.updated_at = datetime.now(UTC)
    commit_session(session)
    session.refresh(recipe)
    return _build_recipe_detail_response(session, item, recipe)


VALID_QUADRANTS = {"star", "plowhorse", "puzzle", "dog", "uncosted", "unclassified"}


def _classify_menu_engineering_quadrant(
    *,
    contribution_per_unit: Decimal,
    units_sold: Decimal,
    average_contribution: Decimal,
    popularity_threshold: Decimal,
) -> str:
    high_profit = contribution_per_unit >= average_contribution
    high_popularity = units_sold >= popularity_threshold
    if high_profit and high_popularity:
        return "star"
    if not high_profit and high_popularity:
        return "plowhorse"
    if high_profit and not high_popularity:
        return "puzzle"
    return "dog"


def calculate_menu_profitability(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
    category_id: UUID | None = None,
    quadrant: str | None = None,
    search: str | None = None,
) -> MenuProfitabilityResponse:
    """Calculate deterministic yield-aware menu item profitability and
    Menu Engineering classification."""
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    normalized_quadrant = quadrant.strip().lower() if quadrant else None
    if normalized_quadrant and normalized_quadrant not in VALID_QUADRANTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid menu engineering quadrant filter.",
        )

    menu_rows = session.execute(
        select(MenuItem, MenuCategory.name, Recipe)
        .outerjoin(
            MenuCategory,
            (MenuCategory.id == MenuItem.category_id)
            & (MenuCategory.restaurant_id == MenuItem.restaurant_id),
        )
        .outerjoin(
            Recipe,
            (Recipe.menu_item_id == MenuItem.id)
            & (Recipe.restaurant_id == MenuItem.restaurant_id),
        )
        .where(MenuItem.restaurant_id == restaurant_id)
        .order_by(func.lower(MenuItem.name).asc())
    ).all()

    sale_conditions = [
        SaleLine.restaurant_id == restaurant_id,
        SaleLine.business_date >= start_date,
        SaleLine.business_date <= end_date,
    ]
    if branch_id is not None:
        sale_conditions.append(SaleLine.branch_id == branch_id)

    sales = session.execute(
        select(
            func.lower(SaleLine.item_name),
            func.sum(SaleLine.quantity),
            func.sum(SaleLine.total_amount),
        )
        .where(*sale_conditions)
        .group_by(func.lower(SaleLine.item_name))
    ).all()
    sales_by_name = {name: (quantity, revenue) for name, quantity, revenue in sales}

    recipe_rows_by_item: dict[UUID, list[tuple[RecipeIngredient, Ingredient]]] = defaultdict(list)
    for line, ingredient in session.execute(
        select(RecipeIngredient, Ingredient)
        .join(
            Ingredient,
            (Ingredient.id == RecipeIngredient.ingredient_id)
            & (Ingredient.restaurant_id == RecipeIngredient.restaurant_id),
        )
        .where(RecipeIngredient.restaurant_id == restaurant_id)
    ).all():
        recipe_rows_by_item[line.menu_item_id].append((line, ingredient))

    items: list[MenuProfitabilityItem] = []
    for menu_item, category_name, recipe in menu_rows:
        yield_quantity = recipe.yield_quantity if recipe is not None else Decimal("1.0000")
        yield_unit = recipe.yield_unit if recipe is not None else "portion"
        line_rows = recipe_rows_by_item.get(menu_item.id, [])
        sales_quantity, sales_revenue = sales_by_name.get(
            menu_item.name.casefold(), (Decimal("0"), Decimal("0"))
        )

        (
            total_recipe_cost,
            cost_per_serving,
            contribution_per_unit,
            food_cost_ratio,
            food_cost_percentage,
        ) = compute_recipe_cost_summary(menu_item.selling_price, yield_quantity, line_rows)

        if cost_per_serving is None:
            items.append(
                MenuProfitabilityItem(
                    menu_item_id=menu_item.id,
                    name=menu_item.name,
                    category_id=menu_item.category_id,
                    category_name=category_name,
                    selling_price=menu_item.selling_price,
                    recipe_complete=False,
                    yield_quantity=yield_quantity,
                    yield_unit=yield_unit,
                    total_recipe_cost=None,
                    ingredient_cost_per_unit=None,
                    contribution_per_unit=None,
                    food_cost_ratio=None,
                    food_cost_percentage=None,
                    units_sold=sales_quantity,
                    sales_revenue=sales_revenue,
                    estimated_ingredient_cost=None,
                    estimated_contribution=None,
                    menu_engineering_quadrant="uncosted",
                )
            )
            continue

        estimated_ingredient_cost = _quantize_money(cost_per_serving * sales_quantity)
        items.append(
            MenuProfitabilityItem(
                menu_item_id=menu_item.id,
                name=menu_item.name,
                category_id=menu_item.category_id,
                category_name=category_name,
                selling_price=menu_item.selling_price,
                recipe_complete=True,
                yield_quantity=yield_quantity,
                yield_unit=yield_unit,
                total_recipe_cost=total_recipe_cost,
                ingredient_cost_per_unit=cost_per_serving,
                contribution_per_unit=contribution_per_unit,
                food_cost_ratio=food_cost_ratio,
                food_cost_percentage=food_cost_percentage,
                units_sold=sales_quantity,
                sales_revenue=sales_revenue,
                estimated_ingredient_cost=estimated_ingredient_cost,
                estimated_contribution=_quantize_money(sales_revenue - estimated_ingredient_cost),
            )
        )

    total_units_sold = sum((item.units_sold for item in items), Decimal("0"))
    total_sales_revenue = _quantize_money(sum((item.sales_revenue for item in items), Decimal("0")))
    costed_items = [item for item in items if item.recipe_complete]
    costed_units_sold = sum((item.units_sold for item in costed_items), Decimal("0"))

    average_contribution: Decimal | None = None
    popularity_threshold: Decimal | None = None

    if costed_items:
        if costed_units_sold > 0:
            total_weighted_contribution = sum(
                (
                    (item.contribution_per_unit or Decimal("0")) * item.units_sold
                    for item in costed_items
                ),
                Decimal("0"),
            )
            average_contribution = _quantize_money(total_weighted_contribution / costed_units_sold)
            popularity_threshold = _quantize_money(
                (costed_units_sold / Decimal(len(costed_items))) * Decimal("0.70")
            )
            for item in costed_items:
                item.menu_engineering_quadrant = _classify_menu_engineering_quadrant(
                    contribution_per_unit=item.contribution_per_unit or Decimal("0"),
                    units_sold=item.units_sold,
                    average_contribution=average_contribution,
                    popularity_threshold=popularity_threshold,
                )
        else:
            total_simple_contribution = sum(
                (item.contribution_per_unit or Decimal("0") for item in costed_items),
                Decimal("0"),
            )
            average_contribution = _quantize_money(
                total_simple_contribution / Decimal(len(costed_items))
            )
            for item in costed_items:
                item.menu_engineering_quadrant = "unclassified"

        ranked_costed = sorted(
            costed_items,
            key=lambda entry: (
                -(entry.estimated_contribution or Decimal("0")),
                -(entry.contribution_per_unit or Decimal("0")),
                entry.name.casefold(),
            ),
        )
        for rank_index, ranked_item in enumerate(ranked_costed, start=1):
            ranked_item.profitability_rank = rank_index

    if total_units_sold > 0:
        for item in items:
            item.popularity_share = _quantize_money(item.units_sold / total_units_sold)

    quadrant_counts: dict[str, int] = {
        "star": 0,
        "plowhorse": 0,
        "puzzle": 0,
        "dog": 0,
        "uncosted": 0,
        "unclassified": 0,
    }
    for item in items:
        key = item.menu_engineering_quadrant or "unclassified"
        quadrant_counts[key] = quadrant_counts.get(key, 0) + 1

    filtered_items = items
    if category_id is not None:
        filtered_items = [item for item in filtered_items if item.category_id == category_id]
    if normalized_quadrant:
        filtered_items = [
            item
            for item in filtered_items
            if item.menu_engineering_quadrant == normalized_quadrant
        ]
    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        filtered_items = [
            item
            for item in filtered_items
            if normalized_search in item.name.lower()
            or (item.category_name is not None and normalized_search in item.category_name.lower())
        ]

    return MenuProfitabilityResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        cost_basis="Current ingredient unit costs; historical cost changes are not tracked yet.",
        average_contribution_per_unit=average_contribution,
        popularity_threshold_units=popularity_threshold,
        total_units_sold=total_units_sold,
        total_sales_revenue=total_sales_revenue,
        quadrant_counts=quadrant_counts,
        items=filtered_items,
    )
