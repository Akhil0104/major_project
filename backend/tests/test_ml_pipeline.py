from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agents.copilot import CopilotState, retrieve_sales_evidence
from app.api.dependencies import get_db
from app.db.models import (
    DatasetImport,
    DataSource,
    MlModelVersion,
    TrainingInventoryDaily,
    TrainingSalesDaily,
)
from app.main import app
from app.schemas.ml import MlTrainingRunCreate
from app.services.ml_pipeline import (
    chronological_date_split,
    execute_training_run,
    queue_training_run,
)


def _register_and_create_restaurant(client: TestClient, email: str, name: str) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    rest = client.post(
        "/api/v1/restaurants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "timezone": "UTC", "currency": "USD"},
    )
    assert rest.status_code == 201
    return token, rest.json()["id"]


def _seed_sales_history(
    session,
    restaurant_id: UUID,
    user_id: UUID,
    *,
    days: int = 45,
    spike_last_day: bool = False,
) -> None:
    ds = DataSource(
        restaurant_id=restaurant_id,
        source_name="ML Test Sales Source",
        source_type="csv_upload",
        configuration_metadata={},
        created_by=user_id,
        is_synthetic=False,
    )
    session.add(ds)
    session.flush()
    imp = DatasetImport(
        restaurant_id=restaurant_id,
        data_source_id=ds.id,
        created_by=user_id,
        dataset_type="sales",
        filename="ml_sales.csv",
        file_hash=f"hash-{restaurant_id}",
        file_size=1024,
        file_type="csv",
        status="completed",
        total_rows=days,
        accepted_rows=days,
        rejected_rows=0,
    )
    session.add(imp)
    session.flush()

    start = date(2026, 10, 1)
    for offset in range(days):
        bdate = start + timedelta(days=offset)
        qty = Decimal("10") + Decimal(str(offset % 7))
        if spike_last_day and offset == days - 1:
            qty = Decimal("120")
        price = Decimal("15.00")
        net = qty * price
        session.add(
            TrainingSalesDaily(
                restaurant_id=restaurant_id,
                data_source_id=ds.id,
                import_id=imp.id,
                business_date=bdate,
                item_name="Signature Pasta",
                category="Mains",
                quantity_sold=qty,
                order_count=int(qty),
                gross_revenue=net,
                discount_amount=Decimal("0"),
                net_revenue=net,
                unit_price=price,
                source_record_hash=f"rec-{restaurant_id}-{offset}",
                is_synthetic=False,
            )
        )
    session.commit()


def test_chronological_split_has_no_date_overlap() -> None:
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(40)]
    df = pd.DataFrame({"business_date": dates, "net_revenue": list(range(40))})
    train_df, val_df, test_df = chronological_date_split(df)

    assert train_df["business_date"].max() < val_df["business_date"].min()
    assert val_df["business_date"].max() < test_df["business_date"].min()
    assert len(train_df) + len(val_df) + len(test_df) == 40


