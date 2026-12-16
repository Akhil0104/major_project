from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import InputSchema, ListResponse, ResponseSchema, UpdateSchema


class IngredientCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(min_length=1, max_length=32)
    unit_cost: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    current_stock: Decimal = Field(ge=0, max_digits=18, decimal_places=4)

    @field_validator("name", "unit")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be blank.")
        return normalized


class IngredientResponse(BaseModel):
    id: UUID
    name: str
    unit: str
    unit_cost: Decimal
    current_stock: Decimal


class StockUpdate(BaseModel):
    current_stock: Decimal = Field(ge=0, max_digits=18, decimal_places=4)


class RecipeLineInput(InputSchema):
    ingredient_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)


class MenuItemCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    selling_price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    category_id: UUID | None = None
    recipe: list[RecipeLineInput] = Field(default_factory=list, max_length=100)

    @field_validator("recipe")
    @classmethod
    def reject_duplicate_ingredients(
        cls,
        value: list[RecipeLineInput],
    ) -> list[RecipeLineInput]:
        ingredient_ids = [line.ingredient_id for line in value]
        if len(ingredient_ids) != len(set(ingredient_ids)):
            raise ValueError("Each ingredient may appear only once in a recipe.")
        return value

    @field_validator("name")
    @classmethod
    def reject_blank_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("name cannot be blank.")
        return normalized


class MenuItemResponse(BaseModel):
    id: UUID
    restaurant_id: UUID | None = None
    category_id: UUID | None = None
    category_name: str | None = None
    name: str
    selling_price: Decimal
    recipe_line_count: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MenuItemEntityCreate(InputSchema):
    name: str = Field(min_length=1, max_length=160)
    selling_price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    category_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def reject_blank_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("name cannot be blank.")
        return normalized


class IngredientUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)

    @field_validator("name", "unit")
    @classmethod
    def reject_blank_values(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("This value cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "IngredientUpdate":
        for field_name in ("name", "unit", "unit_cost"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class IngredientEntityResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    unit: str
    unit_cost: Decimal
    current_stock: Decimal
    created_at: datetime | None
    updated_at: datetime | None


IngredientListResponse = ListResponse[IngredientEntityResponse]


class MenuItemUpdate(UpdateSchema):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    selling_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=4
    )
    category_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def reject_blank_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("name cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "MenuItemUpdate":
        for field_name in ("name", "selling_price"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class MenuItemEntityResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    category_id: UUID | None
    category_name: str | None = None
    name: str
    selling_price: Decimal
    recipe_line_count: int = 0
    created_at: datetime | None
    updated_at: datetime | None


MenuItemListResponse = ListResponse[MenuItemEntityResponse]


class RecipeCreate(InputSchema):
    menu_item_id: UUID
    yield_quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=18, decimal_places=4)
    yield_unit: str = Field(default="portion", min_length=1, max_length=32)
    instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("yield_unit", "instructions")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized


class RecipeUpdate(UpdateSchema):
    yield_quantity: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=4
    )
    yield_unit: str | None = Field(default=None, min_length=1, max_length=32)
    instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("yield_unit", "instructions")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text values cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "RecipeUpdate":
        for field_name in ("yield_quantity", "yield_unit"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class RecipeResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    menu_item_id: UUID
    yield_quantity: Decimal
    yield_unit: str
    instructions: str | None
    created_at: datetime
    updated_at: datetime | None


RecipeListResponse = ListResponse[RecipeResponse]


class RecipeIngredientCreate(InputSchema):
    ingredient_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)


class RecipeIngredientUpdate(UpdateSchema):
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "RecipeIngredientUpdate":
        if "quantity" in self.model_fields_set and self.quantity is None:
            raise ValueError("quantity cannot be null.")
        return self


class RecipeIngredientResponse(ResponseSchema):
    restaurant_id: UUID
    menu_item_id: UUID
    ingredient_id: UUID
    quantity: Decimal


RecipeIngredientListResponse = ListResponse[RecipeIngredientResponse]


class RecipeIngredientDetailResponse(ResponseSchema):
    restaurant_id: UUID
    menu_item_id: UUID
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    unit_cost: Decimal
    quantity: Decimal
    line_cost: Decimal
    cost_share_ratio: Decimal | None = None


class RecipeDetailResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    menu_item_id: UUID
    menu_item_name: str
    selling_price: Decimal
    yield_quantity: Decimal
    yield_unit: str
    instructions: str | None
    recipe_complete: bool
    total_recipe_cost: Decimal | None = None
    cost_per_serving: Decimal | None = None
    contribution_per_unit: Decimal | None = None
    food_cost_ratio: Decimal | None = None
    food_cost_percentage: Decimal | None = None
    ingredients: list[RecipeIngredientDetailResponse]
    created_at: datetime
    updated_at: datetime | None


class MenuProfitabilityItem(BaseModel):
    menu_item_id: UUID
    name: str
    category_id: UUID | None = None
    category_name: str | None = None
    selling_price: Decimal
    recipe_complete: bool
    yield_quantity: Decimal = Decimal("1.0000")
    yield_unit: str = "portion"
    total_recipe_cost: Decimal | None = None
    ingredient_cost_per_unit: Decimal | None
    contribution_per_unit: Decimal | None
    food_cost_ratio: Decimal | None
    food_cost_percentage: Decimal | None = None
    units_sold: Decimal
    sales_revenue: Decimal
    estimated_ingredient_cost: Decimal | None
    estimated_contribution: Decimal | None
    popularity_share: Decimal | None = None
    menu_engineering_quadrant: str | None = None
    profitability_rank: int | None = None


class MenuProfitabilityResponse(BaseModel):
    restaurant_id: UUID
    branch_id: UUID | None = None
    start_date: date
    end_date: date
    cost_basis: str
    average_contribution_per_unit: Decimal | None = None
    popularity_threshold_units: Decimal | None = None
    total_units_sold: Decimal = Decimal("0")
    total_sales_revenue: Decimal = Decimal("0")
    quadrant_counts: dict[str, int] = Field(default_factory=dict)
    items: list[MenuProfitabilityItem]


class IngredientPlanItem(BaseModel):
    ingredient_id: UUID
    name: str
    unit: str
    forecast_requirement: Decimal
    current_stock: Decimal
    suggested_purchase_quantity: Decimal


class IngredientPlanResponse(BaseModel):
    forecast_run_id: UUID
    horizon_days: int
    items: list[IngredientPlanItem]
    menu_items_without_recipe: list[str]
