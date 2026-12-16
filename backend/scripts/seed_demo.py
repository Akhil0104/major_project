"""Opt-in, idempotent synthetic demo data seeder for local development only.

Usage (from D:\\major_project\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.seed_demo --confirm-local
    .\\.venv\\Scripts\\python.exe -m scripts.seed_demo --confirm-local --reset

Safety guarantees:
- Requires --confirm-local so it never runs accidentally.
- Refuses to run when BIZMIND_ENV / ENVIRONMENT / APP_ENV is set to "production" or "prod".
- Never modifies or deletes non-demo restaurants or existing real user accounts.
"""

from __future__ import annotations

import argparse
import os
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    Expense,
    Ingredient,
    InventoryTransaction,
    MenuCategory,
    MenuItem,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    RestaurantMembership,
    Role,
    SaleLine,
    Supplier,
    User,
    WasteRecord,
)
from app.db.session import get_session_factory
from app.services.auth import hash_password

DEMO_USER_EMAIL = "demo.owner@bizmind.local"
DEMO_RESTAURANT_NAME = "Northstar Demo Bistro"


def _assert_not_production() -> None:
    for var in ("BIZMIND_ENV", "ENVIRONMENT", "APP_ENV"):
        val = (os.environ.get(var) or "").strip().lower()
        if val in {"production", "prod"}:
            raise RuntimeError(f"Refusing to run demo seeder when {var}={val!r}.")


def _ensure_owner_role(session: Session) -> None:
    if session.get(Role, "owner") is None:
        session.add(
            Role(
                key="owner",
                name="Owner",
                description="Full restaurant access",
                permissions=["*"],
            )
        )
        session.flush()


