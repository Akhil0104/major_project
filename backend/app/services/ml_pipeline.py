import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.ensemble import (
    HistGradientBoostingRegressor,
    IsolationForest,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    BusinessAnomaly,
    Ingredient,
    MenuCategory,
    MenuItem,
    MlModelVersion,
    MlPrediction,
    MlTrainingRun,
    RecipeIngredient,
    SaleLine,
    TrainingInventoryDaily,
    TrainingSalesDaily,
)
from app.db.session import commit_session
from app.schemas.ml import (
    BusinessAnomalyResponse,
    MenuPerformanceAnalysisResponse,
    MenuPerformanceItem,
    MlModelType,
    MlModelVersionResponse,
    MlPredictionComparisonResponse,
    MlPredictionResponse,
    MlTrainingRunCreate,
    MlTrainingRunResponse,
)
from app.services.branches import get_restaurant_branch_or_404

logger = logging.getLogger(__name__)

TARGET_VARIABLE_MAP: dict[MlModelType, str] = {
    "sales_forecast": "net_revenue",
    "menu_item_demand": "quantity_sold",
    "inventory_consumption": "consumed_quantity",
    "revenue_anomaly": "net_revenue",
    "inventory_anomaly": "consumed_and_wasted_quantity",
    "menu_performance": "contribution_margin",
}

MIN_FORECAST_DAYS = 28
MIN_INVENTORY_DAYS = 21
MIN_ANOMALY_DAYS = 14


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    if len(y_true) == 0:
        return {"mae": 0.0, "rmse": 0.0, "wape": 0.0, "smape": 0.0}
    errors = np.abs(y_true - y_pred)
    mae = float(np.mean(errors))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    total_actual = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(errors) / total_actual) if total_actual > 0 else 0.0
    denom = np.abs(y_true) + np.abs(y_pred)
    smape_terms = np.where(denom > 0, (2.0 * errors) / denom, 0.0)
    smape = float(np.mean(smape_terms))
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape": round(wape, 4),
        "smape": round(smape, 4),
    }


