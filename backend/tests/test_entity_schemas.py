from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.auth import UserCreate, UserEntityResponse
from app.schemas.common import ListResponse
from app.schemas.expenses import ExpenseCreate
from app.schemas.inventory import InventoryTransactionCreate
from app.schemas.menu import (
    IngredientUpdate,
    MenuItemCreate,
    MenuItemEntityCreate,
    MenuItemUpdate,
    RecipeIngredientCreate,
    RecipeIngredientUpdate,
    RecipeUpdate,
)
from app.schemas.orders import CustomerUpdate, OrderItemCreate, OrderItemUpdate
from app.schemas.procurement import PurchaseOrderItemCreate
from app.schemas.restaurants import RestaurantCreate, RestaurantUpdate
from app.schemas.sales import SaleEntry
from app.schemas.tenancy import (
    BranchCreate,
    BranchResponse,
    MenuCategoryCreate,
    MenuCategoryUpdate,
)
from app.schemas.waste import WasteRecordCreate


def test_user_create_rejects_protected_fields_and_response_hides_password_hash() -> None:
    with pytest.raises(ValidationError):
        UserCreate(
            email="owner@example.com",
            password="long-enough-password",
            password_hash="not-client-controlled",
        )

    user = UserEntityResponse.model_validate(
        SimpleNamespace(
            id=uuid4(),
            email="owner@example.com",
            password_hash="never-serialize-this",
            created_at=datetime.now(UTC),
            updated_at=None,
        )
    )

    assert "password_hash" not in user.model_dump()


def test_tenant_owned_create_schema_rejects_client_restaurant_id() -> None:
    with pytest.raises(ValidationError):
        BranchCreate(name="Main", restaurant_id=uuid4())
    with pytest.raises(ValidationError):
        BranchCreate(name="Main", timezone="Not/AZone")


def test_restaurant_schema_validates_iana_timezone_and_nonempty_updates() -> None:
    RestaurantCreate(name="BizMind", timezone="UTC", currency="USD")

    with pytest.raises(ValidationError):
        RestaurantCreate(name="BizMind", timezone="Not/AZone", currency="USD")
    with pytest.raises(ValidationError):
        RestaurantUpdate()


@pytest.mark.parametrize(
    "schema, payload",
    [
        (MenuItemEntityCreate, {"name": "Soup", "selling_price": "-1"}),
        (RecipeIngredientCreate, {"ingredient_id": uuid4(), "quantity": "0"}),
        (OrderItemCreate, {"menu_item_id": uuid4(), "quantity": "-2"}),
        (
            PurchaseOrderItemCreate,
            {"ingredient_id": uuid4(), "quantity_ordered": "1", "unit_cost": "-0.01"},
        ),
        (
            ExpenseCreate,
            {"category": "Rent", "amount": "0", "expense_date": "2025-01-01"},
        ),
    ],
)
def test_entity_schemas_reject_invalid_prices_and_quantities(schema, payload) -> None:
    with pytest.raises(ValidationError):
        schema.model_validate(payload)


def test_inventory_create_allows_only_nonzero_manual_adjustments() -> None:
    base = {"branch_id": uuid4(), "ingredient_id": uuid4(), "quantity_delta": "2"}
    adjustment = InventoryTransactionCreate.model_validate(base)
    assert adjustment.movement_type == "adjustment"

    with pytest.raises(ValidationError):
        InventoryTransactionCreate.model_validate({**base, "quantity_delta": "0"})
    with pytest.raises(ValidationError):
        InventoryTransactionCreate.model_validate(
            {**base, "movement_type": "sale_deduction"}
        )


def test_waste_schema_requires_positive_quantity() -> None:
    with pytest.raises(ValidationError):
        WasteRecordCreate(
            business_date="2025-01-01",
            item_name="Rice",
            quantity=Decimal("0"),
            unit="kg",
            reason="spoilage",
        )


def test_response_schema_serializes_orm_attributes_and_list_payloads() -> None:
    response = BranchResponse.model_validate(
        SimpleNamespace(
            id=uuid4(),
            restaurant_id=uuid4(),
            name="Main",
            timezone="UTC",
            address=None,
            phone=None,
            is_active=True,
            created_at=datetime.now(UTC),
            updated_at=None,
        )
    )
    listing = ListResponse[BranchResponse].model_validate({"items": [response]})

    assert listing.model_dump(mode="json")["items"][0]["name"] == "Main"


