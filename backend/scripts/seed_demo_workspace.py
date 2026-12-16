"""Opt-in, deterministic synthetic workspace seeder for local BizMind demos.

Demo Restaurant: Spice & Ember Kitchen (2 active branches, 30 days of completed orders
& sales lines, Menu Engineering Stars/Plowhorses/Puzzles/Dogs, recipes, branch
inventory with low-stock items, suppliers, multi-state purchase orders, waste records,
and operational expenses).

Usage (PowerShell from D:\\major_project\\backend):
    $env:BIZMIND_DEMO_EMAIL="demo.owner@spiceandember.local"
    $env:BIZMIND_DEMO_PASSWORD="LocalDemoPass123!"
    .\\.venv\\Scripts\\python.exe -m scripts.seed_demo_workspace --confirm-demo-seed

Optional safe reset (deletes ONLY "Spice & Ember Kitchen" demo records):
    .\\.venv\\Scripts\\python.exe -m scripts.seed_demo_workspace --confirm-demo-seed --reset-demo
"""

from __future__ import annotations

import argparse
import os
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    AuditRecord,
    Branch,
    BranchIngredientStock,
    Expense,
    ForecastPoint,
    ForecastRun,
    Ingredient,
    InventoryTransaction,
    MenuCategory,
    MenuItem,
    Order,
    OrderItem,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    RestaurantMembership,
    Role,
    SaleLine,
    Supplier,
    SupplierIngredient,
    User,
    WasteRecord,
)
from app.db.session import get_session_factory
from app.services.auth import hash_password

DEMO_RESTAURANT_NAME = "Spice & Ember Kitchen"
ALLOWED_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
FORBIDDEN_ENVIRONMENTS = {"production", "prod", "staging", "live"}


def assert_safe_demo_environment(database_url: str | None = None) -> None:
    """Block execution in production/staging environments or against remote databases."""
    settings = get_settings()
    env_candidates = [
        settings.environment,
        os.environ.get("BIZMIND_ENVIRONMENT", ""),
        os.environ.get("BIZMIND_ENV", ""),
        os.environ.get("ENVIRONMENT", ""),
        os.environ.get("APP_ENV", ""),
    ]
    for raw_env in env_candidates:
        normalized = raw_env.strip().lower()
        if normalized in FORBIDDEN_ENVIRONMENTS:
            raise RuntimeError(
                f"Refusing to run demo seeder in non-local environment ({normalized!r})."
            )

    raw_url = database_url
    if raw_url is None and settings.database_url is not None:
        raw_url = settings.database_url.get_secret_value()

    if raw_url:
        normalized_url = raw_url.strip()
        base_scheme = normalized_url.split("://", 1)[0].split("+", 1)[0].lower()
        if base_scheme == "sqlite":
            return
        parsed = urlparse(normalized_url.replace(f"{normalized_url.split('://', 1)[0]}://", f"{base_scheme}://"))
        host = (parsed.hostname or "").strip().lower()
        if host not in ALLOWED_LOCAL_HOSTS:
            raise RuntimeError(
                f"Refusing to seed non-local database host {host!r}. "
                "Demo seeding is restricted to localhost/local SQLite databases."
            )


def resolve_demo_credentials(
    demo_email: str | None = None,
    demo_password: str | None = None,
) -> tuple[str, str]:
    """Read explicit local demo credentials from environment or caller parameters."""
    raw_email = (
        demo_email if demo_email is not None else os.environ.get("BIZMIND_DEMO_EMAIL", "")
    )
    email = raw_email.strip().lower()
    password = (
        demo_password
        if demo_password is not None
        else os.environ.get("BIZMIND_DEMO_PASSWORD", "")
    )

    if not email or "@" not in email:
        raise RuntimeError(
            "BIZMIND_DEMO_EMAIL must be set to a valid local demo email before running the seeder."
        )
    if not password or len(password) < 12:
        raise RuntimeError(
            "BIZMIND_DEMO_PASSWORD must be set (minimum 12 characters) before running the seeder."
        )
    return email, password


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


