"""CLI runner for executing BizMind ML training runs against PostgreSQL."""

from __future__ import annotations

import argparse
import json
from uuid import UUID

from app.db.session import get_session_factory
from app.schemas.ml import MlAlgorithm, MlModelType, MlTrainingRunCreate
from app.services.ml_pipeline import execute_training_run, queue_training_run


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BizMind ML training against PostgreSQL.")
    parser.add_argument("--restaurant-id", required=True, type=UUID)
    parser.add_argument(
        "--model-type",
        required=True,
        choices=[
            "sales_forecast",
            "menu_item_demand",
            "inventory_consumption",
            "revenue_anomaly",
            "inventory_anomaly",
            "menu_performance",
        ],
    )
    parser.add_argument(
        "--algorithm",
        default="hist_gradient_boosting",
        choices=[
            "hist_gradient_boosting",
            "random_forest",
            "ridge",
            "isolation_forest",
            "robust_zscore",
            "menu_engineering",
        ],
    )
    parser.add_argument("--branch-id", type=UUID, default=None)
    parser.add_argument("--include-synthetic", action="store_true")
    parser.add_argument("--auto-activate", action="store_true")
    args = parser.parse_args()

    model_type: MlModelType = args.model_type
    algorithm: MlAlgorithm = args.algorithm

    factory = get_session_factory()
    with factory() as session:
        queued = queue_training_run(
            session,
            args.restaurant_id,
            MlTrainingRunCreate(
                model_type=model_type,
                algorithm=algorithm,
                branch_id=args.branch_id,
                include_synthetic=args.include_synthetic,
                auto_activate=args.auto_activate,
            ),
        )
        result = execute_training_run(
            session,
            queued.id,
            include_synthetic=args.include_synthetic,
            auto_activate=args.auto_activate,
        )
        print(json.dumps(result.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    main()