def test_menu_category_schemas_reject_explicit_nulls_invalid_order_and_extra_fields() -> None:
    created = MenuCategoryCreate(name="Starters", display_order=2)
    assert created.display_order == 2

    with pytest.raises(ValidationError):
        MenuCategoryCreate(name="Starters", display_order=-1)
    with pytest.raises(ValidationError):
        MenuCategoryCreate(name="Starters", restaurant_id=uuid4())

    partial = MenuCategoryUpdate(display_order=3)
    assert partial.model_fields_set == {"display_order"}

    clear_desc = MenuCategoryUpdate(description=None)
    assert clear_desc.description is None

    for bad_payload in (
        {},
        {"name": None},
        {"display_order": None},
        {"is_active": None},
        {"display_order": -1},
        {"unknown": "value"},
    ):
        with pytest.raises(ValidationError):
            MenuCategoryUpdate.model_validate(bad_payload)


def test_menu_item_schemas_reject_explicit_nulls_invalid_prices_and_extra_fields() -> None:
    cat_id = uuid4()
    created = MenuItemCreate(name="Pasta", selling_price=Decimal("12.50"), category_id=cat_id)
    assert created.category_id == cat_id

    partial = MenuItemUpdate(selling_price=Decimal("14.00"))
    assert partial.model_fields_set == {"selling_price"}

    uncategorize = MenuItemUpdate(category_id=None)
    assert uncategorize.category_id is None

    for bad_payload in (
        {},
        {"name": None},
        {"selling_price": None},
        {"name": "   "},
        {"selling_price": "-0.01"},
        {"extra": "bad"},
    ):
        with pytest.raises(ValidationError):
            MenuItemUpdate.model_validate(bad_payload)


def test_recipe_and_ingredient_update_schemas_reject_explicit_nulls_and_invalid_values() -> None:
    partial_ing = IngredientUpdate(unit_cost=Decimal("4.50"))
    assert partial_ing.model_fields_set == {"unit_cost"}

    partial_recipe = RecipeUpdate(yield_quantity=Decimal("4"))
    assert partial_recipe.model_fields_set == {"yield_quantity"}

    cleared_instructions = RecipeUpdate(instructions=None)
    assert cleared_instructions.instructions is None

    partial_line = RecipeIngredientUpdate(quantity=Decimal("0.75"))
    assert partial_line.model_fields_set == {"quantity"}

    for bad_ing in (
        {},
        {"name": None},
        {"unit": None},
        {"unit_cost": None},
        {"name": "   "},
        {"unit": " "},
        {"unit_cost": "-1"},
        {"current_stock": "5"},
    ):
        with pytest.raises(ValidationError):
            IngredientUpdate.model_validate(bad_ing)

    for bad_recipe in (
        {},
        {"yield_quantity": None},
        {"yield_unit": None},
        {"yield_quantity": "0"},
        {"yield_unit": "   "},
        {"instructions": "   "},
        {"menu_item_id": str(uuid4())},
    ):
        with pytest.raises(ValidationError):
            RecipeUpdate.model_validate(bad_recipe)

    for bad_line in (
        {},
        {"quantity": None},
        {"quantity": "0"},
        {"quantity": "-0.5"},
        {"ingredient_id": str(uuid4())},
    ):
        with pytest.raises(ValidationError):
            RecipeIngredientUpdate.model_validate(bad_line)


def test_order_and_sales_schemas_reject_explicit_nulls_and_extra_fields() -> None:
    SaleEntry(
        business_date="2026-01-01",
        item_name="Coffee",
        quantity=Decimal("2"),
        unit_price=Decimal("3.50"),
    )
    with pytest.raises(ValidationError):
        SaleEntry(
            business_date="2026-01-01",
            item_name="Coffee",
            quantity=Decimal("2"),
            unit_price=Decimal("3.50"),
            restaurant_id=uuid4(),
        )

    for bad_customer in ({}, {"name": None}, {"name": "   "}, {"restaurant_id": str(uuid4())}):
        with pytest.raises(ValidationError):
            CustomerUpdate.model_validate(bad_customer)

    for bad_order_item in (
        {},
        {"quantity": None},
        {"discount_amount": None},
        {"tax_amount": None},
        {"quantity": "0"},
        {"unit_price": "1"},
    ):
        with pytest.raises(ValidationError):
            OrderItemUpdate.model_validate(bad_order_item)
