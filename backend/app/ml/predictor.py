"""Read-only inference helper for BizMind trained demand forecasting artifacts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from app.ml.features import SEASON_MAP

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


@dataclass(frozen=True)
class LoadedDemandArtifact:
    model: Any
    selected_model: str
    feature_columns: list[str]
    branch_mapping: dict[str, int]
    menu_item_mapping: dict[str, int]
    test_metrics: dict[str, float]


def load_demand_artifact(
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
) -> LoadedDemandArtifact | None:
    model_path = artifacts_dir / "demand_model.joblib"
    schema_path = artifacts_dir / "feature_schema.json"
    if not model_path.exists() or not schema_path.exists():
        return None
    metadata = json.loads(schema_path.read_text(encoding="utf-8"))
    model = joblib.load(model_path)
    schema = metadata["feature_schema"]
    selected_model = metadata["selected_model"]
    test_metrics = metadata["metrics"][selected_model]["test"]
    return LoadedDemandArtifact(
        model=model,
        selected_model=selected_model,
        feature_columns=list(schema["feature_columns"]),
        branch_mapping=dict(schema["branch_mapping"]),
        menu_item_mapping=dict(schema["menu_item_mapping"]),
        test_metrics=dict(test_metrics),
    )


def _season_code_for_month(month: int) -> int:
    if month in (12, 1, 2):
        return SEASON_MAP["winter"]
    if month in (3, 4, 5):
        return SEASON_MAP["spring"]
    if month in (6, 7, 8):
        return SEASON_MAP["summer"]
    return SEASON_MAP["autumn"]


def predict_horizon_series(
    artifact: LoadedDemandArtifact,
    *,
    branch_id: str,
    menu_item_id: str,
    history_units: list[float],
    last_history_date: date,
    horizon_days: int,
    unit_price: float,
) -> list[tuple[date, float]]:
    """Iteratively forecast future daily demand from the last >=28 days of history."""
    if len(history_units) < 28:
        raise ValueError("At least 28 days of historical units are required for ML inference.")
    if branch_id not in artifact.branch_mapping or menu_item_id not in artifact.menu_item_mapping:
        raise ValueError("Unknown branch_id or menu_item_id for trained artifact schema.")

    series = [float(x) for x in history_units]
    branch_code = artifact.branch_mapping[branch_id]
    item_code = artifact.menu_item_mapping[menu_item_id]

    predictions: list[tuple[date, float]] = []
    for offset in range(1, horizon_days + 1):
        target_date = last_history_date + timedelta(days=offset)
        dow = target_date.weekday()
        is_weekend = 1 if dow >= 5 else 0
        row = np.array(
            [
                [
                    series[-1],
                    series[-7],
                    series[-14],
                    series[-28],
                    float(np.mean(series[-7:])),
                    float(np.mean(series[-14:])),
                    float(np.mean(series[-28:])),
                    dow,
                    is_weekend,
                    target_date.month,
                    _season_code_for_month(target_date.month),
                    0,
                    branch_code,
                    item_code,
                    0,
                    0.0,
                    float(unit_price),
                ]
            ],
            dtype=float,
        )
        pred = float(max(0.0, artifact.model.predict(row)[0]))
        predictions.append((target_date, round(pred, 4)))
        series.append(pred)
    return predictions
