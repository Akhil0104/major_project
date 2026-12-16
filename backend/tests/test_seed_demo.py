import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import models  # noqa: F401
from app.db.base import Base
from scripts.seed_demo import DEMO_RESTAURANT_NAME, seed_demo_data


@pytest.fixture
def isolated_session():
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


def test_seed_demo_data_is_idempotent_and_safe(isolated_session):
    first = seed_demo_data(isolated_session)
    assert first["status"] == "seeded"
    assert first["branches"] == 2
    assert first["sales_lines"] == 28

    second = seed_demo_data(isolated_session)
    assert second["status"] == "already_seeded"
    assert second["restaurant_id"] == first["restaurant_id"]

    reseeded = seed_demo_data(isolated_session, reset=True)
    assert reseeded["status"] == "seeded"
    assert reseeded["restaurant_id"] != first["restaurant_id"]


def test_seed_demo_refuses_production_env(isolated_session, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="Refusing to run demo seeder"):
        seed_demo_data(isolated_session)
    assert DEMO_RESTAURANT_NAME
