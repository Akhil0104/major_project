"""Chronological training and evaluation pipeline for BizMind demand forecasting."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor

from app.ml.features import TARGET_COLUMN, build_feature_dataframe

SEED = 42


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, RMSE, and WAPE deterministically."""
    errors = np.abs(y_true - y_pred)
    mae = float(np.mean(errors))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    total_actual = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(errors) / total_actual) if total_actual > 0 else 0.0
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape": round(wape, 4),
    }


def chronological_split(
    df: pd.DataFrame,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split feature rows strictly chronologically by unique date (70/15/15)."""
    unique_dates = np.sort(df["date"].unique())
    n_dates = len(unique_dates)
    train_end_idx = int(n_dates * train_ratio)
    val_end_idx = int(n_dates * (train_ratio + val_ratio))

    train_dates = set(unique_dates[:train_end_idx])
    val_dates = set(unique_dates[train_end_idx:val_end_idx])
    test_dates = set(unique_dates[val_end_idx:])

    train_df = df[df["date"].isin(train_dates)].copy()
    val_df = df[df["date"].isin(val_dates)].copy()
    test_df = df[df["date"].isin(test_dates)].copy()
    return train_df, val_df, test_df


def train_and_evaluate(
    dataset_path: Path,
    artifacts_dir: Path,
    *,
    seed: int = SEED,
) -> dict[str, Any]:
    """Train baseline and ML models chronologically and persist the best validated artifact."""
    raw_df = pd.read_csv(dataset_path)
    feature_df, schema = build_feature_dataframe(raw_df)

    train_df, val_df, test_df = chronological_split(feature_df)
    x_cols = schema.feature_columns

    X_train, y_train = train_df[x_cols].to_numpy(), train_df[TARGET_COLUMN].to_numpy(dtype=float)
    X_val, y_val = val_df[x_cols].to_numpy(), val_df[TARGET_COLUMN].to_numpy(dtype=float)
    X_test, y_test = test_df[x_cols].to_numpy(), test_df[TARGET_COLUMN].to_numpy(dtype=float)

    # 1. Previous-week seasonal baseline (lag_7_sales)
    baseline_val_pred = val_df["lag_7_sales"].to_numpy(dtype=float)
    baseline_test_pred = test_df["lag_7_sales"].to_numpy(dtype=float)
    baseline_metrics = {
        "validation": compute_regression_metrics(y_val, baseline_val_pred),
        "test": compute_regression_metrics(y_test, baseline_test_pred),
    }

    # 2. Candidate ML models
    candidates = {
        "HistGradientBoostingRegressor": HistGradientBoostingRegressor(
            max_iter=250,
            learning_rate=0.06,
            max_leaf_nodes=31,
            min_samples_leaf=20,
            random_state=seed,
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=120,
            max_depth=16,
            min_samples_leaf=4,
            n_jobs=-1,
            random_state=seed,
        ),
    }

    candidate_results: dict[str, dict[str, Any]] = {}
    best_name = ""
    best_model: Any = None
    best_val_mae = float("inf")

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        val_pred = np.clip(model.predict(X_val), 0.0, None)
        test_pred = np.clip(model.predict(X_test), 0.0, None)
        val_metrics = compute_regression_metrics(y_val, val_pred)
        test_metrics = compute_regression_metrics(y_test, test_pred)
        candidate_results[name] = {
            "validation": val_metrics,
            "test": test_metrics,
        }
        if val_metrics["mae"] < best_val_mae:
            best_val_mae = val_metrics["mae"]
            best_name = name
            best_model = model

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifacts_dir / "demand_model.joblib"
    schema_path = artifacts_dir / "feature_schema.json"

    joblib.dump(best_model, model_path)

    summary = {
        "selected_model": best_name,
        "artifact_path": str(model_path),
        "feature_schema": asdict(schema),
        "splits": {
            "train_rows": int(len(train_df)),
            "validation_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "train_date_range": [
                str(train_df["date"].min().date()),
                str(train_df["date"].max().date()),
            ],
            "validation_date_range": [
                str(val_df["date"].min().date()),
                str(val_df["date"].max().date()),
            ],
            "test_date_range": [
                str(test_df["date"].min().date()),
                str(test_df["date"].max().date()),
            ],
        },
        "metrics": {
            "previous_week_seasonal_baseline": baseline_metrics,
            **candidate_results,
        },
    }
    schema_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
