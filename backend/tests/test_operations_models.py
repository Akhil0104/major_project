from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import (
    Branch,
    Expense,
    ImportBatch,
    Ingredient,
    InventoryTransaction,
    MenuItem,
    Order,
    OrderItem,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    SaleLine,
    Supplier,
    User,
    WasteRecord,
)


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


def create_restaurant(session: Session, name: str) -> Restaurant:
    restaurant = Restaurant(
        name=name,
        timezone="UTC",
        currency="USD",
    )
    session.add(restaurant)
    session.flush()
    return restaurant


def test_order_cannot_reference_a_branch_from_another_restaurant(
    database_session: Session,
) -> None:
    restaurant_a = create_restaurant(database_session, "Restaurant A")
    restaurant_b = create_restaurant(database_session, "Restaurant B")
    branch_b = Branch(restaurant_id=restaurant_b.id, name="Branch B")
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch_b, user])
    database_session.flush()

    database_session.add(
        Order(
            restaurant_id=restaurant_a.id,
            branch_id=branch_b.id,
            created_by_id=user.id,
            business_date=date.today(),
            currency=restaurant_a.currency,
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_order_item_cannot_reference_a_menu_item_from_another_restaurant(
    database_session: Session,
) -> None:
    restaurant_a = create_restaurant(database_session, "Restaurant A")
    restaurant_b = create_restaurant(database_session, "Restaurant B")
    branch_a = Branch(restaurant_id=restaurant_a.id, name="Branch A")
    item_b = MenuItem(
        restaurant_id=restaurant_b.id,
        name="Menu item B",
        selling_price=Decimal("10"),
    )
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch_a, item_b, user])
    database_session.flush()
    order = Order(
        restaurant_id=restaurant_a.id,
        branch_id=branch_a.id,
        created_by_id=user.id,
        business_date=date.today(),
        currency=restaurant_a.currency,
    )
    database_session.add(order)
    database_session.flush()
    database_session.add(
        OrderItem(
            restaurant_id=restaurant_a.id,
            order_id=order.id,
            menu_item_id=item_b.id,
            item_name="Menu item B",
            quantity=Decimal("1"),
            unit_price=Decimal("10"),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_purchase_receipt_must_be_a_positive_linked_inventory_movement(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    ingredient = Ingredient(
        restaurant_id=restaurant.id,
        name="Flour",
        unit="kg",
        unit_cost=Decimal("2"),
        current_stock=Decimal("0"),
    )
    supplier = Supplier(restaurant_id=restaurant.id, name="Supplier")
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch, ingredient, supplier, user])
    database_session.flush()
    purchase_order = PurchaseOrder(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        supplier_id=supplier.id,
        created_by_id=user.id,
        currency=restaurant.currency,
    )
    database_session.add(purchase_order)
    database_session.flush()
    purchase_item = PurchaseOrderItem(
        restaurant_id=restaurant.id,
        purchase_order_id=purchase_order.id,
        ingredient_id=ingredient.id,
        quantity_ordered=Decimal("5"),
        unit_cost=Decimal("2"),
    )
    database_session.add(purchase_item)
    database_session.flush()

    transaction = InventoryTransaction(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        ingredient_id=ingredient.id,
        recorded_by_id=user.id,
        purchase_order_item_id=purchase_item.id,
        movement_type="purchase_receipt",
        quantity_delta=Decimal("3"),
        occurred_at=datetime.now(UTC),
    )
    database_session.add(transaction)
    database_session.commit()

    assert transaction.quantity_delta == Decimal("3.0000")
    assert ingredient.current_stock == Decimal("0.0000")


def test_completed_order_requires_completion_timestamp(database_session: Session) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch, user])
    database_session.flush()
    database_session.add(
        Order(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            created_by_id=user.id,
            business_date=date.today(),
            currency=restaurant.currency,
            status="completed",
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_recipe_lines_link_menu_items_to_same_restaurant_ingredients(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=Decimal("8"),
    )
    ingredient = Ingredient(
        restaurant_id=restaurant.id,
        name="Tomato",
        unit="kg",
        unit_cost=Decimal("2"),
        current_stock=Decimal("10"),
    )
    database_session.add_all([menu_item, ingredient])
    database_session.flush()
    recipe = Recipe(restaurant_id=restaurant.id, menu_item_id=menu_item.id)
    database_session.add(recipe)
    database_session.flush()
    line = RecipeIngredient(
        restaurant_id=restaurant.id,
        menu_item_id=menu_item.id,
        ingredient_id=ingredient.id,
        quantity=Decimal("0.25"),
    )
    database_session.add(line)
    database_session.commit()

    persisted_recipe = database_session.get(Recipe, recipe.id)
    persisted_line = database_session.scalar(
        select(RecipeIngredient).where(
            RecipeIngredient.menu_item_id == menu_item.id,
            RecipeIngredient.ingredient_id == ingredient.id,
        )
    )

    assert persisted_recipe is not None
    assert persisted_recipe.menu_item_id == menu_item.id
    assert persisted_line is not None
    assert persisted_line.quantity == Decimal("0.2500")


def test_recipe_cannot_reference_ingredient_from_another_restaurant(
    database_session: Session,
) -> None:
    restaurant_a = create_restaurant(database_session, "Restaurant A")
    restaurant_b = create_restaurant(database_session, "Restaurant B")
    menu_item = MenuItem(
        restaurant_id=restaurant_a.id,
        name="Soup",
        selling_price=Decimal("8"),
    )
    ingredient = Ingredient(
        restaurant_id=restaurant_b.id,
        name="Tomato",
        unit="kg",
        unit_cost=Decimal("2"),
        current_stock=Decimal("10"),
    )
    database_session.add_all([menu_item, ingredient])
    database_session.flush()
    database_session.add(Recipe(restaurant_id=restaurant_a.id, menu_item_id=menu_item.id))
    database_session.flush()
    database_session.add(
        RecipeIngredient(
            restaurant_id=restaurant_a.id,
            menu_item_id=menu_item.id,
            ingredient_id=ingredient.id,
            quantity=Decimal("0.25"),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_order_has_multiple_persisted_items(database_session: Session) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=Decimal("8"),
    )
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch, menu_item, user])
    database_session.flush()
    order = Order(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        created_by_id=user.id,
        business_date=date.today(),
        currency=restaurant.currency,
    )
    database_session.add(order)
    database_session.flush()
    database_session.add_all(
        [
            OrderItem(
                restaurant_id=restaurant.id,
                order_id=order.id,
                menu_item_id=menu_item.id,
                item_name="Soup",
                quantity=Decimal("1"),
                unit_price=Decimal("8"),
            ),
            OrderItem(
                restaurant_id=restaurant.id,
                order_id=order.id,
                menu_item_id=menu_item.id,
                item_name="Soup",
                quantity=Decimal("2"),
                unit_price=Decimal("8"),
            ),
        ]
    )
    database_session.commit()

    persisted_items = database_session.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id)
    ).all()

    assert len(persisted_items) == 2
    assert sum((item.quantity for item in persisted_items), Decimal("0")) == Decimal("3")