def _delete_demo_restaurant(session: Session, restaurant_id: UUID) -> None:
    """Remove only the synthetic demo restaurant and its tenant-scoped rows in FK-safe order."""
    session.query(InventoryTransaction).filter(
        InventoryTransaction.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(BranchIngredientStock).filter(
        BranchIngredientStock.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(PurchaseOrderItem).filter(
        PurchaseOrderItem.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(PurchaseOrder).filter(
        PurchaseOrder.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(SupplierIngredient).filter(
        SupplierIngredient.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Supplier).filter(
        Supplier.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Expense).filter(
        Expense.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(WasteRecord).filter(
        WasteRecord.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(SaleLine).filter(
        SaleLine.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(OrderItem).filter(
        OrderItem.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Order).filter(
        Order.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(ForecastPoint).filter(
        ForecastPoint.forecast_run_id.in_(
            select(ForecastRun.id).where(ForecastRun.restaurant_id == restaurant_id)
        )
    ).delete(synchronize_session=False)
    session.query(ForecastRun).filter(
        ForecastRun.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(RecipeIngredient).filter(
        RecipeIngredient.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Recipe).filter(
        Recipe.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(MenuItem).filter(
        MenuItem.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(MenuCategory).filter(
        MenuCategory.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Ingredient).filter(
        Ingredient.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(AuditRecord).filter(
        AuditRecord.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Branch).filter(
        Branch.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(RestaurantMembership).filter(
        RestaurantMembership.restaurant_id == restaurant_id
    ).delete(synchronize_session=False)
    session.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).delete(synchronize_session=False)
    session.flush()


def seed_spice_and_ember_workspace(
    session: Session,
    *,
    demo_email: str | None = None,
    demo_password: str | None = None,
    database_url: str | None = None,
    reset_demo: bool = False,
    reference_date: date | None = None,
) -> dict[str, object]:
    """Idempotently seed synthetic data for Spice & Ember Kitchen."""
    assert_safe_demo_environment(database_url)
    email, password = resolve_demo_credentials(demo_email, demo_password)
    _ensure_owner_role(session)

    demo_user = session.scalar(select(User).where(User.email == email))
    if demo_user is None:
        demo_user = User(
            email=email,
            password_hash=hash_password(password),
        )
        session.add(demo_user)
        session.flush()

    existing_demo = session.scalar(
        select(Restaurant).where(Restaurant.name == DEMO_RESTAURANT_NAME)
    )
    if existing_demo is not None:
        if not reset_demo:
            return {
                "status": "already_seeded",
                "restaurant_id": str(existing_demo.id),
                "restaurant_name": existing_demo.name,
                "user_email": email,
            }
        _delete_demo_restaurant(session, existing_demo.id)

    today = reference_date or date.today()
    now = datetime.now(UTC)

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

    midtown = Branch(
        restaurant_id=restaurant.id,
        name="Midtown Flagship",
        timezone="UTC",
        address="240 Spice Row, Midtown",
        phone="+1-555-0201",
        is_active=True,
    )
    harbor = Branch(
        restaurant_id=restaurant.id,
        name="Harborfront Express",
        timezone="UTC",
        address="88 Marina Pier",
        phone="+1-555-0202",
        is_active=True,
    )
    session.add_all([midtown, harbor])
    session.flush()

    cat_mains = MenuCategory(
        restaurant_id=restaurant.id,
        name="Signature Mains",
        display_order=1,
        is_active=True,
    )
    cat_sides = MenuCategory(
        restaurant_id=restaurant.id,
        name="Sides & Starters",
        display_order=2,
        is_active=True,
    )
    session.add_all([cat_mains, cat_sides])
    session.flush()

    # Ingredients engineered with clean unit costs & realistic stock balances
    ing_lamb = Ingredient(
        restaurant_id=restaurant.id,
        name="Lamb Chops",
        unit="kg",
        unit_cost=Decimal("14.0000"),
        current_stock=Decimal("21.0000"),
    )
    ing_chicken = Ingredient(
        restaurant_id=restaurant.id,
        name="Chicken Thighs",
        unit="kg",
        unit_cost=Decimal("6.0000"),
        current_stock=Decimal("68.0000"),
    )
    ing_rice = Ingredient(
        restaurant_id=restaurant.id,
        name="Aged Basmati Rice",
        unit="kg",
        unit_cost=Decimal("4.0000"),
        current_stock=Decimal("40.0000"),
    )
    ing_saffron = Ingredient(
        restaurant_id=restaurant.id,
        name="Saffron Threads",
        unit="kg",
        unit_cost=Decimal("80.0000"),
        current_stock=Decimal("2.5000"),
    )
    ing_potatoes = Ingredient(
        restaurant_id=restaurant.id,
        name="Idaho Potatoes",
        unit="kg",
        unit_cost=Decimal("3.5000"),
        current_stock=Decimal("22.0000"),
    )
    session.add_all([ing_lamb, ing_chicken, ing_rice, ing_saffron, ing_potatoes])
    session.flush()

    # Menu items structured for Star / Plowhorse / Puzzle / Dog quadrants
    item_lamb = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_mains.id,
        name="Tandoori Lamb Chops",
        selling_price=Decimal("28.0000"),
    )
    item_chicken = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_mains.id,
        name="Butter Chicken Bowl",
        selling_price=Decimal("14.0000"),
    )
    item_biryani = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_mains.id,
        name="Saffron Biryani Platter",
        selling_price=Decimal("32.0000"),
    )
    item_fries = MenuItem(
        restaurant_id=restaurant.id,
        category_id=cat_sides.id,
        name="Masala Fries",
        selling_price=Decimal("7.0000"),
    )
    session.add_all([item_lamb, item_chicken, item_biryani, item_fries])
    session.flush()

    for menu_item in (item_lamb, item_chicken, item_biryani, item_fries):
        session.add(
            Recipe(
                restaurant_id=restaurant.id,
                menu_item_id=menu_item.id,
                yield_quantity=Decimal("1.0000"),
                yield_unit="portion",
            )
        )
    session.flush()

    session.add_all(
        [
            # Lamb Chops recipe cost = $7.00 -> margin $21.00
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=item_lamb.id,
                ingredient_id=ing_lamb.id,
                quantity=Decimal("0.5000"),
            ),
            # Butter Chicken recipe cost = $6.00 -> margin $8.00
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=item_chicken.id,
                ingredient_id=ing_chicken.id,
                quantity=Decimal("1.0000"),
            ),
            # Saffron Biryani recipe cost = 0.5*4 + 0.075*80 = $8.00 -> margin $24.00
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=item_biryani.id,
                ingredient_id=ing_rice.id,
                quantity=Decimal("0.5000"),
            ),
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=item_biryani.id,
                ingredient_id=ing_saffron.id,
                quantity=Decimal("0.0750"),
            ),
            # Masala Fries recipe cost = $3.50 -> margin $3.50
            RecipeIngredient(
                restaurant_id=restaurant.id,
                menu_item_id=item_fries.id,
                ingredient_id=ing_potatoes.id,
                quantity=Decimal("1.0000"),
            ),
        ]
    )

    # Branch inventory balances + genuine low-stock scenarios
    stock_defs = [
        (midtown.id, ing_lamb.id, Decimal("18.0000"), Decimal("5.0000"), Decimal("8.0000")),
        # Harborfront low stock on Lamb Chops (3 <= 6)
        (harbor.id, ing_lamb.id, Decimal("3.0000"), Decimal("6.0000"), Decimal("10.0000")),
        (midtown.id, ing_chicken.id, Decimal("40.0000"), Decimal("10.0000"), Decimal("15.0000")),
        (harbor.id, ing_chicken.id, Decimal("28.0000"), Decimal("8.0000"), Decimal("12.0000")),
        (midtown.id, ing_rice.id, Decimal("25.0000"), Decimal("8.0000"), Decimal("12.0000")),
        (harbor.id, ing_rice.id, Decimal("15.0000"), Decimal("6.0000"), Decimal("10.0000")),
        # Midtown low stock on Idaho Potatoes (4 <= 10)
        (midtown.id, ing_potatoes.id, Decimal("4.0000"), Decimal("10.0000"), Decimal("15.0000")),
        (harbor.id, ing_potatoes.id, Decimal("18.0000"), Decimal("6.0000"), Decimal("10.0000")),
        (midtown.id, ing_saffron.id, Decimal("1.5000"), Decimal("0.5000"), Decimal("0.8000")),
        (harbor.id, ing_saffron.id, Decimal("1.0000"), Decimal("0.4000"), Decimal("0.6000")),
    ]
    for b_id, i_id, qty, low_t, reorder_l in stock_defs:
        session.add(
            BranchIngredientStock(
                restaurant_id=restaurant.id,
                branch_id=b_id,
                ingredient_id=i_id,
                current_stock=qty,
                low_stock_threshold=low_t,
                reorder_level=reorder_l,
            )
        )
        session.add(
            InventoryTransaction(
                restaurant_id=restaurant.id,
                branch_id=b_id,
                ingredient_id=i_id,
                recorded_by_id=demo_user.id,
                movement_type="adjustment",
                quantity_delta=qty,
                occurred_at=now - timedelta(days=30),
                note="Synthetic demo baseline balance",
            )
        )

    # 30 days of historical completed orders & sales lines across both branches
    order_count = 0
    sales_line_count = 0
    for day_offset in range(30):
        biz_date = today - timedelta(days=day_offset)
        order_dt = datetime(biz_date.year, biz_date.month, biz_date.day, 18, 30, tzinfo=UTC)

        midtown_qty_lamb = Decimal("8")
        harbor_qty_lamb = Decimal("4")
        midtown_qty_chicken = Decimal("9")
        harbor_qty_chicken = Decimal("5")
        midtown_qty_biryani = Decimal("2")
        harbor_qty_biryani = Decimal("1")
        midtown_qty_fries = Decimal("1")
        harbor_qty_fries = Decimal("1")

        branch_batches = [
            (
                midtown.id,
                f"SE-MID-{day_offset:02d}",
                [
                    (item_lamb, midtown_qty_lamb),
                    (item_chicken, midtown_qty_chicken),
                    (item_biryani, midtown_qty_biryani),
                    (item_fries, midtown_qty_fries),
                ],
            ),
            (
                harbor.id,
                f"SE-HBR-{day_offset:02d}",
                [
                    (item_lamb, harbor_qty_lamb),
                    (item_chicken, harbor_qty_chicken),
                    (item_biryani, harbor_qty_biryani),
                    (item_fries, harbor_qty_fries),
                ],
            ),
        ]

        for b_id, order_num, lines in branch_batches:
            order = Order(
                restaurant_id=restaurant.id,
                branch_id=b_id,
                created_by_id=demo_user.id,
                order_number=order_num,
                currency="USD",
                status="completed",
                source="pos",
                business_date=biz_date,
                ordered_at=order_dt,
                completed_at=order_dt + timedelta(minutes=12),
                created_at=order_dt,
                updated_at=order_dt + timedelta(minutes=12),
            )
            session.add(order)
            session.flush()
            order_count += 1

            for menu_item, qty in lines:
                oi = OrderItem(
                    restaurant_id=restaurant.id,
                    order_id=order.id,
                    menu_item_id=menu_item.id,
                    item_name=menu_item.name,
                    quantity=qty,
                    unit_price=menu_item.selling_price,
                    discount_amount=Decimal("0.0000"),
                    tax_amount=Decimal("0.0000"),
                )
                session.add(oi)
                session.flush()

                session.add(
                    SaleLine(
                        restaurant_id=restaurant.id,
                        branch_id=b_id,
                        order_item_id=oi.id,
                        source="order",
                        business_date=biz_date,
                        item_name=menu_item.name,
                        quantity=qty,
                        unit_price=menu_item.selling_price,
                        total_amount=qty * menu_item.selling_price,
                        created_at=order_dt + timedelta(minutes=12),
                    )
                )
                sales_line_count += 1

    # Waste records linked to ingredients & inventory ledger
    waste_midtown = WasteRecord(
        restaurant_id=restaurant.id,
        branch_id=midtown.id,
        ingredient_id=ing_potatoes.id,
        created_by=demo_user.id,
        business_date=today - timedelta(days=2),
        item_name=ing_potatoes.name,
        quantity=Decimal("2.5000"),
        unit="kg",
        reason="Spoilage",
    )
    waste_harbor = WasteRecord(
        restaurant_id=restaurant.id,
        branch_id=harbor.id,
        ingredient_id=ing_lamb.id,
        created_by=demo_user.id,
        business_date=today - timedelta(days=1),
        item_name=ing_lamb.name,
        quantity=Decimal("1.0000"),
        unit="kg",
        reason="Prep trim",
    )
    session.add_all([waste_midtown, waste_harbor])
    session.flush()

    session.add_all(
        [
            InventoryTransaction(
                restaurant_id=restaurant.id,
                branch_id=midtown.id,
                ingredient_id=ing_potatoes.id,
                recorded_by_id=demo_user.id,
                waste_record_id=waste_midtown.id,
                movement_type="waste",
                quantity_delta=Decimal("-2.5000"),
                occurred_at=now - timedelta(days=2),
                note="Waste: Spoilage",
            ),
            InventoryTransaction(
                restaurant_id=restaurant.id,
                branch_id=harbor.id,
                ingredient_id=ing_lamb.id,
                recorded_by_id=demo_user.id,
                waste_record_id=waste_harbor.id,
                movement_type="waste",
                quantity_delta=Decimal("-1.0000"),
                occurred_at=now - timedelta(days=1),
                note="Waste: Prep trim",
            ),
        ]
    )

    # Operational expenses
    session.add_all(
        [
            Expense(
                restaurant_id=restaurant.id,
                branch_id=midtown.id,
                created_by_id=demo_user.id,
                category="Utilities",
                amount=Decimal("420.0000"),
                currency="USD",
                expense_date=today - timedelta(days=5),
                description="Midtown electric & gas utility",
            ),
            Expense(
                restaurant_id=restaurant.id,
                branch_id=harbor.id,
                created_by_id=demo_user.id,
                category="Kitchen Supplies",
                amount=Decimal("195.0000"),
                currency="USD",
                expense_date=today - timedelta(days=3),
                description="Harborfront packaging and disposables",
            ),
        ]
    )

    # Suppliers & catalog
    sup_spices = Supplier(
        restaurant_id=restaurant.id,
        name="Deccan Spice Imports",
        email="orders@deccanspice.local",
        phone="+1-555-0301",
        is_active=True,
    )
    sup_meats = Supplier(
        restaurant_id=restaurant.id,
        name="Valley Fresh Meats",
        email="dispatch@valleymeats.local",
        phone="+1-555-0302",
        is_active=True,
    )
    session.add_all([sup_spices, sup_meats])
    session.flush()

    session.add_all(
        [
            SupplierIngredient(
                restaurant_id=restaurant.id,
                supplier_id=sup_meats.id,
                ingredient_id=ing_lamb.id,
                supplier_sku="VFM-LAMB-01",
                purchase_unit="kg",
                unit_price=Decimal("14.0000"),
                min_order_quantity=Decimal("5.0000"),
                lead_time_days=2,
                is_preferred=True,
            ),
            SupplierIngredient(
                restaurant_id=restaurant.id,
                supplier_id=sup_spices.id,
                ingredient_id=ing_saffron.id,
                supplier_sku="DSI-SAF-99",
                purchase_unit="kg",
                unit_price=Decimal("80.0000"),
                min_order_quantity=Decimal("0.5000"),
                lead_time_days=3,
                is_preferred=True,
            ),
        ]
    )

    # Purchase orders across valid lifecycle states (received, submitted/overdue, draft)
    po_received = PurchaseOrder(
        restaurant_id=restaurant.id,
        branch_id=midtown.id,
        supplier_id=sup_spices.id,
        created_by_id=demo_user.id,
        status="received",
        currency="USD",
        ordered_at=now - timedelta(days=12),
        expected_at=now - timedelta(days=9),
        received_at=now - timedelta(days=9),
        approved_by_id=demo_user.id,
        approved_at=now - timedelta(days=11),
        notes="Completed rice & saffron restock",
    )
    po_overdue = PurchaseOrder(
        restaurant_id=restaurant.id,
        branch_id=harbor.id,
        supplier_id=sup_meats.id,
        created_by_id=demo_user.id,
        status="submitted",
        currency="USD",
        ordered_at=now - timedelta(days=6),
        expected_at=now - timedelta(days=2),
        approved_by_id=demo_user.id,
        approved_at=now - timedelta(days=5),
        notes="Lamb Chops restock (overdue delivery)",
    )
    po_draft = PurchaseOrder(
        restaurant_id=restaurant.id,
        branch_id=midtown.id,
        supplier_id=sup_meats.id,
        created_by_id=demo_user.id,
        status="draft",
        currency="USD",
        ordered_at=now,
        expected_at=now + timedelta(days=3),
        notes="Draft potato restock",
    )
    session.add_all([po_received, po_overdue, po_draft])
    session.flush()

    po_received_item = PurchaseOrderItem(
        restaurant_id=restaurant.id,
        purchase_order_id=po_received.id,
        ingredient_id=ing_rice.id,
        quantity_ordered=Decimal("10.0000"),
        unit_cost=Decimal("4.0000"),
    )
    session.add_all(
        [
            po_received_item,
            PurchaseOrderItem(
                restaurant_id=restaurant.id,
                purchase_order_id=po_overdue.id,
                ingredient_id=ing_lamb.id,
                quantity_ordered=Decimal("12.0000"),
                unit_cost=Decimal("14.0000"),
            ),
            PurchaseOrderItem(
                restaurant_id=restaurant.id,
                purchase_order_id=po_draft.id,
                ingredient_id=ing_potatoes.id,
                quantity_ordered=Decimal("15.0000"),
                unit_cost=Decimal("3.5000"),
            ),
        ]
    )
    session.flush()

    session.add(
        InventoryTransaction(
            restaurant_id=restaurant.id,
            branch_id=midtown.id,
            ingredient_id=ing_rice.id,
            recorded_by_id=demo_user.id,
            purchase_order_item_id=po_received_item.id,
            movement_type="purchase_receipt",
            quantity_delta=Decimal("10.0000"),
            occurred_at=now - timedelta(days=9),
            note="Demo PO receipt",
        )
    )
    session.flush()

    return {
        "status": "seeded",
        "restaurant_id": str(restaurant.id),
        "restaurant_name": restaurant.name,
        "user_email": email,
        "branches": 2,
        "orders": order_count,
        "sales_lines": sales_line_count,
        "menu_items": 4,
        "purchase_orders": 3,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed synthetic Spice & Ember Kitchen demo data on a local BizMind DB."
    )
    parser.add_argument(
        "--confirm-demo-seed",
        action="store_true",
        help="Required flag confirming you intend to seed synthetic demo data on a local database.",
    )
    parser.add_argument(
        "--reset-demo",
        action="store_true",
        help=(
            "Safely replace ONLY the Spice & Ember Kitchen demo restaurant without "
            "touching other tenants."
        ),
    )
    args = parser.parse_args()
    if not args.confirm_demo_seed:
        raise SystemExit(
            "Pass --confirm-demo-seed to confirm seeding a disposable local database."
        )

    assert_safe_demo_environment()
    factory = get_session_factory()
    with factory() as session:
        try:
            result = seed_spice_and_ember_workspace(session, reset_demo=args.reset_demo)
            session.commit()
            print(result)
        except Exception:
            session.rollback()
            raise


if __name__ == "__main__":
    main()
