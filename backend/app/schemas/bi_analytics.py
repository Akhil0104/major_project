from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class BiKpiSummary(BaseModel):
    currency: str
    total_revenue: Decimal
    total_orders: int
    average_order_value: Decimal | None
    units_sold: Decimal
    cogs: Decimal | None = None
    gross_profit: Decimal | None
    gross_profit_margin: Decimal | None = None
    food_cost_percentage: Decimal | None = None
    food_cost_status: Literal["healthy", "warning", "high", "unavailable"] = "unavailable"
    inventory_value: Decimal | None
    total_waste_cost: Decimal = Decimal("0")
    waste_percentage: Decimal | None
    forecasted_revenue: Decimal | None
    total_customers: int = 0
    total_products: int = 0
    total_expenses: Decimal = Decimal("0")
    net_profit: Decimal = Decimal("0")
    profit_margin: Decimal | None = None
    sales_growth_pct: Decimal | None = None
    customer_growth_pct: Decimal | None = None


class BiTrendPoint(BaseModel):
    label: str
    value: Decimal


class BiOrderTrendPoint(BaseModel):
    label: str
    order_count: int


class BiCategoryPoint(BaseModel):
    category: str
    revenue: Decimal
    quantity: Decimal
    cogs: Decimal | None = None
    gross_profit: Decimal | None = None
    food_cost_percentage: Decimal | None = None


class BiTopItemPoint(BaseModel):
    item_name: str
    quantity: Decimal
    revenue: Decimal


class BiPaymentPoint(BaseModel):
    method: str
    count: int
    amount: Decimal


class BiPaymentStatusPoint(BaseModel):
    status: str
    count: int
    amount: Decimal


class BiProfitLossPoint(BaseModel):
    label: str
    revenue: Decimal
    expenses: Decimal
    net_profit: Decimal


class BiCustomerGrowthPoint(BaseModel):
    label: str
    new_customers: int
    ordering_customers: int


class BiBranchPoint(BaseModel):
    branch_id: UUID
    branch_name: str
    revenue: Decimal
    order_count: int


class BiForecastPoint(BaseModel):
    target_date: date
    actual_revenue: Decimal | None
    predicted_revenue: Decimal | None
    lower_bound: Decimal | None
    upper_bound: Decimal | None


class BiInventoryStatusPoint(BaseModel):
    status: str
    count: int


class BiIngredientConsumptionPoint(BaseModel):
    ingredient_name: str
    consumed_quantity: Decimal
    wasted_quantity: Decimal
    unit: str


class BiWasteTrendPoint(BaseModel):
    label: str
    wasted_quantity: Decimal
    waste_cost: Decimal


class BiWasteCategoryPoint(BaseModel):
    category: str
    wasted_quantity: Decimal
    waste_cost: Decimal


class BiMenuEngineeringPoint(BaseModel):
    item_name: str
    category: str | None
    popularity: Decimal
    contribution_margin: Decimal
    revenue: Decimal
    quantity: Decimal
    quadrant: Literal["Star", "Plowhorse", "Puzzle", "Dog"]


class BiPeakHourPoint(BaseModel):
    weekday: int
    weekday_label: str
    hour: int
    order_count: int
    revenue: Decimal


class BiAnomalyPoint(BaseModel):
    id: UUID
    anomaly_type: str
    metric_name: str
    observed_value: Decimal
    expected_value: Decimal
    severity: str
    detected_at: datetime
    explanation: str


class BiExpenseCategoryPoint(BaseModel):
    category: str
    amount: Decimal


class BiFilterOption(BaseModel):
    id: str
    label: str


class BiFilterOptions(BaseModel):
    branches: list[BiFilterOption]
    categories: list[BiFilterOption]
    products: list[str]


class BiDashboardResponse(BaseModel):
    restaurant_id: UUID
    start_date: date
    end_date: date
    granularity: Literal["daily", "weekly", "monthly", "yearly"]
    kpis: BiKpiSummary
    revenue_trend: list[BiTrendPoint]
    order_volume: list[BiOrderTrendPoint]
    sales_by_category: list[BiCategoryPoint]
    top_selling_items: list[BiTopItemPoint]
    payment_distribution: list[BiPaymentPoint]
    payment_status_distribution: list[BiPaymentStatusPoint] = []
    profit_and_loss: list[BiProfitLossPoint] = []
    customer_growth: list[BiCustomerGrowthPoint] = []
    branch_performance: list[BiBranchPoint]
    sales_forecast: list[BiForecastPoint]
    inventory_status: list[BiInventoryStatusPoint]
    ingredient_consumption: list[BiIngredientConsumptionPoint]
    waste_trends: list[BiWasteTrendPoint]
    waste_by_category: list[BiWasteCategoryPoint] = []
    menu_engineering: list[BiMenuEngineeringPoint]
    peak_hours: list[BiPeakHourPoint]
    anomalies: list[BiAnomalyPoint]
    expense_categories: list[BiExpenseCategoryPoint]
    expense_trends: list[BiTrendPoint]
    filter_options: BiFilterOptions
