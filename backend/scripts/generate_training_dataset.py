"""Generate a deterministic, compact 2-year synthetic restaurant ML dataset (< 20 MB).

Outputs 11 files into <repo_root>/data/training_2y/ without touching any live
database or the Spice & Ember Kitchen demo workspace.

Usage (PowerShell from D:\\major_project\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.generate_training_dataset
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SEED = 20260101
HISTORICAL_DAYS = 730
START_DATE = date(2025, 1, 1)
MAX_TOTAL_BYTES = 20 * 1024 * 1024  # 20 MB strict cap
RESTAURANT_ID = "rest_01"

BRANCHES = [
    {
        "branch_id": "br_01",
        "restaurant_id": RESTAURANT_ID,
        "branch_name": "Downtown Flagship",
        "city": "Metro Center",
        "format": "urban_lunch_dinner",
        "weekday_multiplier": 1.12,
        "weekend_multiplier": 1.08,
        "base_scale": 1.15,
    },
    {
        "branch_id": "br_02",
        "restaurant_id": RESTAURANT_ID,
        "branch_name": "Riverside Bistro",
        "city": "River District",
        "format": "neighborhood_dinner",
        "weekday_multiplier": 0.88,
        "weekend_multiplier": 1.32,
        "base_scale": 0.92,
    },
]

# 30 realistic menu items across 5 categories
MENU_ITEMS_SPEC: list[tuple[str, str, str, str, float, float, float]] = [
    # (menu_item_id, name, category, daypart, unit_price, unit_cost, base_daily_units)
    ("item_01", "Herb Tomato Soup", "Starters", "lunch", 7.50, 2.10, 14.0),
    ("item_02", "Crispy Calamari", "Starters", "dinner", 12.50, 4.20, 16.0),
    ("item_03", "Truffle Arancini", "Starters", "dinner", 11.00, 3.40, 12.0),
    ("item_04", "Caesar Crunch Salad", "Starters", "lunch", 10.50, 2.90, 18.0),
    ("item_05", "Spiced Lentil Mezze", "Starters", "all_day", 9.50, 2.50, 13.0),
    ("item_06", "Garlic Flatbread", "Starters", "all_day", 6.50, 1.40, 24.0),
    ("item_07", "Charred Chicken Bowl", "Mains", "lunch", 15.50, 4.80, 26.0),
    ("item_08", "Smoked Brisket Burger", "Mains", "all_day", 17.50, 5.90, 28.0),
    ("item_09", "Wild Mushroom Risotto", "Mains", "dinner", 19.00, 5.40, 17.0),
    ("item_10", "Pesto Gnocchi", "Mains", "dinner", 16.50, 4.40, 15.0),
    ("item_11", "Crispy Fish Tacos", "Mains", "lunch", 15.00, 4.70, 20.0),
    ("item_12", "Pan-Seared Salmon", "Mains", "dinner", 24.00, 8.80, 19.0),
    ("item_13", "Margherita Stone Pizza", "Mains", "all_day", 14.50, 3.60, 27.0),
    ("item_14", "Pepperoni Hot Honey Pizza", "Mains", "all_day", 16.50, 4.30, 25.0),
    ("item_15", "Herb Roast Chicken", "Grills", "dinner", 21.00, 6.90, 18.0),
    ("item_16", "Sirloin Pepper Steak", "Grills", "dinner", 29.00, 11.50, 14.0),
    ("item_17", "Lamb Kofta Platter", "Grills", "dinner", 23.50, 8.20, 12.0),
    ("item_18", "Grilled Halloumi Wrap", "Grills", "lunch", 13.50, 3.90, 19.0),
    ("item_19", "BBQ Pork Ribs", "Grills", "dinner", 26.00, 9.40, 13.0),
    ("item_20", "Truffle Parmesan Fries", "Sides", "all_day", 7.00, 1.75, 31.0),
    ("item_21", "Charred Broccolini", "Sides", "dinner", 6.50, 1.85, 14.0),
    ("item_22", "Garlic Mashed Potatoes", "Sides", "dinner", 6.00, 1.50, 16.0),
    ("item_23", "Sweet Potato Wedges", "Sides", "lunch", 6.50, 1.65, 21.0),
    ("item_24", "House Cold Brew", "Beverages", "lunch", 4.75, 0.85, 29.0),
    ("item_25", "Citrus Mint Cooler", "Beverages", "all_day", 5.25, 0.95, 23.0),
    ("item_26", "Sparkling Berry Fizz", "Beverages", "all_day", 5.50, 1.05, 19.0),
    ("item_27", "Spiced Chai Latte", "Beverages", "lunch", 4.95, 0.90, 17.0),
    ("item_28", "Dark Chocolate Torte", "Desserts", "dinner", 8.50, 2.30, 15.0),
    ("item_29", "Vanilla Bean Panna Cotta", "Desserts", "dinner", 8.00, 2.10, 11.0),
    ("item_30", "Warm Cinnamon Churros", "Desserts", "all_day", 7.50, 1.80, 18.0),
]

INGREDIENTS_SPEC: list[tuple[str, str, str, float, float]] = [
    # (ingredient_id, name, unit, unit_cost, reorder_level)
    ("ing_01", "Roma Tomatoes", "kg", 2.80, 18.0),
    ("ing_02", "Chicken Breast", "kg", 6.90, 22.0),
    ("ing_03", "Beef Brisket", "kg", 11.40, 14.0),
    ("ing_04", "Atlantic Salmon", "kg", 16.50, 10.0),
    ("ing_05", "Sirloin Steak", "kg", 18.20, 10.0),
    ("ing_06", "Pork Ribs", "kg", 10.50, 12.0),
    ("ing_07", "Lamb Mince", "kg", 13.80, 9.0),
    ("ing_08", "Calamari Tubes", "kg", 11.20, 9.0),
    ("ing_09", "White Fish Fillet", "kg", 12.00, 10.0),
    ("ing_10", "Mozzarella Cheese", "kg", 7.40, 16.0),
    ("ing_11", "Parmesan Cheese", "kg", 14.50, 8.0),
    ("ing_12", "Halloumi Cheese", "kg", 11.00, 8.0),
    ("ing_13", "Pizza Dough Flour", "kg", 1.60, 30.0),
    ("ing_14", "Arborio Rice", "kg", 3.20, 12.0),
    ("ing_15", "Potato Gnocchi", "kg", 4.10, 10.0),
    ("ing_16", "Russet Potatoes", "kg", 1.50, 35.0),
    ("ing_17", "Sweet Potatoes", "kg", 2.10, 20.0),
    ("ing_18", "Romaine & Greens", "kg", 3.40, 15.0),
    ("ing_19", "Broccolini", "kg", 4.50, 10.0),
    ("ing_20", "Mushrooms", "kg", 5.20, 12.0),
    ("ing_21", "Olive Oil & Truffle Oil", "L", 9.80, 8.0),
    ("ing_22", "Coffee & Tea Blend", "kg", 14.00, 6.0),
    ("ing_23", "Citrus & Berry Puree", "L", 4.60, 12.0),
    ("ing_24", "Dark Chocolate & Cream", "kg", 8.90, 10.0),
]

# Deterministic mapping of every menu item to 2-3 ingredients
RECIPES_MAP: dict[str, list[tuple[str, float, str]]] = {
    "item_01": [("ing_01", 0.25, "kg"), ("ing_21", 0.02, "L")],
    "item_02": [("ing_08", 0.22, "kg"), ("ing_21", 0.03, "L")],
    "item_03": [("ing_14", 0.16, "kg"), ("ing_10", 0.06, "kg"), ("ing_21", 0.01, "L")],
    "item_04": [("ing_18", 0.18, "kg"), ("ing_11", 0.03, "kg")],
    "item_05": [("ing_01", 0.12, "kg"), ("ing_13", 0.10, "kg"), ("ing_21", 0.02, "L")],
    "item_06": [("ing_13", 0.18, "kg"), ("ing_21", 0.02, "L")],
    "item_07": [("ing_02", 0.24, "kg"), ("ing_18", 0.10, "kg"), ("ing_14", 0.10, "kg")],
    "item_08": [("ing_03", 0.25, "kg"), ("ing_10", 0.05, "kg"), ("ing_13", 0.12, "kg")],
    "item_09": [("ing_14", 0.20, "kg"), ("ing_20", 0.12, "kg"), ("ing_11", 0.04, "kg")],
    "item_10": [("ing_15", 0.24, "kg"), ("ing_11", 0.04, "kg"), ("ing_21", 0.02, "L")],
    "item_11": [("ing_09", 0.22, "kg"), ("ing_13", 0.10, "kg"), ("ing_18", 0.08, "kg")],
    "item_12": [("ing_04", 0.26, "kg"), ("ing_19", 0.10, "kg"), ("ing_21", 0.02, "L")],
    "item_13": [("ing_13", 0.26, "kg"), ("ing_10", 0.14, "kg"), ("ing_01", 0.12, "kg")],
    "item_14": [("ing_13", 0.26, "kg"), ("ing_10", 0.15, "kg"), ("ing_01", 0.10, "kg")],
    "item_15": [("ing_02", 0.32, "kg"), ("ing_16", 0.15, "kg"), ("ing_21", 0.02, "L")],
    "item_16": [("ing_05", 0.30, "kg"), ("ing_16", 0.15, "kg"), ("ing_20", 0.08, "kg")],
    "item_17": [("ing_07", 0.26, "kg"), ("ing_18", 0.10, "kg"), ("ing_13", 0.12, "kg")],
    "item_18": [("ing_12", 0.16, "kg"), ("ing_18", 0.12, "kg"), ("ing_13", 0.10, "kg")],
    "item_19": [("ing_06", 0.38, "kg"), ("ing_16", 0.14, "kg")],
    "item_20": [("ing_16", 0.28, "kg"), ("ing_11", 0.03, "kg"), ("ing_21", 0.02, "L")],
    "item_21": [("ing_19", 0.20, "kg"), ("ing_21", 0.02, "L")],
    "item_22": [("ing_16", 0.26, "kg"), ("ing_24", 0.03, "kg")],
    "item_23": [("ing_17", 0.28, "kg"), ("ing_21", 0.02, "L")],
    "item_24": [("ing_22", 0.03, "kg"), ("ing_24", 0.02, "kg")],
    "item_25": [("ing_23", 0.14, "L")],
    "item_26": [("ing_23", 0.15, "L")],
    "item_27": [("ing_22", 0.03, "kg"), ("ing_24", 0.04, "kg")],
    "item_28": [("ing_24", 0.14, "kg")],
    "item_29": [("ing_24", 0.13, "kg"), ("ing_23", 0.03, "L")],
    "item_30": [("ing_13", 0.14, "kg"), ("ing_24", 0.05, "kg")],
}

HOLIDAY_DATES = {
    date(2025, 1, 1),
    date(2025, 2, 14),
    date(2025, 5, 26),
    date(2025, 7, 4),
    date(2025, 9, 1),
    date(2025, 11, 27),
    date(2025, 12, 24),
    date(2025, 12, 25),
    date(2025, 12, 31),
    date(2026, 1, 1),
    date(2026, 2, 14),
    date(2026, 5, 25),
    date(2026, 7, 4),
    date(2026, 9, 7),
    date(2026, 11, 26),
    date(2026, 12, 24),
    date(2026, 12, 25),
    date(2026, 12, 31),
}


def _season_for_month(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    return "autumn"


def _build_promotions() -> list[dict[str, Any]]:
    return [
        {
            "promotion_id": "promo_01",
            "name": "Winter Soup & Flatbread Combo",
            "branch_id": "br_01",
            "menu_item_id": "item_01",
            "start_date": "2025-01-15",
            "end_date": "2025-02-10",
            "discount_percentage": 15.0,
            "lift_multiplier": 1.38,
        },
        {
            "promotion_id": "promo_02",
            "name": "Weekday Lunch Bowl Boost",
            "branch_id": "br_01",
            "menu_item_id": "item_07",
            "start_date": "2025-04-01",
            "end_date": "2025-04-28",
            "discount_percentage": 10.0,
            "lift_multiplier": 1.30,
        },
        {
            "promotion_id": "promo_03",
            "name": "Summer Cooler Spotlight",
            "branch_id": "br_02",
            "menu_item_id": "item_25",
            "start_date": "2025-06-15",
            "end_date": "2025-07-31",
            "discount_percentage": 15.0,
            "lift_multiplier": 1.42,
        },
        {
            "promotion_id": "promo_04",
            "name": "Pizza Night Feature",
            "branch_id": "br_02",
            "menu_item_id": "item_13",
            "start_date": "2025-09-10",
            "end_date": "2025-10-08",
            "discount_percentage": 12.0,
            "lift_multiplier": 1.32,
        },
        {
            "promotion_id": "promo_05",
            "name": "Holiday Steak & Wine Pairing",
            "branch_id": "br_02",
            "menu_item_id": "item_16",
            "start_date": "2025-12-01",
            "end_date": "2025-12-28",
            "discount_percentage": 10.0,
            "lift_multiplier": 1.28,
        },
        {
            "promotion_id": "promo_06",
            "name": "New Year Cold Brew Pass",
            "branch_id": "br_01",
            "menu_item_id": "item_24",
            "start_date": "2026-01-12",
            "end_date": "2026-02-15",
            "discount_percentage": 15.0,
            "lift_multiplier": 1.35,
        },
        {
            "promotion_id": "promo_07",
            "name": "Spring Tacos & Fries",
            "branch_id": "br_01",
            "menu_item_id": "item_11",
            "start_date": "2026-04-10",
            "end_date": "2026-05-10",
            "discount_percentage": 12.0,
            "lift_multiplier": 1.30,
        },
        {
            "promotion_id": "promo_08",
            "name": "Summer Salmon Feature",
            "branch_id": "br_02",
            "menu_item_id": "item_12",
            "start_date": "2026-07-01",
            "end_date": "2026-08-05",
            "discount_percentage": 10.0,
            "lift_multiplier": 1.26,
        },
        {
            "promotion_id": "promo_09",
            "name": "Autumn Burger Madness",
            "branch_id": "br_01",
            "menu_item_id": "item_08",
            "start_date": "2026-10-01",
            "end_date": "2026-10-28",
            "discount_percentage": 15.0,
            "lift_multiplier": 1.34,
        },
        {
            "promotion_id": "promo_10",
            "name": "Festive Churros Treat",
            "branch_id": "br_02",
            "menu_item_id": "item_30",
            "start_date": "2026-11-20",
            "end_date": "2026-12-26",
            "discount_percentage": 20.0,
            "lift_multiplier": 1.45,
        },
    ]


@dataclass(frozen=True)
class ValidationReport:
    passed: bool
    checks: dict[str, Any]


def validate_generated_dataset(output_dir: Path) -> ValidationReport:
    """Validate data quality, referential integrity, revenue math, and 20 MB cap."""
    sales = pd.read_csv(output_dir / "daily_item_sales.csv")
    branches = pd.read_csv(output_dir / "branches.csv")
    menu_items = pd.read_csv(output_dir / "menu_items.csv")
    ingredients = pd.read_csv(output_dir / "ingredients.csv")
    recipes = pd.read_csv(output_dir / "recipes.csv")
    inventory = pd.read_csv(output_dir / "daily_inventory.csv")
    waste = pd.read_csv(output_dir / "daily_waste.csv")
    expenses = pd.read_csv(output_dir / "daily_expenses.csv")
    promotions = pd.read_csv(output_dir / "promotions.csv")

    expected_revenue = np.round(
        sales["units_sold"] * sales["unit_price"] * (1.0 - sales["discount_percentage"] / 100.0),
        2,
    )
    revenue_diff = float(np.max(np.abs(sales["revenue"] - expected_revenue)))

    file_sizes = {
        p.name: p.stat().st_size
        for p in sorted(output_dir.iterdir())
        if p.is_file() and p.name != "generation_metadata.json"
    }
    total_bytes = sum(p.stat().st_size for p in output_dir.iterdir() if p.is_file())

    checks = {
        "sales_null_count": int(sales.isna().sum().sum()),
        "sales_duplicate_keys": int(
            sales.duplicated(subset=["date", "branch_id", "menu_item_id"]).sum()
        ),
        "negative_units_sold": int((sales["units_sold"] < 0).sum()),
        "max_revenue_mismatch": revenue_diff,
        "distinct_dates": int(sales["date"].nunique()),
        "branch_count": int(len(branches)),
        "menu_item_count": int(len(menu_items)),
        "ingredient_count": int(len(ingredients)),
        "recipe_row_count": int(len(recipes)),
        "missing_branch_fk": int((~sales["branch_id"].isin(branches["branch_id"])).sum()),
        "missing_item_fk": int((~sales["menu_item_id"].isin(menu_items["menu_item_id"])).sum()),
        "missing_recipe_item_fk": int(
            (~recipes["menu_item_id"].isin(menu_items["menu_item_id"])).sum()
        ),
        "missing_recipe_ing_fk": int(
            (~recipes["ingredient_id"].isin(ingredients["ingredient_id"])).sum()
        ),
        "inventory_nulls": int(inventory.isna().sum().sum()),
        "waste_nulls": int(waste.isna().sum().sum()),
        "expenses_nulls": int(expenses.isna().sum().sum()),
        "promotions_nulls": int(promotions.isna().sum().sum()),
        "total_bytes_excluding_metadata": int(sum(file_sizes.values())),
        "total_bytes": int(total_bytes),
        "within_20mb_limit": total_bytes < MAX_TOTAL_BYTES,
    }

    passed = (
        checks["sales_null_count"] == 0
        and checks["sales_duplicate_keys"] == 0
        and checks["negative_units_sold"] == 0
        and checks["max_revenue_mismatch"] < 0.02
        and checks["distinct_dates"] == HISTORICAL_DAYS
        and checks["branch_count"] == 2
        and checks["menu_item_count"] == 30
        and checks["ingredient_count"] >= 20
        and checks["missing_branch_fk"] == 0
        and checks["missing_item_fk"] == 0
        and checks["missing_recipe_item_fk"] == 0
        and checks["missing_recipe_ing_fk"] == 0
        and checks["inventory_nulls"] == 0
        and checks["waste_nulls"] == 0
        and checks["expenses_nulls"] == 0
        and checks["promotions_nulls"] == 0
        and checks["within_20mb_limit"]
    )
    if not passed:
        raise RuntimeError(f"Dataset validation failed: {checks}")
    return ValidationReport(passed=passed, checks=checks)


def generate_dataset(output_dir: Path, seed: int = SEED) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Supporting master tables
    branches_df = pd.DataFrame(BRANCHES)
    branches_df.to_csv(output_dir / "branches.csv", index=False)

    menu_df = pd.DataFrame(
        [
            {
                "menu_item_id": item_id,
                "restaurant_id": RESTAURANT_ID,
                "item_name": name,
                "category": category,
                "daypart": daypart,
                "unit_price": price,
                "unit_cost": cost,
                "base_daily_units": base_units,
                "is_active": 1,
            }
            for item_id, name, category, daypart, price, cost, base_units in MENU_ITEMS_SPEC
        ]
    )
    menu_df.to_csv(output_dir / "menu_items.csv", index=False)

    ingredients_df = pd.DataFrame(
        [
            {
                "ingredient_id": ing_id,
                "restaurant_id": RESTAURANT_ID,
                "ingredient_name": name,
                "unit": unit,
                "unit_cost": cost,
                "reorder_level": reorder,
            }
            for ing_id, name, unit, cost, reorder in INGREDIENTS_SPEC
        ]
    )
    ingredients_df.to_csv(output_dir / "ingredients.csv", index=False)

    recipe_rows = [
        {
            "menu_item_id": item_id,
            "ingredient_id": ing_id,
            "quantity_per_unit": qty,
            "unit": unit,
        }
        for item_id, lines in RECIPES_MAP.items()
        for ing_id, qty, unit in lines
    ]
    recipes_df = pd.DataFrame(recipe_rows)
    recipes_df.to_csv(output_dir / "recipes.csv", index=False)

    promotions_list = _build_promotions()
    promotions_df = pd.DataFrame(promotions_list)
    promotions_df.to_csv(output_dir / "promotions.csv", index=False)

    promo_lookup: dict[tuple[str, str, str], tuple[float, float]] = {}
    for p in promotions_list:
        p_start = date.fromisoformat(p["start_date"])
        p_end = date.fromisoformat(p["end_date"])
        cur = p_start
        while cur <= p_end:
            promo_lookup[(cur.isoformat(), p["branch_id"], p["menu_item_id"])] = (
                float(p["discount_percentage"]),
                float(p["lift_multiplier"]),
            )
            cur += timedelta(days=1)

    # 2. Daily item sales (730 days x 2 branches x 30 items = 43,800 rows)
    dates = [START_DATE + timedelta(days=offset) for offset in range(HISTORICAL_DAYS)]
    dow_factors = {0: 0.86, 1: 0.90, 2: 0.96, 3: 1.04, 4: 1.24, 5: 1.32, 6: 1.15}
    season_category_factors = {
        "winter": {
            "Starters": 1.12,
            "Mains": 1.04,
            "Grills": 0.96,
            "Sides": 1.05,
            "Beverages": 0.85,
            "Desserts": 1.08,
        },
        "spring": {
            "Starters": 1.00,
            "Mains": 1.02,
            "Grills": 1.04,
            "Sides": 1.00,
            "Beverages": 1.05,
            "Desserts": 0.98,
        },
        "summer": {
            "Starters": 0.94,
            "Mains": 0.98,
            "Grills": 1.12,
            "Sides": 0.96,
            "Beverages": 1.26,
            "Desserts": 0.95,
        },
        "autumn": {
            "Starters": 1.06,
            "Mains": 1.05,
            "Grills": 1.00,
            "Sides": 1.04,
            "Beverages": 0.92,
            "Desserts": 1.06,
        },
    }

    sales_rows: list[list[Any]] = []
    # Track ingredient consumption per (date_str, branch_id, ingredient_id)
    ing_usage: dict[tuple[str, str, str], float] = {}

    for day_idx, current_date in enumerate(dates):
        date_str = current_date.isoformat()
        dow = current_date.weekday()
        is_weekend = 1 if dow >= 5 else 0
        month = current_date.month
        season = _season_for_month(month)
        holiday = 1 if current_date in HOLIDAY_DATES else 0

        # Gradual 18% growth over 2 years + subtle annual wave
        growth_factor = 1.0 + 0.18 * (day_idx / (HISTORICAL_DAYS - 1))
        # Occasional demand spike (~3% of days)
        spike_factor = 1.28 if rng.random() < 0.03 else 1.0
        holiday_factor = 1.22 if holiday else 1.0

        for branch in BRANCHES:
            b_id = branch["branch_id"]
            branch_day_mult = (
                branch["weekend_multiplier"] if is_weekend else branch["weekday_multiplier"]
            )
            for item_id, _name, category, daypart, price, _cost, base_units in MENU_ITEMS_SPEC:
                # Daypart + branch interaction
                daypart_mult = 1.0
                if b_id == "br_01" and daypart == "lunch" and not is_weekend:
                    daypart_mult = 1.22
                elif b_id == "br_02" and daypart == "dinner" and is_weekend:
                    daypart_mult = 1.20

                season_mult = season_category_factors[season][category]
                discount_pct, promo_lift = promo_lookup.get((date_str, b_id, item_id), (0.0, 1.0))
                promo_active = 1 if discount_pct > 0.0 else 0

                expected_lambda = (
                    base_units
                    * branch["base_scale"]
                    * branch_day_mult
                    * dow_factors[dow]
                    * daypart_mult
                    * season_mult
                    * growth_factor
                    * holiday_factor
                    * spike_factor
                    * promo_lift
                )
                units_sold = int(max(0, rng.poisson(lam=max(0.5, expected_lambda))))
                revenue = round(units_sold * price * (1.0 - discount_pct / 100.0), 2)

                sales_rows.append(
                    [
                        date_str,
                        RESTAURANT_ID,
                        b_id,
                        item_id,
                        units_sold,
                        price,
                        revenue,
                        discount_pct,
                        promo_active,
                        dow,
                        is_weekend,
                        month,
                        season,
                        holiday,
                    ]
                )

                for ing_id, qty_per_unit, _u in RECIPES_MAP[item_id]:
                    key = (date_str, b_id, ing_id)
                    ing_usage[key] = ing_usage.get(key, 0.0) + units_sold * qty_per_unit

    sales_cols = [
        "date",
        "restaurant_id",
        "branch_id",
        "menu_item_id",
        "units_sold",
        "unit_price",
        "revenue",
        "discount_percentage",
        "promotion_active",
        "day_of_week",
        "is_weekend",
        "month",
        "season",
        "holiday_indicator",
    ]
    with (output_dir / "daily_item_sales.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(sales_cols)
        writer.writerows(sales_rows)

    # 3. Daily inventory & waste (streamed compactly)
    ing_cost_map = {ing_id: cost for ing_id, _n, _u, cost, _r in INGREDIENTS_SPEC}
    ing_reorder_map = {ing_id: reorder for ing_id, _n, _u, _c, reorder in INGREDIENTS_SPEC}
    stock_state: dict[tuple[str, str], float] = {
        (b["branch_id"], ing_id): round(reorder * 3.0, 2)
        for b in BRANCHES
        for ing_id, _n, _u, _c, reorder in INGREDIENTS_SPEC
    }

    inv_rows: list[list[Any]] = []
    waste_rows: list[list[Any]] = []
    expense_rows: list[list[Any]] = []
    waste_reasons = ["spoilage", "prep_overage", "trim_loss", "expired"]

    for day_idx, current_date in enumerate(dates):
        date_str = current_date.isoformat()
        is_weekend = current_date.weekday() >= 5
        for branch in BRANCHES:
            b_id = branch["branch_id"]
            # Daily expenses: Labor, Utilities, Packaging, Maintenance (weekly/monthly)
            labor_amt = round(
                (620.0 if b_id == "br_01" else 540.0)
                * (1.15 if is_weekend else 1.0)
                * float(rng.uniform(0.95, 1.05)),
                2,
            )
            util_base = 92.0 if b_id == "br_01" else 80.0
            pack_base = 65.0 if b_id == "br_01" else 52.0
            util_amt = round(util_base * float(rng.uniform(0.92, 1.08)), 2)
            pack_amt = round(pack_base * float(rng.uniform(0.90, 1.12)), 2)
            expense_rows.append([date_str, b_id, "Labor", labor_amt])
            expense_rows.append([date_str, b_id, "Utilities", util_amt])
            expense_rows.append([date_str, b_id, "Packaging", pack_amt])
            if day_idx % 7 == 0:
                rent_amt = round(420.0 if b_id == "br_01" else 360.0, 2)
                expense_rows.append([date_str, b_id, "Rent & Maintenance", rent_amt])

            for ing_id, _n, _u, _c, _r in INGREDIENTS_SPEC:
                opening = stock_state[(b_id, ing_id)]
                used = round(ing_usage.get((date_str, b_id, ing_id), 0.0), 2)
                reorder_lvl = ing_reorder_map[ing_id]
                received = 0.0
                if opening - used < reorder_lvl:
                    received = round(reorder_lvl * 2.5, 2)
                closing = round(max(0.0, opening + received - used), 2)
                stock_state[(b_id, ing_id)] = closing
                low_flag = 1 if closing <= reorder_lvl else 0
                inv_rows.append(
                    [date_str, b_id, ing_id, opening, received, used, closing, low_flag]
                )

                # Realistic waste (~15% of ingredient-days have small recorded waste)
                if used > 0 and rng.random() < 0.15:
                    w_qty = round(max(0.05, used * float(rng.uniform(0.02, 0.07))), 2)
                    w_cost = round(w_qty * ing_cost_map[ing_id], 2)
                    reason = waste_reasons[int(rng.integers(0, len(waste_reasons)))]
                    waste_rows.append([date_str, b_id, ing_id, w_qty, w_cost, reason])

    with (output_dir / "daily_inventory.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "date",
                "branch_id",
                "ingredient_id",
                "opening_stock",
                "received_qty",
                "used_qty",
                "closing_stock",
                "low_stock_flag",
            ]
        )
        w.writerows(inv_rows)

    with (output_dir / "daily_waste.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "branch_id", "ingredient_id", "waste_qty", "waste_cost", "reason"])
        w.writerows(waste_rows)

    with (output_dir / "daily_expenses.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "branch_id", "category", "amount"])
        w.writerows(expense_rows)

    # 4. Data dictionary
    data_dictionary = """# BizMind 2-Year Synthetic Training Dataset Dictionary