def seed_demo_data(session: Session, *, reset: bool = False) -> dict[str, object]:
    """Seed synthetic restaurant, branch, menu, sales, inventory, waste, expense, and PO data."""
    _assert_not_production()
    _ensure_owner_role(session)

    demo_user = session.scalar(select(User).where(User.email == DEMO_USER_EMAIL))
    if demo_user is None:
        demo_password = os.environ.get("BIZMIND_DEMO_PASSWORD", "DemoOwnerPass123!")
        demo_user = User(
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(demo_password),
        )
        session.add(demo_user)
        session.flush()

    existing_restaurant = session.scalar(
        select(Restaurant).where(Restaurant.name == DEMO_RESTAURANT_NAME)
    )
    if existing_restaurant is not None:
        if not reset:
            return {
                "status": "already_seeded",
                "restaurant_id": str(existing_restaurant.id),
                "user_email": DEMO_USER_EMAIL,
            }
        # Delete only the synthetic demo restaurant's dependent rows in FK-safe order
        session.query(InventoryTransaction).filter(
            InventoryTransaction.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(BranchIngredientStock).filter(
            BranchIngredientStock.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(PurchaseOrderItem).filter(
            PurchaseOrderItem.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(PurchaseOrder).filter(
            PurchaseOrder.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(Supplier).filter(
            Supplier.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(Expense).filter(
            Expense.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(WasteRecord).filter(
            WasteRecord.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(SaleLine).filter(
            SaleLine.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(RecipeIngredient).filter(
            RecipeIngredient.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(Recipe).filter(
            Recipe.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(MenuItem).filter(
            MenuItem.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(MenuCategory).filter(
            MenuCategory.restaurant_id == existing_restaurant.id
        ).delete()
        session.query(Ingredient).filter(
            Ingredient.restaurant_id == existing_restaurant.id
        ).delete()
        session.delete(existing_restaurant)
        session.flush()

    restaurant = Restaurant(
        name=DEMO_RESTAURANT_NAME,
        timezone="UTC",
        currency="USD",
    )
    session.add(restaurant)
    session.flush()

    session.add(
        RestaurantMembership(
            user_id=demo_user.id,
            restaurant_id=restaurant.id,
            role="owner",
        )
    )

    downtown = Branch(
        restaurant_id=restaurant.id,
        name="Downtown Flagship",
        timezone="UTC",
        address="100 Main Street",
        phone="+1-555-0101",
        is_active=True,
    )
    airport = Branch(
        restaurant_id=restaurant.id,
        name="Airport Express",
        timezone="UTC",
        address="Terminal 2 Concourse",
        phone="+1-555-0102",
        is_active=True,
    )
    session.add_all([downtown, airport])
    session.flush()

    cat_mains = MenuCategory(
        restaurant_id=restaurant.id,
        name="Mains",
        display_order=1,
        is_active=True,
    )
    cat_drinks = MenuCategory(
        restaurant_id=restaurant.id,
        name="Beverages",
        display_order=2,
        is_active=True,
    )
    session.add_all([cat_mains, cat_drinks])
    session.flush()

    flour = Ingredient(
        restaurant_id=restaurant.id,
        name="Artisan Flour",
        unit="kg",
        unit_cost=Decimal("2.2000"),
        current_stock=Decimal("45.0000"),
    )
    mozzarella = Ingredient(
        restaurant_id=restaurant.id,
        name="Fresh Mozzarella",
        unit="kg",
        unit_cost=Decimal("8.5000"),
        current_stock=Decimal("8.0000"),
    )
    espresso = Ingredient(
        restaurant_id=restaurant.id,
        name="Espresso Beans",
        unit="kg",
        unit_cost=Decimal("14.0000"),
        current_stock=Decimal("12.0000"),
    )
    session.add_all([flour, mozzarella, espresso])
    session.flush()

    margherita = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_mains.id,
        name="Margherita Pizza",
        selling_price=Decimal("16.5000"),
    )
    latte = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_drinks.id,
        name="Oat Latte",
        selling_price=Decimal("5.2500"),
    )
    session.add_all([margherita, latte])
    session.flush()

    pizza_recipe = Recipe(
        restaurant_id=restaurant.id,
        menu_item_id=margherita.id,
        yield_quantity=Decimal("1.0000"),
        yield_unit="portion",
    )
    latte_recipe = Recipe(
        restaurant_id=restaurant.id,
        menu_item_id=latte.id,
        yield_quantity=Decimal("1.0000"),
        yield_unit="cup",
    )
    session.add_all([pizza_recipe, latte_recipe])
    session.flush()

    session.add_all(
        [
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=margherita.id,
                ingredient_id=flour.id,
                quantity=Decimal("0.2500"),
            ),
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=margherita.id,
                ingredient_id=mozzarella.id,
                quantity=Decimal("0.1500"),
            ),
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=latte.id,
                ingredient_id=espresso.id,
                quantity=Decimal("0.0200"),
            ),
        ]
    )

    now = datetime.now(UTC)
    today = date.today()

    # Branch stock balances (include low-stock mozzarella at Downtown)
    session.add_all(
        [
            BranchIngredientStock(
                restaurant_id=restaurant.id,
                branch_id=downtown.id,
                ingredient_id=flour.id,
                current_stock=Decimal("30.0000"),
                low_stock_threshold=Decimal("10.0000"),
                reorder_level=Decimal("15.0000"),
            ),
            BranchIngredientStock(
                restaurant_id=restaurant.id,
                branch_id=downtown.id,
                ingredient_id=mozzarella.id,
                current_stock=Decimal("3.0000"),
                low_stock_threshold=Decimal("5.0000"),
                reorder_level=Decimal("8.0000"),
            ),
            BranchIngredientStock(
                restaurant_id=restaurant.id,
                branch_id=airport.id,
                ingredient_id=espresso.id,
                current_stock=Decimal("12.0000"),
                low_stock_threshold=Decimal("4.0000"),
                reorder_level=Decimal("6.0000"),
            ),
            InventoryTransaction(
                restaurant_id=restaurant.id,
                branch_id=downtown.id,
                ingredient_id=mozzarella.id,
                recorded_by_id=demo_user.id,
                movement_type="adjustment",
                quantity_delta=Decimal("3.0000"),
                occurred_at=now - timedelta(days=7),
                note="Synthetic demo opening balance",
            ),
        ]
    )

    # 14 days of synthetic dated sales across both branches
    for offset in range(14):
        biz_date = today - timedelta(days=offset)
        pizza_qty = Decimal(str(12 + (offset % 5) * 2))
        latte_qty = Decimal(str(20 + (offset % 4) * 3))
        session.add_all(
            [
                SaleLine(
                    restaurant_id=restaurant.id,
                    branch_id=downtown.id,
                    business_date=biz_date,
                    item_name=margherita.name,
                    quantity=pizza_qty,
                    unit_price=margherita.selling_price,
                    total_amount=pizza_qty * margherita.selling_price,
                    source="manual",
                ),
                SaleLine(
                    restaurant_id=restaurant.id,
                    branch_id=airport.id,
                    business_date=biz_date,
                    item_name=latte.name,
                    quantity=latte_qty,
                    unit_price=latte.selling_price,
                    total_amount=latte_qty * latte.selling_price,
                    source="manual",
                ),
            ]
        )

    session.add(
        WasteRecord(
            restaurant_id=restaurant.id,
            branch_id=downtown.id,
            ingredient_id=mozzarella.id,
            created_by=demo_user.id,
            business_date=today - timedelta(days=1),
            item_name=mozzarella.name,
            quantity=Decimal("1.5000"),
            unit="kg",
            reason="Spoilage",
        )
    )
    session.add(
        Expense(
            restaurant_id=restaurant.id,
            branch_id=downtown.id,
            created_by_id=demo_user.id,
            category="Utilities",
            amount=Decimal("240.0000"),
            currency="USD",
            expense_date=today - timedelta(days=2),
            description="Synthetic demo electricity bill",
        )
    )

    supplier = Supplier(
        restaurant_id=restaurant.id,
        name="Metro Dairy & Pantry",
        email="orders@metrodairy.local",
        is_active=True,
    )
    session.add(supplier)
    session.flush()

    po = PurchaseOrder(
        restaurant_id=restaurant.id,
        branch_id=downtown.id,
        supplier_id=supplier.id,
        created_by_id=demo_user.id,
        status="submitted",
        currency="USD",
        ordered_at=now - timedelta(days=5),
        expected_at=now - timedelta(days=1),
        notes="Synthetic demo restock order",
    )
    session.add(po)
    session.flush()

    session.add(
        PurchaseOrderItem(
            restaurant_id=restaurant.id,
            purchase_order_id=po.id,
            ingredient_id=mozzarella.id,
            quantity_ordered=Decimal("10.0000"),
            unit_cost=Decimal("8.5000"),
        )
    )
    session.flush()

    return {
        "status": "seeded",
        "restaurant_id": str(restaurant.id),
        "user_email": DEMO_USER_EMAIL,
        "branches": 2,
        "sales_lines": 28,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic local demo data for BizMind.")
    parser.add_argument(
        "--confirm-local",
        action="store_true",
        help="Required safety flag confirming this is a disposable local database.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and recreate only the synthetic Northstar Demo Bistro restaurant.",
    )
    args = parser.parse_args()
    if not args.confirm_local:
        raise SystemExit("Pass --confirm-local to confirm seeding a disposable local database.")

    session_factory = get_session_factory()
    with session_factory() as session:
        result = seed_demo_data(session, reset=args.reset)
        session.commit()
        print(result)


if __name__ == "__main__":
    main()