def test_sales_forecast_training_activation_prediction_and_copilot_evidence(
    client: TestClient,
) -> None:
    token, restaurant_id = _register_and_create_restaurant(
        client, "ml-sales@example.com", "ML Bistro"
    )
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    user_id = UUID(me.json()["id"])
    rest_uuid = UUID(restaurant_id)

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)
    _seed_sales_history(session, rest_uuid, user_id, days=45, spike_last_day=True)

    # Start & execute sales_forecast training run
    queued = queue_training_run(
        session,
        rest_uuid,
        MlTrainingRunCreate(model_type="sales_forecast", algorithm="hist_gradient_boosting"),
    )
    run_res = execute_training_run(session, queued.id, auto_activate=False)
    assert run_res.status == "completed"
    assert run_res.training_rows > 0
    assert run_res.validation_rows > 0
    assert run_res.test_rows > 0
    assert run_res.metrics_json is not None
    assert "mae" in run_res.metrics_json["test"]
    assert "baseline_lag7_test" in run_res.metrics_json

    # Durable artifact stored in PostgreSQL
    models_resp = client.get(f"/api/v1/restaurants/{restaurant_id}/ml/models", headers=headers)
    assert models_resp.status_code == 200
    model_id = models_resp.json()[0]["id"]
    mv = session.scalar(select(MlModelVersion).where(MlModelVersion.id == UUID(model_id)))
    assert mv is not None and mv.artifact_blob is not None and len(mv.artifact_blob) > 0

    # Activate model and generate 7-day forecasts
    act = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ml/models/{model_id}/activate",
        headers=headers,
    )
    assert act.status_code == 200
    assert act.json()["model_status"] == "active"

    fc = client.post(
        f"/api/v1/restaurants/{restaurant_id}/ml/forecasts",
        headers=headers,
        json={"model_type": "sales_forecast", "horizon_days": 7},
    )
    assert fc.status_code == 200
    assert len(fc.json()) == 7

    comp = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ml/predictions/compare",
        headers=headers,
    )
    assert comp.status_code == 200
    assert len(comp.json()) == 7

    # Revenue anomaly detection
    anom_run = queue_training_run(
        session,
        rest_uuid,
        MlTrainingRunCreate(model_type="revenue_anomaly", algorithm="isolation_forest"),
    )
    anom_res = execute_training_run(session, anom_run.id)
    assert anom_res.status == "completed"
    anomalies = client.get(f"/api/v1/restaurants/{restaurant_id}/ml/anomalies", headers=headers)
    assert anomalies.status_code == 200
    assert len(anomalies.json()) >= 1

    # Menu performance analysis
    perf = client.get(
        f"/api/v1/restaurants/{restaurant_id}/ml/menu-performance",
        headers=headers,
    )
    assert perf.status_code == 200
    assert len(perf.json()["items"]) == 1
    assert perf.json()["items"][0]["item_name"] == "Signature Pasta"

    # LangGraph agent retrieves ML models, predictions, and anomalies
    session.expire_all()
    state: CopilotState = {
        "question": "What is my sales forecast and any anomalies?",
        "history": [],
        "restaurant_id": rest_uuid,
        "branch_id": None,
        "start_date": date(2026, 10, 1),
        "end_date": date(2026, 11, 20),
        "evidence": {},
        "answer": "",
    }
    ev = retrieve_sales_evidence(session, state)["evidence"]
    assert "ml" in ev["domains"]
    assert len(ev["ml_models"]) == 1
    assert len(ev["ml_predictions"]) == 7
    assert len(ev["business_anomalies"]) >= 1
    session_gen.close()


def test_inventory_consumption_insufficient_data_and_tenant_isolation(
    client: TestClient,
) -> None:
    token_a, rest_a = _register_and_create_restaurant(client, "ml-a@example.com", "Rest A")
    token_b, _ = _register_and_create_restaurant(client, "ml-b@example.com", "Rest B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    session_gen = app.dependency_overrides[get_db]()
    session = next(session_gen)

    # Without inventory consumption data, run must report insufficient_data
    run = queue_training_run(
        session,
        UUID(rest_a),
        MlTrainingRunCreate(model_type="inventory_consumption", algorithm="ridge"),
    )
    res = execute_training_run(session, run.id)
    assert res.status == "insufficient_data"

    # Tenant B cannot access Tenant A's training run
    assert (
        client.get(
            f"/api/v1/restaurants/{rest_a}/ml/training-runs/{run.id}",
            headers=headers_b,
        ).status_code
        == 404
    )

    # Seed 25 days of inventory consumption and verify training succeeds
    me = client.get("/api/v1/auth/me", headers=headers_a)
    user_id = UUID(me.json()["id"])
    ds = DataSource(
        restaurant_id=UUID(rest_a),
        source_name="Inv Source",
        source_type="csv_upload",
        configuration_metadata={},
        created_by=user_id,
    )
    session.add(ds)
    session.flush()
    imp = DatasetImport(
        restaurant_id=UUID(rest_a),
        data_source_id=ds.id,
        created_by=user_id,
        dataset_type="inventory",
        filename="inv.csv",
        file_hash="inv-hash",
        file_size=512,
        file_type="csv",
        status="completed",
        total_rows=25,
        accepted_rows=25,
        rejected_rows=0,
    )
    session.add(imp)
    session.flush()
    for offset in range(25):
        session.add(
            TrainingInventoryDaily(
                restaurant_id=UUID(rest_a),
                data_source_id=ds.id,
                import_id=imp.id,
                business_date=date(2026, 10, 1) + timedelta(days=offset),
                ingredient_name="Tomatoes",
                opening_quantity=Decimal("20"),
                received_quantity=Decimal("5"),
                consumed_quantity=Decimal("8") + Decimal(str(offset % 3)),
                wasted_quantity=Decimal("0.5"),
                closing_quantity=Decimal("16.5"),
                unit="kg",
                unit_cost=Decimal("2.50"),
                source_record_hash=f"inv-{offset}",
                is_synthetic=False,
            )
        )
    session.commit()

    inv_run = queue_training_run(
        session,
        UUID(rest_a),
        MlTrainingRunCreate(model_type="inventory_consumption", algorithm="ridge"),
    )
    inv_res = execute_training_run(session, inv_run.id, auto_activate=True)
    assert inv_res.status == "completed"
    session_gen.close()