def chronological_date_split(
    df: pd.DataFrame,
    date_col: str = "business_date",
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    unique_dates = np.sort(df[date_col].unique())
    n_dates = len(unique_dates)
    train_end = max(1, int(n_dates * train_ratio))
    val_end = max(train_end + 1, int(n_dates * (train_ratio + val_ratio)))
    if val_end >= n_dates:
        val_end = max(train_end + 1, n_dates - 1)

    train_dates = set(unique_dates[:train_end])
    val_dates = set(unique_dates[train_end:val_end])
    test_dates = set(unique_dates[val_end:])

    return (
        df[df[date_col].isin(train_dates)].copy(),
        df[df[date_col].isin(val_dates)].copy(),
        df[df[date_col].isin(test_dates)].copy(),
    )


def _build_regressor(algorithm: str, seed: int = 42) -> Any:
    if algorithm == "random_forest":
        return RandomForestRegressor(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=2,
            random_state=seed,
        )
    if algorithm == "ridge":
        return Ridge(alpha=1.0)
    return HistGradientBoostingRegressor(
        max_iter=150,
        learning_rate=0.08,
        max_leaf_nodes=31,
        min_samples_leaf=5,
        random_state=seed,
    )


def _serialize_artifact(payload: dict[str, Any]) -> bytes:
    buf = BytesIO()
    joblib.dump(payload, buf)
    return buf.getvalue()


def _deserialize_artifact(blob: bytes) -> dict[str, Any]:
    return joblib.load(BytesIO(blob))


def _load_sales_dataframe(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    include_synthetic: bool = False,
) -> pd.DataFrame:
    stmt = select(TrainingSalesDaily).where(TrainingSalesDaily.restaurant_id == restaurant_id)
    if branch_id is not None:
        stmt = stmt.where(TrainingSalesDaily.branch_id == branch_id)
    if start_date is not None:
        stmt = stmt.where(TrainingSalesDaily.business_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(TrainingSalesDaily.business_date <= end_date)
    if not include_synthetic:
        stmt = stmt.where(TrainingSalesDaily.is_synthetic.is_(False))

    training_rows = session.scalars(stmt).all()
    records: list[dict[str, Any]] = [
        {
            "business_date": r.business_date,
            "branch_id": str(r.branch_id) if r.branch_id else "restaurant",
            "item_name": r.item_name,
            "category": r.category or "Uncategorized",
            "quantity_sold": float(r.quantity_sold),
            "order_count": int(r.order_count),
            "gross_revenue": float(r.gross_revenue),
            "discount_amount": float(r.discount_amount),
            "net_revenue": float(r.net_revenue),
            "unit_price": float(r.unit_price),
        }
        for r in training_rows
    ]

    if not records:
        sale_stmt = select(SaleLine).where(SaleLine.restaurant_id == restaurant_id)
        if branch_id is not None:
            sale_stmt = sale_stmt.where(SaleLine.branch_id == branch_id)
        if start_date is not None:
            sale_stmt = sale_stmt.where(SaleLine.business_date >= start_date)
        if end_date is not None:
            sale_stmt = sale_stmt.where(SaleLine.business_date <= end_date)
        for s in session.scalars(sale_stmt).all():
            records.append(
                {
                    "business_date": s.business_date,
                    "branch_id": str(s.branch_id) if s.branch_id else "restaurant",
                    "item_name": s.item_name,
                    "category": "Uncategorized",
                    "quantity_sold": float(s.quantity),
                    "order_count": 1,
                    "gross_revenue": float(s.total_amount),
                    "discount_amount": 0.0,
                    "net_revenue": float(s.total_amount),
                    "unit_price": float(s.unit_price),
                }
            )

    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    df["business_date"] = pd.to_datetime(df["business_date"])
    return df


def _load_inventory_dataframe(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    include_synthetic: bool = False,
) -> pd.DataFrame:
    stmt = select(TrainingInventoryDaily).where(
        TrainingInventoryDaily.restaurant_id == restaurant_id
    )
    if branch_id is not None:
        stmt = stmt.where(TrainingInventoryDaily.branch_id == branch_id)
    if start_date is not None:
        stmt = stmt.where(TrainingInventoryDaily.business_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(TrainingInventoryDaily.business_date <= end_date)
    if not include_synthetic:
        stmt = stmt.where(TrainingInventoryDaily.is_synthetic.is_(False))

    rows = session.scalars(stmt).all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(
        [
            {
                "business_date": r.business_date,
                "branch_id": str(r.branch_id) if r.branch_id else "restaurant",
                "ingredient_name": r.ingredient_name,
                "opening_quantity": float(r.opening_quantity),
                "received_quantity": float(r.received_quantity),
                "consumed_quantity": float(r.consumed_quantity),
                "wasted_quantity": float(r.wasted_quantity),
                "closing_quantity": float(r.closing_quantity),
                "unit": r.unit,
                "unit_cost": float(r.unit_cost),
            }
            for r in rows
        ]
    )
    df["business_date"] = pd.to_datetime(df["business_date"])
    return df


def _to_run_response(run: MlTrainingRun) -> MlTrainingRunResponse:
    return MlTrainingRunResponse(
        id=run.id,
        restaurant_id=run.restaurant_id,
        branch_id=run.branch_id,
        dataset_import_id=run.dataset_import_id,
        model_type=run.model_type,  # type: ignore[arg-type]
        algorithm=run.algorithm,
        target_variable=run.target_variable,
        training_start_date=run.training_start_date,
        training_end_date=run.training_end_date,
        training_rows=run.training_rows,
        validation_rows=run.validation_rows,
        test_rows=run.test_rows,
        status=run.status,  # type: ignore[arg-type]
        started_at=run.started_at,
        completed_at=run.completed_at,
        metrics_json=run.metrics_json,
        error_message=run.error_message,
        created_at=run.created_at,
    )


def _to_model_response(mv: MlModelVersion) -> MlModelVersionResponse:
    return MlModelVersionResponse(
        id=mv.id,
        restaurant_id=mv.restaurant_id,
        model_name=mv.model_name,
        model_type=mv.model_type,  # type: ignore[arg-type]
        algorithm=mv.algorithm,
        version=mv.version,
        target_variable=mv.target_variable,
        feature_columns_json=list(mv.feature_columns_json),
        hyperparameters_json=dict(mv.hyperparameters_json),
        evaluation_metrics_json=dict(mv.evaluation_metrics_json),
        artifact_uri=mv.artifact_uri,
        training_run_id=mv.training_run_id,
        model_status=mv.model_status,  # type: ignore[arg-type]
        trained_at=mv.trained_at,
        created_at=mv.created_at,
    )


def _to_prediction_response(pred: MlPrediction) -> MlPredictionResponse:
    return MlPredictionResponse(
        id=pred.id,
        restaurant_id=pred.restaurant_id,
        branch_id=pred.branch_id,
        model_version_id=pred.model_version_id,
        entity_type=pred.entity_type,
        entity_id=pred.entity_id,
        target_date=pred.target_date,
        prediction_horizon=pred.prediction_horizon,
        predicted_value=pred.predicted_value,
        lower_bound=pred.lower_bound,
        upper_bound=pred.upper_bound,
        actual_value=pred.actual_value,
        generated_at=pred.generated_at,
    )


def _to_anomaly_response(anom: BusinessAnomaly) -> BusinessAnomalyResponse:
    return BusinessAnomalyResponse(
        id=anom.id,
        restaurant_id=anom.restaurant_id,
        branch_id=anom.branch_id,
        anomaly_type=anom.anomaly_type,  # type: ignore[arg-type]
        metric_name=anom.metric_name,
        observed_value=anom.observed_value,
        expected_value=anom.expected_value,
        anomaly_score=anom.anomaly_score,
        severity=anom.severity,  # type: ignore[arg-type]
        detected_at=anom.detected_at,
        status=anom.status,  # type: ignore[arg-type]
        explanation=anom.explanation,
    )


def queue_training_run(
    session: Session,
    restaurant_id: UUID,
    payload: MlTrainingRunCreate,
) -> MlTrainingRunResponse:
    if payload.branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, payload.branch_id)
    run = MlTrainingRun(
        restaurant_id=restaurant_id,
        branch_id=payload.branch_id,
        dataset_import_id=payload.dataset_import_id,
        model_type=payload.model_type,
        algorithm=payload.algorithm,
        target_variable=TARGET_VARIABLE_MAP[payload.model_type],
        training_start_date=payload.training_start_date,
        training_end_date=payload.training_end_date,
        status="queued",
    )
    session.add(run)
    commit_session(session)
    session.refresh(run)
    return _to_run_response(run)


def _next_model_version(session: Session, restaurant_id: UUID, model_type: str) -> int:
    current = session.scalar(
        select(func.max(MlModelVersion.version)).where(
            MlModelVersion.restaurant_id == restaurant_id,
            MlModelVersion.model_type == model_type,
        )
    )
    return int(current or 0) + 1


def _build_lagged_timeseries_features(
    df: pd.DataFrame,
    group_cols: list[str],
    target_col: str,
) -> tuple[pd.DataFrame, list[str], dict[str, dict[str, int]]]:
    work = df.sort_values([*group_cols, "business_date"]).reset_index(drop=True)
    mappings: dict[str, dict[str, int]] = {}
    code_cols: list[str] = []
    for col in group_cols:
        uniq = sorted(work[col].astype(str).unique())
        cmap = {v: idx for idx, v in enumerate(uniq)}
        mappings[col] = cmap
        cname = f"{col}_code"
        work[cname] = work[col].astype(str).map(cmap).astype(int)
        code_cols.append(cname)

    grp = work.groupby(group_cols, sort=False)[target_col]
    work["lag_1"] = grp.shift(1)
    work["lag_7"] = grp.shift(7)
    work["lag_14"] = grp.shift(14)
    shifted = grp.shift(1)
    work["rolling_7_mean"] = (
        shifted.groupby([work[c] for c in group_cols], sort=False)
        .rolling(window=7, min_periods=3)
        .mean()
        .reset_index(level=list(range(len(group_cols))), drop=True)
    )
    work["rolling_14_mean"] = (
        shifted.groupby([work[c] for c in group_cols], sort=False)
        .rolling(window=14, min_periods=5)
        .mean()
        .reset_index(level=list(range(len(group_cols))), drop=True)
    )
    work["day_of_week"] = work["business_date"].dt.day_of_week
    work["is_weekend"] = (work["day_of_week"] >= 5).astype(int)
    work["month"] = work["business_date"].dt.month

    feature_cols = [
        "lag_1",
        "lag_7",
        "lag_14",
        "rolling_7_mean",
        "rolling_14_mean",
        "day_of_week",
        "is_weekend",
        "month",
        *code_cols,
    ]
    work = work.dropna(subset=[*feature_cols, target_col]).reset_index(drop=True)
    return work, feature_cols, mappings


def execute_training_run(
    session: Session,
    run_id: UUID,
    *,
    include_synthetic: bool = False,
    auto_activate: bool = False,
) -> MlTrainingRunResponse:
    run = session.scalar(select(MlTrainingRun).where(MlTrainingRun.id == run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training run not found.")

    run.status = "running"
    run.started_at = datetime.now(UTC)
    commit_session(session)

    try:
        mtype: MlModelType = run.model_type  # type: ignore[assignment]
        if mtype in ("sales_forecast", "menu_item_demand", "revenue_anomaly"):
            raw_df = _load_sales_dataframe(
                session,
                run.restaurant_id,
                branch_id=run.branch_id,
                start_date=run.training_start_date,
                end_date=run.training_end_date,
                include_synthetic=include_synthetic,
            )
            if raw_df.empty:
                run.status = "insufficient_data"
                run.error_message = "No historical sales records found for this selection."
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            if mtype == "revenue_anomaly":
                daily = (
                    raw_df.groupby(["branch_id", "business_date"], as_index=False)
                    .agg(
                        net_revenue=("net_revenue", "sum"),
                        order_count=("order_count", "sum"),
                        discount_amount=("discount_amount", "sum"),
                    )
                    .sort_values("business_date")
                )
                if daily["business_date"].nunique() < MIN_ANOMALY_DAYS:
                    run.status = "insufficient_data"
                    run.error_message = (
                        f"At least {MIN_ANOMALY_DAYS} distinct days required for anomaly detection."
                    )
                    run.completed_at = datetime.now(UTC)
                    commit_session(session)
                    return _to_run_response(run)

                X_anom = daily[["net_revenue", "order_count", "discount_amount"]].to_numpy(
                    dtype=float
                )
                iso = IsolationForest(contamination=0.1, random_state=42)
                preds = iso.fit_predict(X_anom)
                scores = -iso.score_samples(X_anom)
                median_rev = float(daily["net_revenue"].median())
                detected_count = 0
                for idx, flag in enumerate(preds):
                    if flag == -1:
                        row = daily.iloc[idx]
                        obs = Decimal(str(round(float(row["net_revenue"]), 4)))
                        exp = Decimal(str(round(median_rev, 4)))
                        score = Decimal(str(round(float(scores[idx]), 4)))
                        diff_pct = (
                            abs(float(obs) - median_rev) / median_rev * 100
                            if median_rev > 0
                            else 0.0
                        )
                        severity = "high" if diff_pct >= 50 else "medium"
                        session.add(
                            BusinessAnomaly(
                                restaurant_id=run.restaurant_id,
                                branch_id=run.branch_id,
                                anomaly_type="revenue_anomaly",
                                metric_name="daily_net_revenue",
                                observed_value=obs,
                                expected_value=exp,
                                anomaly_score=score,
                                severity=severity,
                                explanation=(
                                    f"Daily net revenue {obs} deviated {diff_pct:.1f}% from "
                                    f"median {exp} on {row['business_date'].date()}."
                                ),
                            )
                        )
                        detected_count += 1
                run.training_rows = len(daily)
                run.status = "completed"
                run.metrics_json = {
                    "anomalies_detected": detected_count,
                    "days_analyzed": len(daily),
                }
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            if mtype == "sales_forecast":
                agg_df = (
                    raw_df.groupby(["branch_id", "business_date"], as_index=False)
                    .agg(net_revenue=("net_revenue", "sum"))
                    .reset_index(drop=True)
                )
                group_cols = ["branch_id"]
                target_col = "net_revenue"
                entity_type = "restaurant_sales"
            else:
                agg_df = (
                    raw_df.groupby(["branch_id", "item_name", "business_date"], as_index=False)
                    .agg(quantity_sold=("quantity_sold", "sum"))
                    .reset_index(drop=True)
                )
                group_cols = ["branch_id", "item_name"]
                target_col = "quantity_sold"
                entity_type = "menu_item"

            if agg_df["business_date"].nunique() < MIN_FORECAST_DAYS:
                run.status = "insufficient_data"
                run.error_message = (
                    f"At least {MIN_FORECAST_DAYS} distinct days of sales history are required."
                )
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            feat_df, feature_cols, mappings = _build_lagged_timeseries_features(
                agg_df, group_cols, target_col
            )
            if feat_df["business_date"].nunique() < 6:
                run.status = "insufficient_data"
                run.error_message = (
                    "Insufficient post-lag rows for chronological train/val/test split."
                )
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            train_df, val_df, test_df = chronological_date_split(feat_df)
            X_train, y_train = (
                train_df[feature_cols].to_numpy(),
                train_df[target_col].to_numpy(dtype=float),
            )
            X_val, y_val = val_df[feature_cols].to_numpy(), val_df[target_col].to_numpy(dtype=float)
            X_test, y_test = (
                test_df[feature_cols].to_numpy(),
                test_df[target_col].to_numpy(dtype=float),
            )

            model = _build_regressor(run.algorithm)
            model.fit(X_train, y_train)
            val_pred = np.clip(model.predict(X_val), 0.0, None)
            test_pred = np.clip(model.predict(X_test), 0.0, None)
            baseline_pred = test_df["lag_7"].to_numpy(dtype=float)

            val_metrics = compute_metrics(y_val, val_pred)
            test_metrics = compute_metrics(y_test, test_pred)
            baseline_metrics = compute_metrics(y_test, baseline_pred)

            version_num = _next_model_version(session, run.restaurant_id, mtype)
            model_id = uuid4()
            artifact_blob = _serialize_artifact(
                {
                    "model": model,
                    "model_type": mtype,
                    "entity_type": entity_type,
                    "feature_columns": feature_cols,
                    "group_cols": group_cols,
                    "target_col": target_col,
                    "mappings": mappings,
                    "history": agg_df.to_dict(orient="records"),
                    "test_rmse": test_metrics["rmse"],
                }
            )
            mv = MlModelVersion(
                id=model_id,
                restaurant_id=run.restaurant_id,
                model_name=f"{mtype}_v{version_num}",
                model_type=mtype,
                algorithm=run.algorithm,
                version=version_num,
                target_variable=target_col,
                feature_columns_json=feature_cols,
                hyperparameters_json={"algorithm": run.algorithm},
                evaluation_metrics_json={
                    "validation": val_metrics,
                    "test": test_metrics,
                    "baseline_lag7_test": baseline_metrics,
                },
                artifact_uri=f"db://ml_model_versions/{model_id}",
                artifact_blob=artifact_blob,
                training_run_id=run.id,
                model_status="candidate",
            )
            session.add(mv)
            run.training_rows = len(train_df)
            run.validation_rows = len(val_df)
            run.test_rows = len(test_df)
            run.metrics_json = mv.evaluation_metrics_json
            run.status = "completed"
            run.completed_at = datetime.now(UTC)
            commit_session(session)

            if auto_activate:
                activate_model_version(session, run.restaurant_id, mv.id)
            return _to_run_response(run)

        if mtype in ("inventory_consumption", "inventory_anomaly"):
            inv_df = _load_inventory_dataframe(
                session,
                run.restaurant_id,
                branch_id=run.branch_id,
                start_date=run.training_start_date,
                end_date=run.training_end_date,
                include_synthetic=include_synthetic,
            )
            recipe_count = (
                session.scalar(
                    select(func.count())
                    .select_from(RecipeIngredient)
                    .where(RecipeIngredient.restaurant_id == run.restaurant_id)
                )
                or 0
            )
            if inv_df.empty or inv_df["business_date"].nunique() < MIN_INVENTORY_DAYS:
                run.status = "insufficient_data"
                run.error_message = (
                    f"At least {MIN_INVENTORY_DAYS} days of inventory consumption data "
                    f"(and recipe mappings; found {recipe_count} recipe lines) are required."
                )
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            if mtype == "inventory_anomaly":
                detected = 0
                for ing_name, grp in inv_df.groupby("ingredient_name"):
                    med_waste = float(grp["wasted_quantity"].median())
                    std_waste = float(grp["wasted_quantity"].std() or 0.0)
                    for _, row in grp.iterrows():
                        w = float(row["wasted_quantity"])
                        c = float(row["closing_quantity"])
                        if c <= 0 or (std_waste > 0 and w > med_waste + 2.5 * std_waste):
                            reason = (
                                f"Stockout detected (closing_quantity={c}) for {ing_name}"
                                if c <= 0
                                else f"Abnormal waste {w} vs median {med_waste:.2f} for {ing_name}"
                            )
                            session.add(
                                BusinessAnomaly(
                                    restaurant_id=run.restaurant_id,
                                    branch_id=run.branch_id,
                                    anomaly_type="inventory_anomaly",
                                    metric_name="stock_and_waste",
                                    observed_value=Decimal(str(round(w if c > 0 else c, 4))),
                                    expected_value=Decimal(str(round(med_waste, 4))),
                                    anomaly_score=Decimal("1.0"),
                                    severity="high" if c <= 0 else "medium",
                                    explanation=reason,
                                )
                            )
                            detected += 1
                run.training_rows = len(inv_df)
                run.status = "completed"
                run.metrics_json = {"anomalies_detected": detected}
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            feat_df, feature_cols, mappings = _build_lagged_timeseries_features(
                inv_df, ["branch_id", "ingredient_name"], "consumed_quantity"
            )
            if feat_df["business_date"].nunique() < 6:
                run.status = "insufficient_data"
                run.error_message = "Insufficient post-lag inventory rows for chronological split."
                run.completed_at = datetime.now(UTC)
                commit_session(session)
                return _to_run_response(run)

            train_df, val_df, test_df = chronological_date_split(feat_df)
            model = _build_regressor(run.algorithm)
            model.fit(
                train_df[feature_cols].to_numpy(),
                train_df["consumed_quantity"].to_numpy(dtype=float),
            )
            val_pred = np.clip(model.predict(val_df[feature_cols].to_numpy()), 0.0, None)
            test_pred = np.clip(model.predict(test_df[feature_cols].to_numpy()), 0.0, None)
            val_metrics = compute_metrics(
                val_df["consumed_quantity"].to_numpy(dtype=float), val_pred
            )
            test_metrics = compute_metrics(
                test_df["consumed_quantity"].to_numpy(dtype=float), test_pred
            )

            version_num = _next_model_version(session, run.restaurant_id, mtype)
            model_id = uuid4()
            mv = MlModelVersion(
                id=model_id,
                restaurant_id=run.restaurant_id,
                model_name=f"{mtype}_v{version_num}",
                model_type=mtype,
                algorithm=run.algorithm,
                version=version_num,
                target_variable="consumed_quantity",
                feature_columns_json=feature_cols,
                hyperparameters_json={"algorithm": run.algorithm},
                evaluation_metrics_json={"validation": val_metrics, "test": test_metrics},
                artifact_uri=f"db://ml_model_versions/{model_id}",
                artifact_blob=_serialize_artifact(
                    {
                        "model": model,
                        "model_type": mtype,
                        "entity_type": "ingredient",
                        "feature_columns": feature_cols,
                        "group_cols": ["branch_id", "ingredient_name"],
                        "target_col": "consumed_quantity",
                        "mappings": mappings,
                        "history": inv_df.to_dict(orient="records"),
                        "test_rmse": test_metrics["rmse"],
                    }
                ),
                training_run_id=run.id,
                model_status="candidate",
            )
            session.add(mv)
            run.training_rows = len(train_df)
            run.validation_rows = len(val_df)
            run.test_rows = len(test_df)
            run.metrics_json = mv.evaluation_metrics_json
            run.status = "completed"
            run.completed_at = datetime.now(UTC)
            commit_session(session)
            if auto_activate:
                activate_model_version(session, run.restaurant_id, mv.id)
            return _to_run_response(run)

        # menu_performance
        perf = analyze_menu_performance(session, run.restaurant_id, branch_id=run.branch_id)
        run.training_rows = len(perf.items)
        run.status = "completed"
        run.metrics_json = {
            "items_analyzed": len(perf.items),
            "total_revenue": str(perf.total_revenue),
        }
        run.completed_at = datetime.now(UTC)
        commit_session(session)
        return _to_run_response(run)

    except Exception as exc:
        session.rollback()
        logger.exception("ML training run %s failed", run_id)
        run_ref = session.scalar(select(MlTrainingRun).where(MlTrainingRun.id == run_id))
        if run_ref is not None:
            run_ref.status = "failed"
            run_ref.error_message = str(exc)[:500]
            run_ref.completed_at = datetime.now(UTC)
            commit_session(session)
            return _to_run_response(run_ref)
        raise


def activate_model_version(
    session: Session, restaurant_id: UUID, model_id: UUID
) -> MlModelVersionResponse:
    mv = session.scalar(
        select(MlModelVersion).where(
            MlModelVersion.id == model_id,
            MlModelVersion.restaurant_id == restaurant_id,
        )
    )
    if mv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found."
        )
    if mv.model_status == "failed" or not mv.artifact_blob:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only successfully trained models with durable artifacts can be activated.",
        )
    existing_active = session.scalars(
        select(MlModelVersion).where(
            MlModelVersion.restaurant_id == restaurant_id,
            MlModelVersion.model_type == mv.model_type,
            MlModelVersion.model_status == "active",
            MlModelVersion.id != mv.id,
        )
    ).all()
    for old in existing_active:
        old.model_status = "archived"
    mv.model_status = "active"
    commit_session(session)
    session.refresh(mv)
    return _to_model_response(mv)


def generate_ml_forecasts(
    session: Session,
    restaurant_id: UUID,
    *,
    model_type: str,
    horizon_days: int = 7,
    branch_id: UUID | None = None,
) -> list[MlPredictionResponse]:
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    mv = session.scalar(
        select(MlModelVersion).where(
            MlModelVersion.restaurant_id == restaurant_id,
            MlModelVersion.model_type == model_type,
            MlModelVersion.model_status == "active",
        )
    )
    if mv is None or not mv.artifact_blob:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active trained model found for '{model_type}'.",
        )

    artifact = _deserialize_artifact(mv.artifact_blob)
    model = artifact["model"]
    group_cols: list[str] = artifact["group_cols"]
    target_col: str = artifact["target_col"]
    mappings: dict[str, dict[str, int]] = artifact["mappings"]
    entity_type: str = artifact["entity_type"]
    rmse = float(artifact.get("test_rmse", 0.0))

    hist_df = pd.DataFrame(artifact["history"])
    hist_df["business_date"] = pd.to_datetime(hist_df["business_date"])
    if branch_id is not None:
        hist_df = hist_df[hist_df["branch_id"] == str(branch_id)]
        if hist_df.empty:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No historical series found for the requested branch in this model.",
            )

    created_preds: list[MlPrediction] = []
    for keys, grp in hist_df.groupby(group_cols):
        key_tuple = keys if isinstance(keys, tuple) else (keys,)
        grp_sorted = grp.sort_values("business_date")
        series = list(grp_sorted[target_col].astype(float))
        if len(series) < 14:
            continue
        last_date = grp_sorted["business_date"].max().date()
        codes = [
            mappings[col].get(str(val), 0) for col, val in zip(group_cols, key_tuple, strict=True)
        ]
        entity_id = str(key_tuple[-1])
        pred_branch_id = UUID(str(key_tuple[0])) if key_tuple[0] != "restaurant" else branch_id

        for step in range(1, horizon_days + 1):
            tdate = last_date + timedelta(days=step)
            dow = tdate.weekday()
            row = np.array(
                [
                    [
                        series[-1],
                        series[-7],
                        series[-14],
                        float(np.mean(series[-7:])),
                        float(np.mean(series[-14:])),
                        dow,
                        1 if dow >= 5 else 0,
                        tdate.month,
                        *codes,
                    ]
                ],
                dtype=float,
            )
            yhat = float(max(0.0, model.predict(row)[0]))
            lower = max(0.0, yhat - 1.96 * rmse)
            upper = yhat + 1.96 * rmse
            series.append(yhat)
            pred = MlPrediction(
                restaurant_id=restaurant_id,
                branch_id=pred_branch_id,
                model_version_id=mv.id,
                entity_type=entity_type,
                entity_id=entity_id,
                target_date=tdate,
                prediction_horizon=step,
                predicted_value=Decimal(str(round(yhat, 4))),
                lower_bound=Decimal(str(round(lower, 4))),
                upper_bound=Decimal(str(round(upper, 4))),
            )
            session.add(pred)
            created_preds.append(pred)

    commit_session(session)
    for p in created_preds:
        session.refresh(p)
    return [_to_prediction_response(p) for p in created_preds]


