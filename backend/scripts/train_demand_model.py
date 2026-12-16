"""CLI entrypoint to train and evaluate BizMind demand forecasting models.

Usage (PowerShell from D:\\major_project\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.train_demand_model
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app.ml.train import train_and_evaluate


def main() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    repo_root = backend_root.parent

    parser = argparse.ArgumentParser(description="Train and evaluate BizMind demand ML model.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=repo_root / "data" / "training_2y" / "daily_item_sales.csv",
        help="Path to daily_item_sales.csv",
    )
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=backend_root / "app" / "ml" / "artifacts",
        help="Directory to store trained model and feature schema",
    )
    args = parser.parse_args()

    summary = train_and_evaluate(args.dataset, args.artifacts_dir)
    print(f"Selected model: {summary['selected_model']}")
    print(f"Saved model artifact: {summary['artifact_path']}")
    print(f"Splits: {summary['splits']}")
    print("Evaluation metrics:")
    for model_name, split_metrics in summary["metrics"].items():
        print(f"  {model_name}:")
        print(f"    validation -> {split_metrics['validation']}")
        print(f"    test       -> {split_metrics['test']}")


if __name__ == "__main__":
    main()
