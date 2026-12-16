from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Branch, MenuCategory, MenuItem, Restaurant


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


def add_restaurant(session: Session, name: str) -> Restaurant:
    restaurant = Restaurant(
        id=uuid4(),
        name=name,
        timezone="UTC",
        currency="USD",
        created_at=datetime.now(UTC),
    )
    session.add(restaurant)
    session.flush()
    return restaurant


def test_branch_and_category_names_are_unique_per_restaurant_case_insensitively(
    database_session: Session,
) -> None:
    restaurant = add_restaurant(database_session, "BizMind Cafe")
    database_session.add(
        Branch(restaurant_id=restaurant.id, name="Downtown")
    )
    database_session.add(
        MenuCategory(restaurant_id=restaurant.id, name="Breakfast")
    )
    database_session.flush()

    database_session.add(Branch(restaurant_id=restaurant.id, name="downtown"))
    database_session.add(MenuCategory(restaurant_id=restaurant.id, name="breakfast"))

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_menu_category_cannot_be_attached_across_restaurant_boundary(
    database_session: Session,
) -> None:
    restaurant_a = add_restaurant(database_session, "Restaurant A")
    restaurant_b = add_restaurant(database_session, "Restaurant B")
    category_b = MenuCategory(restaurant_id=restaurant_b.id, name="Dessert")
    database_session.add(category_b)
    database_session.flush()

    database_session.add(
        MenuItem(
            restaurant_id=restaurant_a.id,
            category_id=category_b.id,
            name="Cake",
            selling_price=10,
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_menu_item_category_is_optional_for_existing_workflows(
    database_session: Session,
) -> None:
    restaurant = add_restaurant(database_session, "Restaurant")
    item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=5,
    )
    database_session.add(item)
    database_session.commit()

    assert item.category_id is None
