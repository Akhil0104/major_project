"""Leakage-free historical feature engineering for BizMind demand forecasting."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

SEASON_MAP: dict[str, int] = {
    "winter": 0,
    "spring": 1,
    "summer": 2,
    "autumn": 3,
}

FEATURE_COLUMNS: list[str] = [
    "lag_1_sales",
    "lag_7_sales",
    "lag_14_sales",
    "lag_28_sales",
    "rolling_7_avg",
    "rolling_14_avg",
    "rolling_28_avg",
    "day_of_week",
    "is_weekend",
    "month",
    "season_code",
    "holiday_indicator",
    "branch_code",
    "menu_item_code",
    "promotion_active",
    "discount_percentage",
    "unit_price",
]

TARGET_COLUMN = "units_sold"


@dataclass(frozen=True)
class FeatureSchema:
    feature_columns: list[str]
    target_column: str
    branch_mapping: dict[str, int]
    menu_item_mapping: dict[str, int]
    season_mapping: dict[str, int]


def build_feature_dataframe(
    sales_df: pd.DataFrame,
    *,
    branch_mapping: dict[str, int] | None = None,
    menu_item_mapping: dict[str, int] | None = None,
) -> tuple[pd.DataFrame, FeatureSchema]:
    """Compute strictly historical lag and rolling features without future data leakage."""
    df = sales_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["branch_id", "menu_item_id", "date"]).reset_index(drop=True)

    resolved_branch_map = (
        dict(branch_mapping)
        if branch_mapping is not None
        else {b: idx for idx, b in enumerate(sorted(df["branch_id"].unique()))}
    )
    resolved_item_map = (
        dict(menu_item_mapping)
        if menu_item_mapping is not None
        else {item: idx for idx, item in enumerate(sorted(df["menu_item_id"].unique()))}
    )

    grouped = df.groupby(["branch_id", "menu_item_id"], sort=False)["units_sold"]

    # Strictly historical lags
    df["lag_1_sales"] = grouped.shift(1)
    df["lag_7_sales"] = grouped.shift(7)
    df["lag_14_sales"] = grouped.shift(14)
    df["lag_28_sales"] = grouped.shift(28)

    # Shift by 1 before rolling so day t never sees day t's own units_sold
    shifted_units = grouped.shift(1)
    df["rolling_7_avg"] = (
        shifted_units.groupby([df["branch_id"], df["menu_item_id"]], sort=False)
        .rolling(window=7, min_periods=7)
        .mean()
        .reset_index(level=[0, 1], drop=True)
    )
    df["rolling_14_avg"] = (
        shifted_units.groupby([df["branch_id"], df["menu_item_id"]], sort=False)
        .rolling(window=14, min_periods=14)
        .mean()
        .reset_index(level=[0, 1], drop=True)
    )
    df["rolling_28_avg"] = (
        shifted_units.groupby([df["branch_id"], df["menu_item_id"]], sort=False)
        .rolling(window=28, min_periods=28)
        .mean()
        .reset_index(level=[0, 1], drop=True)
    )

    df["season_code"] = df["season"].map(SEASON_MAP).astype(int)
    df["branch_code"] = df["branch_id"].map(resolved_branch_map).astype(int)
    df["menu_item_code"] = df["menu_item_id"].map(resolved_item_map).astype(int)

    # Drop the initial 28-day warmup window per series where historical lags are unavailable
    df = df.dropna(subset=FEATURE_COLUMNS + [TARGET_COLUMN]).reset_index(drop=True)

    schema = FeatureSchema(
        feature_columns=list(FEATURE_COLUMNS),
        target_column=TARGET_COLUMN,
        branch_mapping=resolved_branch_map,
        menu_item_mapping=resolved_item_map,
        season_mapping=dict(SEASON_MAP),
    )
    return df, schema