def list_training_runs(session: Session, restaurant_id: UUID) -> list[MlTrainingRunResponse]:
    runs = session.scalars(
        select(MlTrainingRun)
        .where(MlTrainingRun.restaurant_id == restaurant_id)
        .order_by(MlTrainingRun.created_at.desc())
    ).all()
    return [_to_run_response(r) for r in runs]


def get_training_run(session: Session, restaurant_id: UUID, run_id: UUID) -> MlTrainingRunResponse:
    run = session.scalar(
        select(MlTrainingRun).where(
            MlTrainingRun.id == run_id,
            MlTrainingRun.restaurant_id == restaurant_id,
        )
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training run not found.")
    return _to_run_response(run)


def list_model_versions(session: Session, restaurant_id: UUID) -> list[MlModelVersionResponse]:
    models = session.scalars(
        select(MlModelVersion)
        .where(MlModelVersion.restaurant_id == restaurant_id)
        .order_by(MlModelVersion.created_at.desc())
    ).all()
    return [_to_model_response(m) for m in models]


def list_predictions(
    session: Session, restaurant_id: UUID, *, limit: int = 100
) -> list[MlPredictionResponse]:
    preds = session.scalars(
        select(MlPrediction)
        .where(MlPrediction.restaurant_id == restaurant_id)
        .order_by(MlPrediction.target_date.asc(), MlPrediction.generated_at.desc())
        .limit(limit)
    ).all()
    return [_to_prediction_response(p) for p in preds]


def compare_predictions_with_actuals(
    session: Session, restaurant_id: UUID
) -> list[MlPredictionComparisonResponse]:
    preds = session.scalars(
        select(MlPrediction)
        .where(MlPrediction.restaurant_id == restaurant_id)
        .order_by(MlPrediction.target_date.asc())
    ).all()
    results: list[MlPredictionComparisonResponse] = []
    for p in preds:
        actual: Decimal | None = p.actual_value
        if actual is None and p.entity_type == "restaurant_sales":
            val = session.scalar(
                select(func.sum(TrainingSalesDaily.net_revenue)).where(
                    TrainingSalesDaily.restaurant_id == restaurant_id,
                    TrainingSalesDaily.business_date == p.target_date,
                )
            )
            if val is not None:
                actual = Decimal(str(val))
                p.actual_value = actual
        elif actual is None and p.entity_type == "menu_item":
            val = session.scalar(
                select(func.sum(TrainingSalesDaily.quantity_sold)).where(
                    TrainingSalesDaily.restaurant_id == restaurant_id,
                    TrainingSalesDaily.business_date == p.target_date,
                    TrainingSalesDaily.item_name == p.entity_id,
                )
            )
            if val is not None:
                actual = Decimal(str(val))
                p.actual_value = actual
        abs_err = abs(p.predicted_value - actual) if actual is not None else None
        pct_err = (
            (abs_err / actual * Decimal("100")).quantize(Decimal("0.01"))
            if abs_err is not None and actual is not None and actual > 0
            else None
        )
        results.append(
            MlPredictionComparisonResponse(
                prediction_id=p.id,
                target_date=p.target_date,
                entity_type=p.entity_type,
                entity_id=p.entity_id,
                predicted_value=p.predicted_value,
                actual_value=actual,
                absolute_error=abs_err,
                percentage_error=pct_err,
            )
        )
    commit_session(session)
    return results


def list_anomalies(session: Session, restaurant_id: UUID) -> list[BusinessAnomalyResponse]:
    rows = session.scalars(
        select(BusinessAnomaly)
        .where(BusinessAnomaly.restaurant_id == restaurant_id)
        .order_by(BusinessAnomaly.detected_at.desc())
    ).all()
    return [_to_anomaly_response(r) for r in rows]


def update_anomaly_status(
    session: Session,
    restaurant_id: UUID,
    anomaly_id: UUID,
    next_status: str,
) -> BusinessAnomalyResponse:
    anom = session.scalar(
        select(BusinessAnomaly).where(
            BusinessAnomaly.id == anomaly_id,
            BusinessAnomaly.restaurant_id == restaurant_id,
        )
    )
    if anom is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business anomaly was not found for this restaurant.",
        )
    anom.status = next_status
    commit_session(session)
    session.refresh(anom)
    return _to_anomaly_response(anom)