- **Historical coverage**: 730 days (`2025-01-01` to `2026-12-31`), 2 branches, 30 items.
- **Reproducibility**: Fixed NumPy seed `20260101`.
- **Target variable**: `units_sold` in `daily_item_sales.csv`.

## Files
1. `daily_item_sales.csv` (43,800 rows): `date`, `restaurant_id`, `branch_id`,
   `menu_item_id`, `units_sold`, `unit_price`, `revenue`
   (`round(units_sold * unit_price * (1 - discount_percentage / 100), 2)`),
   `discount_percentage`, `promotion_active`, `day_of_week`, `is_weekend`,
   `month`, `season`, `holiday_indicator`.
2. `branches.csv` (2 rows): Branch metadata and demand multipliers.
3. `menu_items.csv` (30 rows): Menu catalog with category, daypart, price, cost.
4. `ingredients.csv` (24 rows): Ingredient costs, units, and reorder levels.
5. `recipes.csv`: Menu-item-to-ingredient BOM (`quantity_per_unit`).
6. `daily_inventory.csv`: Daily opening, received, used, closing stock, `low_stock_flag`.
7. `daily_waste.csv`: Daily waste quantities, deterministic costs, and reasons.
8. `daily_expenses.csv`: Daily operational expenses by branch and category.
9. `promotions.csv`: Scheduled promotional campaigns with discount % and demand lift.
10. `generation_metadata.json`: Row counts, file sizes (< 20 MB), and validation checks.
"""
    (output_dir / "data_dictionary.md").write_text(data_dictionary, encoding="utf-8")

    # 5. Validate quality & size, then write metadata
    validation = validate_generated_dataset(output_dir)

    row_counts = {
        "daily_item_sales.csv": len(sales_rows),
        "branches.csv": len(branches_df),
        "menu_items.csv": len(menu_df),
        "ingredients.csv": len(ingredients_df),
        "recipes.csv": len(recipes_df),
        "daily_inventory.csv": len(inv_rows),
        "daily_waste.csv": len(waste_rows),
        "daily_expenses.csv": len(expense_rows),
        "promotions.csv": len(promotions_df),
    }

    metadata_path = output_dir / "generation_metadata.json"
    # Placeholder write to include metadata file itself in final size measurement
    metadata: dict[str, Any] = {
        "seed": seed,
        "start_date": dates[0].isoformat(),
        "end_date": dates[-1].isoformat(),
        "historical_days": HISTORICAL_DAYS,
        "row_counts": row_counts,
        "validation_passed": validation.passed,
        "validation_checks": validation.checks,
        "file_sizes_bytes": {},
        "total_bytes": 0,
        "total_mb": 0.0,
        "max_allowed_bytes": MAX_TOTAL_BYTES,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    file_sizes = {
        p.name: p.stat().st_size for p in sorted(output_dir.iterdir()) if p.is_file()
    }
    total_bytes = sum(file_sizes.values())
    if total_bytes >= MAX_TOTAL_BYTES:
        raise RuntimeError(
            f"Generated dataset size {total_bytes} bytes exceeds 20 MB limit ({MAX_TOTAL_BYTES})."
        )
    metadata["file_sizes_bytes"] = file_sizes
    metadata["total_bytes"] = total_bytes
    metadata["total_mb"] = round(total_bytes / (1024 * 1024), 4)
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Re-measure exact final sizes after final metadata write
    file_sizes = {
        p.name: p.stat().st_size for p in sorted(output_dir.iterdir()) if p.is_file()
    }
    total_bytes = sum(file_sizes.values())
    if total_bytes >= MAX_TOTAL_BYTES:
        raise RuntimeError(
            f"Generated dataset size {total_bytes} bytes exceeds 20 MB limit ({MAX_TOTAL_BYTES})."
        )
    metadata["file_sizes_bytes"] = file_sizes
    metadata["total_bytes"] = total_bytes
    metadata["total_mb"] = round(total_bytes / (1024 * 1024), 4)
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 2-year BizMind ML dataset (< 20 MB).")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data" / "training_2y",
        help="Target output directory (default: <repo_root>/data/training_2y)",
    )
    parser.add_argument("--seed", type=int, default=SEED, help="Fixed random seed")
    args = parser.parse_args()

    metadata = generate_dataset(args.output_dir, seed=args.seed)
    print(f"Generated dataset in {args.output_dir}")
    print(
        f"Date coverage: {metadata['start_date']} to {metadata['end_date']} "
        f"({metadata['historical_days']} days)"
    )
    print("File sizes:")
    for fname, size_b in metadata["file_sizes_bytes"].items():
        print(f"  - {fname}: {size_b:,} bytes ({size_b / (1024 * 1024):.4f} MB)")
    print(
        f"Total uncompressed size: {metadata['total_bytes']:,} bytes "
        f"({metadata['total_mb']:.4f} MB / 20.0000 MB limit)"
    )


if __name__ == "__main__":
    main()