def test_database_rejects_duplicate_branch_names_case_insensitively(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    database_session.add(Branch(restaurant_id=restaurant.id, name="Downtown"))
    database_session.commit()
    database_session.add(Branch(restaurant_id=restaurant.id, name="downtown"))

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_database_rejects_nonpositive_order_item_quantity(database_session: Session) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=Decimal("8"),
    )
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch, menu_item, user])
    database_session.flush()
    order = Order(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        created_by_id=user.id,
        business_date=date.today(),
        currency=restaurant.currency,
    )
    database_session.add(order)
    database_session.flush()
    database_session.add(
        OrderItem(
            restaurant_id=restaurant.id,
            order_id=order.id,
            menu_item_id=menu_item.id,
            item_name="Soup",
            quantity=Decimal("0"),
            unit_price=Decimal("8"),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_branch_inventory_is_scoped_and_transactions_preserve_history(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch_a = Branch(restaurant_id=restaurant.id, name="Main")
    branch_b = Branch(restaurant_id=restaurant.id, name="Second")
    ingredient = Ingredient(
        restaurant_id=restaurant.id,
        name="Tomato",
        unit="kg",
        unit_cost=Decimal("2"),
        current_stock=Decimal("10"),
    )
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch_a, branch_b, ingredient, user])
    database_session.flush()
    transactions = [
        InventoryTransaction(
            restaurant_id=restaurant.id,
            branch_id=branch_a.id,
            ingredient_id=ingredient.id,
            recorded_by_id=user.id,
            movement_type="adjustment",
            quantity_delta=Decimal("3"),
        ),
        InventoryTransaction(
            restaurant_id=restaurant.id,
            branch_id=branch_b.id,
            ingredient_id=ingredient.id,
            recorded_by_id=user.id,
            movement_type="adjustment",
            quantity_delta=Decimal("4"),
        ),
    ]
    database_session.add_all(transactions)
    database_session.commit()

    branch_a_history = database_session.scalars(
        select(InventoryTransaction).where(
            InventoryTransaction.restaurant_id == restaurant.id,
            InventoryTransaction.branch_id == branch_a.id,
            InventoryTransaction.ingredient_id == ingredient.id,
        )
    ).all()

    assert len(branch_a_history) == 1
    assert branch_a_history[0].quantity_delta == Decimal("3.0000")
    assert database_session.scalar(select(InventoryTransaction.id)) is not None


def test_historical_order_item_cannot_be_deleted_after_inventory_deduction(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Soup",
        selling_price=Decimal("8"),
    )
    ingredient = Ingredient(
        restaurant_id=restaurant.id,
        name="Tomato",
        unit="kg",
        unit_cost=Decimal("2"),
        current_stock=Decimal("10"),
    )
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch, menu_item, ingredient, user])
    database_session.flush()
    order = Order(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        created_by_id=user.id,
        business_date=date.today(),
        currency=restaurant.currency,
    )
    database_session.add(order)
    database_session.flush()
    order_item = OrderItem(
        restaurant_id=restaurant.id,
        order_id=order.id,
        menu_item_id=menu_item.id,
        item_name="Soup",
        quantity=Decimal("1"),
        unit_price=Decimal("8"),
    )
    database_session.add(order_item)
    database_session.flush()
    database_session.add(
        InventoryTransaction(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            ingredient_id=ingredient.id,
            recorded_by_id=user.id,
            order_item_id=order_item.id,
            movement_type="sale_deduction",
            quantity_delta=Decimal("-0.25"),
        )
    )
    database_session.commit()
    database_session.delete(order_item)

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_expense_requires_positive_amount_at_database_level(database_session: Session) -> None:
    restaurant = create_restaurant(database_session, "Restaurant")
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add(user)
    database_session.flush()
    database_session.add(
        Expense(
            restaurant_id=restaurant.id,
            created_by_id=user.id,
            category="Rent",
            amount=Decimal("-10"),
            currency=restaurant.currency,
            expense_date=date.today(),
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_waste_record_rejects_branch_from_another_restaurant(database_session: Session) -> None:
    restaurant_a = create_restaurant(database_session, "Restaurant A")
    restaurant_b = create_restaurant(database_session, "Restaurant B")
    branch_b = Branch(restaurant_id=restaurant_b.id, name="Branch B")
    user = User(email="owner@example.com", password_hash="test-hash")
    database_session.add_all([branch_b, user])
    database_session.flush()
    database_session.add(
        WasteRecord(
            restaurant_id=restaurant_a.id,
            created_by=user.id,
            branch_id=branch_b.id,
            business_date=date.today(),
            item_name="Rice",
            quantity=Decimal("1"),
            unit="kg",
            reason="spoilage",
        )
    )

    with pytest.raises(IntegrityError):
        database_session.commit()


def test_sale_line_unique_order_item_and_import_batch_sha256_constraints(
    database_session: Session,
) -> None:
    restaurant = create_restaurant(database_session, "Integrity Grill")
    branch = Branch(restaurant_id=restaurant.id, name="Main")
    user = User(email="integrity@example.com", password_hash="test-hash")
    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        name="Burger",
        selling_price=Decimal("12.00"),
    )
    database_session.add_all([branch, user, menu_item])
    database_session.flush()

    order = Order(
        restaurant_id=restaurant.id,
        branch_id=branch.id,
        created_by_id=user.id,
        currency=restaurant.currency,
        status="completed",
        source="pos",
        business_date=date.today(),
        ordered_at=datetime.now(UTC),
        completed_at=datetime.now(UTC),
    )
    database_session.add(order)
    database_session.flush()

    order_item = OrderItem(
        restaurant_id=restaurant.id,
        order_id=order.id,
        menu_item_id=menu_item.id,
        item_name="Burger",
        quantity=Decimal("1"),
        unit_price=Decimal("12.00"),
    )
    database_session.add(order_item)
    database_session.flush()

    database_session.add(
        SaleLine(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            order_item_id=order_item.id,
            source="order",
            business_date=date.today(),
            item_name="Burger",
            quantity=Decimal("1"),
            unit_price=Decimal("12.00"),
            total_amount=Decimal("12.00"),
        )
    )
    database_session.commit()

    database_session.add(
        SaleLine(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            order_item_id=order_item.id,
            source="order",
            business_date=date.today(),
            item_name="Burger",
            quantity=Decimal("1"),
            unit_price=Decimal("12.00"),
            total_amount=Decimal("12.00"),
        )
    )
    with pytest.raises(IntegrityError):
        database_session.commit()
    database_session.rollback()

    digest = "a" * 64
    database_session.add(
        ImportBatch(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            created_by=user.id,
            filename="first.csv",
            row_count=1,
            file_sha256=digest,
        )
    )
    database_session.commit()

    database_session.add(
        ImportBatch(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            created_by=user.id,
            filename="dup.csv",
            row_count=1,
            file_sha256=digest,
        )
    )
    with pytest.raises(IntegrityError):
        database_session.commit()
    database_session.rollback()

    database_session.add(
        SaleLine(
            restaurant_id=restaurant.id,
            branch_id=branch.id,
            source="unknown",
            business_date=date.today(),
            item_name="Burger",
            quantity=Decimal("1"),
            unit_price=Decimal("12.00"),
            total_amount=Decimal("12.00"),
        )
    )
    with pytest.raises(IntegrityError):
        database_session.commit()