def analyze_menu_performance(
    session: Session, restaurant_id: UUID, *, branch_id: UUID | None = None
) -> MenuPerformanceAnalysisResponse:
    df = _load_sales_dataframe(session, restaurant_id, branch_id=branch_id)
    if df.empty:
        return MenuPerformanceAnalysisResponse(
            restaurant_id=restaurant_id,
            branch_id=branch_id,
            total_revenue=Decimal("0"),
            total_quantity=Decimal("0"),
            items=[],
        )

    # Map recipe cost per menu item from PostgreSQL
    cost_rows = session.execute(
        select(
            MenuItem.name,
            MenuCategory.name,
            func.coalesce(func.sum(RecipeIngredient.quantity * Ingredient.unit_cost), 0),
        )
        .outerjoin(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .outerjoin(
            RecipeIngredient,
            (RecipeIngredient.restaurant_id == MenuItem.restaurant_id)
            & (RecipeIngredient.menu_item_id == MenuItem.id),
        )
        .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(MenuItem.restaurant_id == restaurant_id)
        .group_by(MenuItem.id, MenuItem.name, MenuCategory.name)
    ).all()
    cost_map = {str(name).lower(): (cat, Decimal(str(c))) for name, cat, c in cost_rows}

    grouped = df.groupby("item_name", as_index=False).agg(
        sales_quantity=("quantity_sold", "sum"),
        revenue=("net_revenue", "sum"),
    )
    total_qty = Decimal(str(round(float(grouped["sales_quantity"].sum()), 4)))
    total_rev = Decimal(str(round(float(grouped["revenue"].sum()), 4)))
    items: list[MenuPerformanceItem] = []
    for _, row in grouped.sort_values("revenue", ascending=False).iterrows():
        iname = str(row["item_name"])
        qty = Decimal(str(round(float(row["sales_quantity"]), 4)))
        rev = Decimal(str(round(float(row["revenue"]), 4)))
        cat, unit_cost = cost_map.get(iname.lower(), (None, Decimal("0")))
        est_cost = (unit_cost * qty).quantize(Decimal("0.0001"))
        margin = rev - est_cost
        share = (qty / total_qty).quantize(Decimal("0.0001")) if total_qty > 0 else Decimal("0")
        items.append(
            MenuPerformanceItem(
                item_name=iname,
                category=cat,
                sales_quantity=qty,
                revenue=rev,
                estimated_cost=est_cost,
                contribution_margin=margin,
                popularity_share=share,
            )
        )
    return MenuPerformanceAnalysisResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        total_revenue=total_rev,
        total_quantity=total_qty,
        items=items,
    )
