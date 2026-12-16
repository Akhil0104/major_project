import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings

TEST_DATABASE_URL = os.environ.get("BIZMIND_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="Set BIZMIND_TEST_DATABASE_URL to run PostgreSQL migration integration tests.",
    ),
]


def test_postgresql_migrations_upgrade_match_metadata_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert TEST_DATABASE_URL is not None
    base_url = make_url(TEST_DATABASE_URL)
    if not base_url.drivername.startswith("postgresql"):
        pytest.fail("BIZMIND_TEST_DATABASE_URL must use PostgreSQL.")

    schema = f"bizmind_migration_test_{uuid4().hex}"
    admin_engine = create_engine(base_url)
    try:
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))

        migration_url = base_url.update_query_dict(
            {"options": f"-csearch_path={schema}"}
        )
        monkeypatch.setenv(
            "DATABASE_URL",
            migration_url.render_as_string(hide_password=False),
        )
        get_settings.cache_clear()

        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        command.upgrade(config, "head")
        command.check(config)
        command.downgrade(config, "base")
    finally:
        get_settings.cache_clear()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()
