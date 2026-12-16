from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.models import Restaurant, RestaurantMembership, Role, User
from app.services.analytics import calculate_sales_analytics, calculate_sales_summary
from app.services.forecast import build_demand_forecast
from app.services.intelligence import build_intelligence_radar
from app.services.inventory import get_branch_inventory
from app.services.menu import calculate_menu_profitability
from app.services.procurement_analytics import get_procurement_analytics
from app.services.waste import calculate_waste_summary
from scripts.seed_demo_workspace import (
    DEMO_RESTAURANT_NAME,
    assert_safe_demo_environment,
    resolve_demo_credentials,
    seed_spice_and_ember_workspace,
)


@pytest.fixture
def demo_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_seed_demo_workspace_safety_guards(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="non-local environment"):
        assert_safe_demo_environment("sqlite://")

    monkeypatch.setenv("ENVIRONMENT", "development")
    with pytest.raises(RuntimeError, match="non-local database host"):
        assert_safe_demo_environment("postgresql+psycopg://user:pw@prod-db.example.com:5432/bizmind")

    assert_safe_demo_environment("postgresql+psycopg://user:pw@localhost:5432/bizmind")

    monkeypatch.delenv("BIZMIND_DEMO_EMAIL", raising=False)
    monkeypatch.delenv("BIZMIND_DEMO_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="BIZMIND_DEMO_EMAIL"):
        resolve_demo_credentials()


def test_seed_demo_workspace_idempotency_tenant_isolation_and_service_outputs(demo_session):
    # Create an unrelated genuine restaurant to verify reset never deletes other tenants
    demo_session.add(Role(key="owner", name="Owner", permissions=["*"]))
    other_user = User(email="real.owner@tenant.local", password_hash="hashed")
    demo_session.add(other_user)
    demo_session.flush()
    other_rest = Restaurant(name="Genuine Tenant Bistro", timezone="UTC", currency="USD")
    demo_session.add(other_rest)
    demo_session.flush()
    demo_session.add(
        RestaurantMembership(user_id=other_user.id, restaurant_id=other_rest.id, role="owner")
    )
    demo_session.commit()

    ref_today = datetime.now(UTC).date()
    first = seed_spice_and_ember_workspace(
        demo_session,
        demo_email="demo.owner@spice.local",
        demo_password="LocalDemoPass123!",
        database_url="sqlite://",
        reference_date=ref_today,
    )
    demo_session.commit()

    assert first["status"] == "seeded"
    assert first["restaurant_name"] == DEMO_RESTAURANT_NAME
    assert first["branches"] == 2
    assert first["orders"] == 60
    assert first["sales_lines"] == 240

    # Idempotent re-run leaves records untouched
    second = seed_spice_and_ember_workspace(
        demo_session,
        demo_email="demo.owner@spice.local",
        demo_password="LocalDemoPass123!",
        database_url="sqlite://",
        reference_date=ref_today,
    )
    assert second["status"] == "already_seeded"
    assert second["restaurant_id"] == first["restaurant_id"]

    rest_id = UUID(str(first["restaurant_id"]))
    demo_user = demo_session.scalar(select(User).where(User.email == "demo.owner@spice.local"))
    assert demo_user is not None

    start_date = ref_today - timedelta(days=29)

    # Verify Dashboard / Sales summary & Analytics
    summary = calculate_sales_summary(demo_session, rest_id, start_date, ref_today)
    assert summary is not None
    assert summary.sales_line_count == 240
    assert Decimal(summary.revenue) > 0

    analytics = calculate_sales_analytics(
        demo_session, rest_id, start_date, ref_today, granularity="daily"
    )
    assert analytics.completed_orders == 60
    assert len(analytics.branch_comparison) == 2

    # Verify all 4 Menu Engineering quadrants
    profitability = calculate_menu_profitability(demo_session, rest_id, start_date, ref_today)
    assert profitability.quadrant_counts.get("star") == 1
    assert profitability.quadrant_counts.get("plowhorse") == 1
    assert profitability.quadrant_counts.get("puzzle") == 1
    assert profitability.quadrant_counts.get("dog") == 1

    # Verify Demand Forecasting sufficiency (28+ days across 2 branches)
    run, points, _mae, _rmse = build_demand_forecast(
        demo_session, rest_id, demo_user.id, horizon_days=7
    )
    assert run.status == "ready"
    assert len(points) > 0

    # Verify Inventory low-stock alerts
    inv_summary = get_branch_inventory(demo_session, rest_id)
    assert inv_summary.low_stock_count >= 2

    # Verify Procurement & Waste & Intelligence Radar
    proc = get_procurement_analytics(demo_session, rest_id)
    assert proc.open_po_count >= 1
    waste = calculate_waste_summary(demo_session, rest_id, start_date, ref_today)
    assert len(waste.items) == 2

    radar = build_intelligence_radar(demo_session, rest_id, start_date, ref_today)
    assert radar.critical_count >= 1

    # Verify --reset-demo deletes ONLY Spice & Ember Kitchen, leaving Genuine Tenant Bistro intact
    reseeded = seed_spice_and_ember_workspace(
        demo_session,
        demo_email="demo.owner@spice.local",
        demo_password="LocalDemoPass123!",
        database_url="sqlite://",
        reset_demo=True,
        reference_date=ref_today,
    )
    demo_session.commit()
    assert reseeded["status"] == "seeded"
    assert reseeded["restaurant_id"] != first["restaurant_id"]
    still_there = demo_session.scalar(
        select(Restaurant).where(Restaurant.id == other_rest.id)
    )
    assert still_there is not None
