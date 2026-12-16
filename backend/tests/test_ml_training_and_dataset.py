import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.features import build_feature_dataframe
from app.ml.predictor import load_demand_artifact, predict_horizon_series
from app.ml.train import chronological_split
from scripts.generate_training_dataset import MAX_TOTAL_BYTES, validate_generated_dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "training_2y"
ARTIFACTS_DIR = REPO_ROOT / "backend" / "app" / "ml" / "artifacts"


def test_generated_2y_dataset_files_quality_and_size_cap() -> None:
    expected_files = {
        "daily_item_sales.csv",
        "branches.csv",
        "menu_items.csv",
        "ingredients.csv",
        "recipes.csv",
        "daily_inventory.csv",
        "daily_waste.csv",
        "daily_expenses.csv",
        "promotions.csv",
        "data_dictionary.md",
        "generation_metadata.json",
    }
    actual_files = {p.name for p in DATA_DIR.iterdir() if p.is_file()}
    assert expected_files.issubset(actual_files)

    report = validate_generated_dataset(DATA_DIR)
    assert report.passed is True
    assert report.checks["distinct_dates"] == 730
    assert report.checks["branch_count"] == 2
    assert report.checks["menu_item_count"] == 30
    assert report.checks["ingredient_count"] >= 20
    assert report.checks["total_bytes"] < MAX_TOTAL_BYTES

    metadata = json.loads((DATA_DIR / "generation_metadata.json").read_text(encoding="utf-8"))
    assert metadata["row_counts"]["daily_item_sales.csv"] == 43800


def test_feature_engineering_has_no_future_leakage_and_splits_chronologically() -> None:
    sales_df = pd.read_csv(DATA_DIR / "daily_item_sales.csv")
    subset = sales_df[
        (sales_df["branch_id"] == "br_01") & (sales_df["menu_item_id"] == "item_01")
    ].copy()

    features_orig, _ = build_feature_dataframe(subset)

    # Perturb the last 10 days; earlier feature rows must remain bit-for-bit identical
    perturbed = subset.sort_values("date").copy()
    perturbed.iloc[-10:, perturbed.columns.get_loc("units_sold")] = 9999
    features_pert, _ = build_feature_dataframe(perturbed)

    cutoff = features_orig["date"].iloc[-11]
    orig_early = features_orig[features_orig["date"] <= cutoff].reset_index(drop=True)
    pert_early = features_pert[features_pert["date"] <= cutoff].reset_index(drop=True)
    pd.testing.assert_frame_equal(orig_early, pert_early)

    train_df, val_df, test_df = chronological_split(features_orig)
    assert train_df["date"].max() < val_df["date"].min()
    assert val_df["date"].max() < test_df["date"].min()


def test_saved_ml_artifact_loads_and_predicts_horizon() -> None:
    artifact = load_demand_artifact(ARTIFACTS_DIR)
    assert artifact is not None
    assert artifact.selected_model in {"HistGradientBoostingRegressor", "RandomForestRegressor"}
    assert artifact.test_metrics["mae"] >= 0.0
    assert artifact.test_metrics["rmse"] >= 0.0
    assert artifact.test_metrics["wape"] >= 0.0

    history = [float(15 + (i % 7)) for i in range(28)]
    preds = predict_horizon_series(
        artifact,
        branch_id="br_01",
        menu_item_id="item_01",
        history_units=history,
        last_history_date=date(2026, 12, 31),
        horizon_days=7,
        unit_price=7.50,
    )
    assert len(preds) == 7
    assert all(np.isfinite(qty) and qty >= 0.0 for _, qty in preds)
