from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Ingredient, MenuItem, Recipe, RecipeIngredient, Restaurant
from app.db.session import DatabaseConfigurationError, commit_session, get_db


@pytest.fixture
def database_session():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def create_restaurant(name: str) -> Restaurant:
    return Restaurant(
        id=uuid4(),
        name=name,
        timezone="UTC",
        currency="USD",
        created_at=datetime.now(UTC),
    )


def test_recipe_cannot_reference_an_ingredient_from_another_restaurant(
    database_session: Session,
) -> None:
    restaurant_a = create_restaurant("Restaurant A")
    restaurant_b = create_restaurant("Restaurant B")
    database_session.add_all([restaurant_a, restaurant_b])
    database_session.flush()

    item = MenuItem(
        restaurant_id=restaurant_a.id,
        name="Soup",
        selling_price=Decimal("10"),
    )
    ingredient = Ingredient(
        restaurant_id=restaurant_b.id,
        name="Stock",
        unit="l",
        unit_cost=Decimal("2"),
        current_stock=Decimal("5"),
    )
    database_session.add_all([item, ingredient])
    database_session.flush()
    database_session.add(Recipe(restaurant_id=restaurant_a.id, menu_item_id=item.id))
    database_session.flush()
    database_session.add(
        RecipeIngredient(
            restaurant_id=restaurant_a.id,
            menu_item_id=item.id,
            ingredient_id=ingredient.id,
            quantity=Decimal("1"),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()
    database_session.rollback()

    assert database_session.query(RecipeIngredient).count() == 0


def test_menu_item_has_at_most_one_recipe_header(database_session: Session) -> None:
    restaurant = create_restaurant("Restaurant")
    database_session.add(restaurant)
    database_session.flush()
    item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=Decimal("10"),
    )
    database_session.add(item)
    database_session.flush()
    database_session.add(Recipe(restaurant_id=restaurant.id, menu_item_id=item.id))
    database_session.flush()
    database_session.add(Recipe(restaurant_id=restaurant.id, menu_item_id=item.id))

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_ingredient_name_uniqueness_is_case_insensitive(database_session: Session) -> None:
    restaurant = create_restaurant("Restaurant")
    database_session.add(restaurant)
    database_session.flush()
    database_session.add(
        Ingredient(
            restaurant_id=restaurant.id,
            name="Olive Oil",
            unit="l",
            unit_cost=Decimal("5"),
            current_stock=Decimal("1"),
        )
    )
    database_session.flush()
    database_session.add(
        Ingredient(
            restaurant_id=restaurant.id,
            name="olive oil",
            unit="l",
            unit_cost=Decimal("5"),
            current_stock=Decimal("1"),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_commit_failure_rolls_back_and_propagates_database_error() -> None:
    session = Mock(spec=Session)
    session.commit.side_effect = SQLAlchemyError("write failed")

    with pytest.raises(SQLAlchemyError, match="write failed"):
        commit_session(session)

    session.rollback.assert_called_once_with()


def test_missing_database_configuration_is_reported_as_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import HTTPException

    import app.db.session as database_session

    def missing_factory():
        raise DatabaseConfigurationError("DATABASE_URL is not configured")

    monkeypatch.setattr(database_session, "get_session_factory", missing_factory)
    with pytest.raises(HTTPException) as error:
        next(get_db())

    assert error.value.status_code == 503
    assert error.value.detail == "Database is not configured."
