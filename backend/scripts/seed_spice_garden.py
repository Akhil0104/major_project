"""Idempotent, realistic INR seeder for "Spice Garden – Indian Restaurant".

Creates the full interconnected Indian restaurant operational dataset:
- Restaurant & 2 branches (Banjara Hills Flagship, Jubilee Hills Kitchen)
- Memberships for existing OWNER, MANAGER, and ANALYST users (never modifies user passwords)
- 7 menu categories, 16 menu items, 19 ingredients, and complete recipes
- 4 active suppliers, supplier-ingredient pricing, and multi-status POs (with tax & payment_status)
- 45 days of orders, sale lines, payments, customers, waste records across all 6 waste categories,
  waste preparation observations, expenses, marketing campaigns, and training tables
- Trains & activates scikit-learn ML forecasting + anomaly models and deterministic forecast run

Usage (PowerShell from D:\\major_project\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.seed_spice_garden
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    Customer,
    DatasetImport,
    DataSource,
    Expense,
    ForecastRun,
    Ingredient,
    InventoryTransaction,
    MarketingCampaign,
    MenuCategory,
    MenuItem,
    MlModelVersion,
    Order,
    OrderItem,
    PaymentTransaction,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    RestaurantMembership,
    SaleLine,
    Supplier,
    SupplierIngredient,
    TrainingInventoryDaily,
    TrainingSalesDaily,
    User,
    WasteDailyObservation,
    WasteRecord,
)
from app.db.session import get_session_factory
from app.schemas.ml import MlTrainingRunCreate
from app.services.forecast import build_demand_forecast
from app.services.inventory_alerts import evaluate_branch_stock_alert
from app.services.ml_pipeline import (
    activate_model_version,
    execute_training_run,
    generate_ml_forecasts,
    queue_training_run,
)

TARGET_RESTAURANT_NAME = "Spice Garden \u2013 Indian Restaurant"
OWNER_EMAIL = "srijareddy2504@gmail.com"
MANAGER_EMAIL = "akhilsalendra04@gmail.com"
ANALYST_EMAIL = "singireddysushmithareddy104@gmail.com"

CATEGORIES: list[tuple[str, str, int]] = [
    ("South Indian", "Dosas, idlis, vadas, and traditional South Indian thalis", 1),
    ("North Indian", "Rich gravies, tandoor flatbreads, and homestyle curries", 2),
    ("Chinese", "Indo-Chinese wok-tossed starters and fusion dishes", 3),
    ("Biryani", "Slow-cooked dum biryanis with aged basmati rice", 4),
    ("Snacks and Starters", "Evening snacks, chaat, and crispy appetizers", 5),
    ("Beverages", "Traditional South Indian filter coffee, chai, and coolers", 6),
    ("Desserts", "Classic warm Indian sweets", 7),
]

# (name, unit, unit_cost_inr, opening_stock, low_threshold, reorder_level)
INGREDIENTS_SPEC: list[tuple[str, str, str, str, str, str]] = [
    ("Rice", "kg", "58.00", "45.00", "5.00", "15.00"),
    ("Basmati Rice", "kg", "115.00", "38.00", "5.00", "12.00"),
    ("Wheat Flour", "kg", "48.00", "28.00", "5.00", "10.00"),
    ("Maida", "kg", "44.00", "22.00", "5.00", "8.00"),
    ("Cooking Oil", "L", "145.00", "30.00", "5.00", "10.00"),
    ("Ghee", "L", "580.00", "4.00", "5.00", "8.00"),
    ("Milk", "L", "62.00", "36.00", "5.00", "12.00"),
    ("Paneer", "kg", "360.00", "2.00", "5.00", "6.00"),
    ("Chicken", "kg", "240.00", "24.00", "5.00", "10.00"),
    ("Potatoes", "kg", "32.00", "35.00", "5.00", "12.00"),
    ("Onions", "kg", "38.00", "42.00", "5.00", "15.00"),
    ("Tomatoes", "kg", "42.00", "34.00", "5.00", "12.00"),
    ("Green Chillies", "kg", "75.00", "7.00", "5.00", "4.00"),
    ("Ginger", "kg", "130.00", "6.50", "5.00", "4.00"),
    ("Garlic", "kg", "140.00", "7.50", "5.00", "4.00"),
    ("Spices", "kg", "420.00", "10.00", "5.00", "5.00"),
    ("Lentils", "kg", "110.00", "26.00", "5.00", "10.00"),
    ("Vegetables", "kg", "55.00", "30.00", "5.00", "10.00"),
    ("Sugar", "kg", "46.00", "20.00", "5.00", "8.00"),
]

# (name, category, selling_price_inr, description, recipe_ingredients: [(ing_name, qty)])
MENU_ITEMS_SPEC: list[tuple[str, str, str, str, list[tuple[str, str]]]] = [
    (
        "Masala Dosa",
        "South Indian",
        "120.00",
        "Crispy fermented crepe filled with spiced potato masala",
        [
            ("Rice", "0.14"),
            ("Lentils", "0.05"),
            ("Potatoes", "0.16"),
            ("Onions", "0.04"),
            ("Cooking Oil", "0.03"),
            ("Ghee", "0.01"),
        ],
    ),
    (
        "Plain Dosa",
        "South Indian",
        "90.00",
        "Golden crispy dosa served with sambar and coconut chutney",
        [("Rice", "0.13"), ("Lentils", "0.05"), ("Cooking Oil", "0.025"), ("Ghee", "0.01")],
    ),
    (
        "Idli",
        "South Indian",
        "70.00",
        "Steamed fluffy rice & lentil cakes (2 pcs)",
        [("Rice", "0.11"), ("Lentils", "0.05"), ("Spices", "0.005")],
    ),
    (
        "Vada",
        "South Indian",
        "80.00",
        "Crispy medu vada doughnuts served with chutney",
        [
            ("Lentils", "0.12"),
            ("Cooking Oil", "0.05"),
            ("Green Chillies", "0.01"),
            ("Ginger", "0.01"),
        ],
    ),
    (
        "Veg Meals",
        "South Indian",
        "190.00",
        "Full traditional South Indian thali with rice, sambar, curries, and sweet",
        [
            ("Rice", "0.28"),
            ("Lentils", "0.10"),
            ("Vegetables", "0.18"),
            ("Tomatoes", "0.07"),
            ("Ghee", "0.015"),
            ("Spices", "0.015"),
        ],
    ),
    (
        "Chicken Biryani",
        "Biryani",
        "320.00",
        "Hyderabadi dum chicken biryani cooked with saffron basmati rice",
        [
            ("Basmati Rice", "0.22"),
            ("Chicken", "0.22"),
            ("Onions", "0.09"),
            ("Tomatoes", "0.05"),
            ("Ghee", "0.025"),
            ("Spices", "0.02"),
            ("Ginger", "0.01"),
            ("Garlic", "0.01"),
        ],
    ),
    (
        "Veg Biryani",
        "Biryani",
        "240.00",
        "Aromatic basmati biryani layered with seasonal vegetables",
        [
            ("Basmati Rice", "0.22"),
            ("Vegetables", "0.20"),
            ("Paneer", "0.05"),
            ("Onions", "0.08"),
            ("Ghee", "0.02"),
            ("Spices", "0.018"),
        ],
    ),
    (
        "Paneer Butter Masala",
        "North Indian",
        "280.00",
        "Cottage cheese cubes simmered in creamy spiced tomato butter gravy",
        [
            ("Paneer", "0.18"),
            ("Tomatoes", "0.16"),
            ("Onions", "0.08"),
            ("Ghee", "0.025"),
            ("Milk", "0.06"),
            ("Spices", "0.015"),
        ],
    ),
    (
        "Butter Naan",
        "North Indian",
        "60.00",
        "Soft tandoor-baked flatbread brushed with melted ghee",
        [("Maida", "0.12"), ("Wheat Flour", "0.04"), ("Milk", "0.03"), ("Ghee", "0.015")],
    ),
    (
        "Chicken 65",
        "Snacks and Starters",
        "290.00",
        "Spicy deep-fried boneless chicken tossed with chillies and garlic",
        [
            ("Chicken", "0.20"),
            ("Cooking Oil", "0.06"),
            ("Green Chillies", "0.02"),
            ("Ginger", "0.015"),
            ("Garlic", "0.015"),
            ("Spices", "0.015"),
        ],
    ),
    (
        "Gobi Manchurian",
        "Chinese",
        "210.00",
        "Crispy cauliflower florets in tangy Indo-Chinese garlic sauce",
        [
            ("Vegetables", "0.22"),
            ("Maida", "0.07"),
            ("Cooking Oil", "0.05"),
            ("Onions", "0.06"),
            ("Garlic", "0.015"),
            ("Green Chillies", "0.015"),
        ],
    ),
    (
        "Samosa",
        "Snacks and Starters",
        "65.00",
        "Flaky pastry triangles stuffed with spiced potatoes and peas",
        [("Maida", "0.09"), ("Potatoes", "0.14"), ("Cooking Oil", "0.04"), ("Spices", "0.01")],
    ),
    (
        "Filter Coffee",
        "Beverages",
        "55.00",
        "Authentic brass-tumbler South Indian filter kaapi",
        [("Milk", "0.16"), ("Sugar", "0.018"), ("Spices", "0.008")],
    ),
    (
        "Masala Chai",
        "Beverages",
        "45.00",
        "Simmered aromatic spiced milk tea",
        [("Milk", "0.15"), ("Sugar", "0.018"), ("Ginger", "0.008"), ("Spices", "0.006")],
    ),
    (
        "Gulab Jamun",
        "Desserts",
        "95.00",
        "Warm milk-solid dumplings soaked in cardamom sugar syrup",
        [("Milk", "0.10"), ("Maida", "0.04"), ("Sugar", "0.08"), ("Ghee", "0.02")],
    ),
    (
        "Fresh Lime Soda",
        "Beverages",
        "75.00",
        "Chilled sweet-salted sparkling lime refresher",
        [("Sugar", "0.03"), ("Spices", "0.005")],
    ),
]


def _get_or_create_category(
    session: Session, restaurant_id: UUID, name: str, description: str, order: int
) -> MenuCategory:
    existing = session.scalar(
        select(MenuCategory).where(
            MenuCategory.restaurant_id == restaurant_id,
            MenuCategory.name == name,
        )
    )
    if existing:
        return existing
    cat = MenuCategory(
        restaurant_id=restaurant_id,
        name=name,
        description=description,
        display_order=order,
        is_active=True,
    )
    session.add(cat)
    session.flush()
    return cat


def _get_or_create_ingredient(
    session: Session,
    restaurant_id: UUID,
    name: str,
    unit: str,
    unit_cost: Decimal,
    current_stock: Decimal,
) -> Ingredient:
    existing = session.scalar(
        select(Ingredient).where(
            Ingredient.restaurant_id == restaurant_id,
            Ingredient.name == name,
        )
    )
    if existing:
        return existing
    ing = Ingredient(
        restaurant_id=restaurant_id,
        name=name,
        unit=unit,
        unit_cost=unit_cost,
        current_stock=current_stock,
    )
    session.add(ing)
    session.flush()
    return ing


def _ensure_membership(
    session: Session,
    restaurant_id: UUID,
    email: str,
    role: str,
    branch_id: UUID | None = None,
) -> User | None:
    user = session.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if user is None:
        return None
    existing = session.scalar(
        select(RestaurantMembership).where(
            RestaurantMembership.restaurant_id == restaurant_id,
            RestaurantMembership.user_id == user.id,
        )
    )
    if existing is None:
        session.add(
            RestaurantMembership(
                restaurant_id=restaurant_id,
                user_id=user.id,
                role=role,
                branch_id=branch_id,
            )
        )
        session.flush()
    return user


def seed_spice_garden(session: Session) -> dict[str, int]:
    counts: dict[str, int] = {
        "categories": 0,
        "ingredients": 0,
        "menu_items": 0,
        "recipes": 0,
        "suppliers": 0,
        "customers": 0,
        "orders": 0,
        "sale_lines": 0,
        "payments": 0,
        "waste_records": 0,
        "waste_observations": 0,
        "expenses": 0,
        "campaigns": 0,
        "purchase_orders": 0,
    }

    owner = session.scalar(select(User).where(func.lower(User.email) == OWNER_EMAIL.lower()))
    if owner is None:
        owner = session.scalar(select(User).order_by(User.created_at.asc()).limit(1))
    if owner is None:
        raise RuntimeError("No user found in database to own Spice Garden.")

    restaurant = session.scalar(select(Restaurant).where(Restaurant.name == TARGET_RESTAURANT_NAME))
    if restaurant is None:
        restaurant = Restaurant(
            name=TARGET_RESTAURANT_NAME,
            timezone="Asia/Kolkata",
            currency="INR",
        )
        session.add(restaurant)
        session.flush()

    _ensure_membership(session, restaurant.id, owner.email, "owner", None)

    def _get_or_create_branch(name: str, address: str, phone: str) -> Branch:
        existing = session.scalar(
            select(Branch).where(Branch.restaurant_id == restaurant.id, Branch.name == name)
        )
        if existing:
            return existing
        branch = Branch(
            restaurant_id=restaurant.id,
            name=name,
            timezone="Asia/Kolkata",
            address=address,
            phone=phone,
            is_active=True,
        )
        session.add(branch)
        session.flush()
        return branch

    primary_branch = _get_or_create_branch(
        "Banjara Hills Flagship",
        "Road No. 12, Banjara Hills, Hyderabad",
        "+91-40-2335-4411",
    )
    second_branch = _get_or_create_branch(
        "Jubilee Hills Kitchen",
        "Road No. 36, Jubilee Hills, Hyderabad",
        "+91-40-2355-8822",
    )
    branches = [primary_branch, second_branch]

    # Link Manager and Analyst accounts without altering any password
    _ensure_membership(session, restaurant.id, MANAGER_EMAIL, "manager", primary_branch.id)
    _ensure_membership(session, restaurant.id, ANALYST_EMAIL, "analyst", None)

    currency = restaurant.currency or "INR"
    today = datetime.now(UTC).date()

    # 1. Categories
    cat_map: dict[str, MenuCategory] = {}
    for name, desc, order_idx in CATEGORIES:
        existed = session.scalar(
            select(MenuCategory.id).where(
                MenuCategory.restaurant_id == restaurant.id,
                MenuCategory.name == name,
            )
        )
        cat_map[name] = _get_or_create_category(session, restaurant.id, name, desc, order_idx)
        if existed is None:
            counts["categories"] += 1

    # 2. Ingredients + Branch Stocks
    ingredients: dict[str, Ingredient] = {}
    for name, unit, unit_cost_s, stock_s, low_s, reorder_s in INGREDIENTS_SPEC:
        existed = session.scalar(
            select(Ingredient.id).where(
                Ingredient.restaurant_id == restaurant.id,
                Ingredient.name == name,
            )
        )
        ing = _get_or_create_ingredient(
            session,
            restaurant.id,
            name,
            unit,
            Decimal(unit_cost_s),
            Decimal(stock_s),
        )
        ingredients[name] = ing
        if existed is None:
            counts["ingredients"] += 1

        for idx, br in enumerate(branches):
            br_stock = session.scalar(
                select(BranchIngredientStock).where(
                    BranchIngredientStock.restaurant_id == restaurant.id,
                    BranchIngredientStock.branch_id == br.id,
                    BranchIngredientStock.ingredient_id == ing.id,
                )
            )
            qty = (
                Decimal(stock_s)
                if idx == 0
                else max(
                    Decimal("1.50"), (Decimal(stock_s) * Decimal("0.65")).quantize(Decimal("0.01"))
                )
            )
            if name == "Paneer" and idx == 1:
                qty = Decimal("2.00")
            elif name == "Ghee" and idx == 1:
                qty = Decimal("4.00")
            if br_stock is None:
                br_stock = BranchIngredientStock(
                    restaurant_id=restaurant.id,
                    branch_id=br.id,
                    ingredient_id=ing.id,
                    current_stock=qty,
                    low_stock_threshold=Decimal(low_s),
                    reorder_level=Decimal(reorder_s),
                )
                session.add(br_stock)
                session.flush()
            evaluate_branch_stock_alert(
                session,
                restaurant_id=restaurant.id,
                branch_id=br.id,
                ingredient=ing,
                new_quantity=qty,
            )

    # 3. Menu Items & Recipes
    menu_items: dict[str, MenuItem] = {}
    for item_name, cat_name, price_s, desc, recipe_parts in MENU_ITEMS_SPEC:
        mi = session.scalar(
            select(MenuItem).where(
                MenuItem.restaurant_id == restaurant.id,
                MenuItem.name == item_name,
            )
        )
        if mi is None:
            mi = MenuItem(
                restaurant_id=restaurant.id,
                category_id=cat_map[cat_name].id,
                name=item_name,
                selling_price=Decimal(price_s),
            )
            session.add(mi)
            session.flush()
            counts["menu_items"] += 1
        menu_items[item_name] = mi

        rec = session.scalar(
            select(Recipe).where(
                Recipe.restaurant_id == restaurant.id,
                Recipe.menu_item_id == mi.id,
            )
        )
        if rec is None:
            rec = Recipe(
                restaurant_id=restaurant.id,
                menu_item_id=mi.id,
                yield_quantity=Decimal("1.0000"),
                yield_unit="portion",
            )
            session.add(rec)
            session.flush()
            for ing_name, qty_s in recipe_parts:
                ing = ingredients[ing_name]
                session.add(
                    RecipeIngredient(
                        restaurant_id=restaurant.id,
                        menu_item_id=mi.id,
                        ingredient_id=ing.id,
                        quantity=Decimal(qty_s),
                    )
                )
            counts["recipes"] += 1

    # 4. Suppliers & Supplier Catalog
    suppliers_spec = [
        ("Deccan Grain & Pulses", "orders@deccangrain.in", "+91-98490-11223"),
        ("Telangana Fresh Produce", "supply@tgfresh.in", "+91-98490-22334"),
        ("Nizam Dairy & Poultry", "dispatch@nizamdairy.in", "+91-98490-33445"),
        ("Charminar Spice Traders", "sales@charminarspices.in", "+91-98490-44556"),
    ]
    suppliers: list[Supplier] = []
    for s_name, s_email, s_phone in suppliers_spec:
        sup = session.scalar(
            select(Supplier).where(
                Supplier.restaurant_id == restaurant.id,
                Supplier.name == s_name,
            )
        )
        if sup is None:
            sup = Supplier(
                restaurant_id=restaurant.id,
                name=s_name,
                email=s_email,
                phone=s_phone,
                is_active=True,
            )
            session.add(sup)
            session.flush()
            counts["suppliers"] += 1
        suppliers.append(sup)

    supplier_mapping: dict[str, int] = {
        "Rice": 0,
        "Basmati Rice": 0,
        "Wheat Flour": 0,
        "Maida": 0,
        "Lentils": 0,
        "Sugar": 0,
        "Potatoes": 1,
        "Onions": 1,
        "Tomatoes": 1,
        "Green Chillies": 1,
        "Ginger": 1,
        "Garlic": 1,
        "Vegetables": 1,
        "Milk": 2,
        "Paneer": 2,
        "Chicken": 2,
        "Ghee": 2,
        "Cooking Oil": 3,
        "Spices": 3,
    }
    for ing_name, sup_idx in supplier_mapping.items():
        ing = ingredients[ing_name]
        sup = suppliers[sup_idx]
        existing_cat = session.scalar(
            select(SupplierIngredient.id).where(
                SupplierIngredient.restaurant_id == restaurant.id,
                SupplierIngredient.supplier_id == sup.id,
                SupplierIngredient.ingredient_id == ing.id,
            )
        )
        if existing_cat is None:
            session.add(
                SupplierIngredient(
                    restaurant_id=restaurant.id,
                    supplier_id=sup.id,
                    ingredient_id=ing.id,
                    supplier_sku=f"SG-{ing_name[:4].upper()}",
                    purchase_unit=ing.unit,
                    unit_price=ing.unit_cost,
                    min_order_quantity=Decimal("10.00"),
                    lead_time_days=1 if sup_idx in (1, 2) else 2,
                    is_preferred=True,
                )
            )

    # 5. Customers
    customers_spec = [
        ("Ananya Reddy", "ananya.reddy@spicegarden.demo", "+91-90001-10101", "vip", 14),
        ("Karthik Rao", "karthik.rao@spicegarden.demo", "+91-90001-10102", "vip", 28),
        ("Meenakshi Iyer", "meenakshi.iyer@spicegarden.demo", "+91-90001-10103", "regular", 19),
        ("Suresh Varma", "suresh.varma@spicegarden.demo", "+91-90001-10104", "corporate", 32),
        ("Divya Nair", "divya.nair@spicegarden.demo", "+91-90001-10105", "regular", 9),
        ("Rohan Kulkarni", "rohan.kulkarni@spicegarden.demo", "+91-90001-10106", "regular", 24),
        ("Fatima Begum", "fatima.begum@spicegarden.demo", "+91-90001-10107", "vip", 36),
        ("Arvind Sharma", "arvind.sharma@spicegarden.demo", "+91-90001-10108", "corporate", 4),
    ]
    customers: list[Customer] = []
    for c_name, c_email, c_phone, c_cat, created_days_ago in customers_spec:
        cust = session.scalar(
            select(Customer).where(
                Customer.restaurant_id == restaurant.id,
                Customer.email == c_email,
            )
        )
        if cust is None:
            cust = Customer(
                restaurant_id=restaurant.id,
                name=c_name,
                email=c_email,
                phone=c_phone,
                customer_category=c_cat,
                created_at=datetime.now(UTC) - timedelta(days=created_days_ago),
            )
            session.add(cust)
            session.flush()
            counts["customers"] += 1
        customers.append(cust)

    # 6. Ingestion source & import container
    source = session.scalar(
        select(DataSource).where(
            DataSource.restaurant_id == restaurant.id,
            DataSource.source_name == "Spice Garden POS Seed",
        )
    )
    if source is None:
        source = DataSource(
            restaurant_id=restaurant.id,
            branch_id=primary_branch.id,
            source_name="Spice Garden POS Seed",
            source_type="external_pos_api",
            description="Deterministic 45-day restaurant business history for Spice Garden",
            created_by=owner.id,
            is_active=True,
        )
        session.add(source)
        session.flush()

    ds_import = session.scalar(
        select(DatasetImport).where(
            DatasetImport.restaurant_id == restaurant.id,
            DatasetImport.file_hash == "spice_garden_pos_45d_v1",
        )
    )
    if ds_import is None:
        ds_import = DatasetImport(
            restaurant_id=restaurant.id,
            branch_id=primary_branch.id,
            data_source_id=source.id,
            created_by=owner.id,
            dataset_type="sales",
            filename="spice_garden_45d_pos.csv",
            file_hash="spice_garden_pos_45d_v1",
            file_size=65536,
            file_type="csv",
            status="completed",
            total_rows=180,
            accepted_rows=180,
            rejected_rows=0,
            date_range_start=today - timedelta(days=44),
            date_range_end=today,
            completed_at=datetime.now(UTC),
        )
        session.add(ds_import)
        session.flush()

    # 7. 45 Days of Orders, SaleLines, Payments, TrainingSalesDaily & TrainingInventoryDaily
    day_items_rotation: list[tuple[str, int, int]] = [
        ("Masala Dosa", 8, 12),
        ("Plain Dosa", 5, 12),
        ("Idli", 9, 9),
        ("Vada", 6, 9),
        ("Veg Meals", 6, 13),
        ("Chicken Biryani", 9, 20),
        ("Veg Biryani", 5, 20),
        ("Paneer Butter Masala", 5, 21),
        ("Butter Naan", 10, 21),
        ("Chicken 65", 4, 19),
        ("Gobi Manchurian", 4, 19),
        ("Samosa", 7, 17),
        ("Filter Coffee", 11, 8),
        ("Masala Chai", 9, 17),
        ("Gulab Jamun", 5, 21),
        ("Fresh Lime Soda", 6, 14),
    ]
    pay_methods = ["upi", "card", "cash", "upi", "card"]

    for day_offset in range(44, -1, -1):
        bdate = today - timedelta(days=day_offset)
        weekend_mult = Decimal("1.28") if bdate.weekday() >= 5 else Decimal("1.00")
        for b_idx, branch in enumerate(branches):
            branch_factor = Decimal("1.00") if b_idx == 0 else Decimal("0.72")
            ext_ref = f"SG-ORD-{b_idx}-{bdate.isoformat()}"
            order = session.scalar(
                select(Order).where(
                    Order.restaurant_id == restaurant.id,
                    Order.order_number == ext_ref,
                )
            )
            if order is None:
                slot_hour = 13 if (day_offset + b_idx) % 2 == 0 else 20
                ordered_dt = datetime.combine(bdate, time(slot_hour, 25), tzinfo=UTC)
                cust = customers[(day_offset + b_idx) % len(customers)]
                order = Order(
                    restaurant_id=restaurant.id,
                    branch_id=branch.id,
                    customer_id=cust.id,
                    created_by_id=owner.id,
                    order_number=ext_ref,
                    status="completed",
                    currency=currency,
                    business_date=bdate,
                    ordered_at=ordered_dt,
                    completed_at=ordered_dt + timedelta(minutes=22),
                )
                session.add(order)
                session.flush()
                counts["orders"] += 1

                day_total = Decimal("0")
                # Pick 6 distinct items per branch per day so all 16 dishes cycle heavily
                start_i = (day_offset + b_idx * 3) % len(day_items_rotation)
                picked_indices = [(start_i + step) % len(day_items_rotation) for step in range(8)]
                for idx_i in picked_indices:
                    iname, base_qty, _hour = day_items_rotation[idx_i]
                    mi = menu_items[iname]
                    qty = max(
                        Decimal("1"),
                        (Decimal(base_qty) * weekend_mult * branch_factor).quantize(Decimal("1")),
                    )
                    total_amt = (qty * mi.selling_price).quantize(Decimal("0.01"))
                    day_total += total_amt
                    oi = OrderItem(
                        restaurant_id=restaurant.id,
                        order_id=order.id,
                        menu_item_id=mi.id,
                        item_name=mi.name,
                        quantity=qty,
                        unit_price=mi.selling_price,
                    )
                    session.add(oi)
                    session.flush()
                    session.add(
                        SaleLine(
                            restaurant_id=restaurant.id,
                            branch_id=branch.id,
                            order_item_id=oi.id,
                            business_date=bdate,
                            item_name=mi.name,
                            quantity=qty,
                            unit_price=mi.selling_price,
                            total_amount=total_amt,
                            source="order",
                        )
                    )
                    counts["sale_lines"] += 1

                    # Record TrainingSalesDaily cleanly
                    rec_hash = hashlib.sha256(
                        f"SG:{branch.id}:{bdate.isoformat()}:{mi.id}".encode()
                    ).hexdigest()
                    if (
                        session.scalar(
                            select(TrainingSalesDaily.id).where(
                                TrainingSalesDaily.restaurant_id == restaurant.id,
                                TrainingSalesDaily.source_record_hash == rec_hash,
                            )
                        )
                        is None
                    ):
                        cat_label = next(
                            c_name for n, c_name, *_ in MENU_ITEMS_SPEC if n == mi.name
                        )
                        session.add(
                            TrainingSalesDaily(
                                restaurant_id=restaurant.id,
                                branch_id=branch.id,
                                data_source_id=source.id,
                                import_id=ds_import.id,
                                business_date=bdate,
                                menu_item_id=mi.id,
                                item_name=mi.name,
                                category=cat_label,
                                quantity_sold=qty,
                                order_count=max(1, int(qty // 2)),
                                gross_revenue=total_amt,
                                discount_amount=Decimal("0"),
                                net_revenue=total_amt,
                                unit_price=mi.selling_price,
                                source_record_hash=rec_hash,
                            )
                        )

                # Payment transaction
                pm = pay_methods[(day_offset + b_idx) % len(pay_methods)]
                p_ref = f"SG-PAY-{b_idx}-{bdate.isoformat()}"
                if (
                    session.scalar(
                        select(PaymentTransaction.id).where(
                            PaymentTransaction.restaurant_id == restaurant.id,
                            PaymentTransaction.reference_code == p_ref,
                        )
                    )
                    is None
                ):
                    session.add(
                        PaymentTransaction(
                            restaurant_id=restaurant.id,
                            branch_id=branch.id,
                            order_id=order.id,
                            payment_method=pm,
                            payment_status="paid" if day_offset > 0 else "pending",
                            amount=day_total,
                            currency=currency,
                            reference_code=p_ref,
                            transaction_date=bdate,
                        )
                    )
                    counts["payments"] += 1

            # Daily training inventory snapshots
            if b_idx == 0:
                for inv_ing_name in ("Basmati Rice", "Chicken", "Paneer", "Rice", "Milk", "Onions"):
                    inv_ing = ingredients[inv_ing_name]
                    exists_ti = session.scalar(
                        select(TrainingInventoryDaily.id).where(
                            TrainingInventoryDaily.restaurant_id == restaurant.id,
                            TrainingInventoryDaily.branch_id == branch.id,
                            TrainingInventoryDaily.business_date == bdate,
                            TrainingInventoryDaily.ingredient_id == inv_ing.id,
                        )
                    )
                    if exists_ti is None:
                        inv_hash = hashlib.sha256(
                            f"SG-INV:{branch.id}:{bdate.isoformat()}:{inv_ing.id}".encode()
                        ).hexdigest()
                        consumed = Decimal("4.50") if inv_ing_name != "Chicken" else Decimal("6.20")
                        wasted = Decimal("0.20") if day_offset % 5 == 0 else Decimal("0.00")
                        received_q = Decimal("10.00") if day_offset % 7 == 0 else Decimal("0.00")
                        session.add(
                            TrainingInventoryDaily(
                                restaurant_id=restaurant.id,
                                branch_id=branch.id,
                                data_source_id=source.id,
                                import_id=ds_import.id,
                                business_date=bdate,
                                ingredient_id=inv_ing.id,
                                ingredient_name=inv_ing.name,
                                opening_quantity=Decimal("32.00"),
                                received_quantity=received_q,
                                consumed_quantity=consumed,
                                wasted_quantity=wasted,
                                closing_quantity=Decimal("27.50") - wasted,
                                unit=inv_ing.unit,
                                unit_cost=inv_ing.unit_cost,
                                source_record_hash=inv_hash,
                            )
                        )

    # 8. Waste records covering ALL 6 waste categories + 16 daily observations for prep suggestions
    waste_entries: list[tuple[int, str, str, str, str]] = [
        (2, "Paneer", "0.80", "over_preparation", "Evening paneer batch leftover"),
        (4, "Tomatoes", "1.60", "spoilage", "Warm storage bruising"),
        (6, "Chicken", "1.10", "expired", "Walk-in chiller date limit reached"),
        (9, "Maida", "1.40", "damaged", "Moisture tear in sack"),
        (12, "Rice", "2.00", "unsold", "Late-night buffet surplus"),
        (15, "Milk", "1.80", "preparation_mistakes", "Scorched kettle batch"),
    ]
    for d_off, ing_name, q_str, w_cat, reason_txt in waste_entries:
        wdate = today - timedelta(days=d_off)
        ing = ingredients[ing_name]
        existing_w = session.scalar(
            select(WasteRecord.id).where(
                WasteRecord.restaurant_id == restaurant.id,
                WasteRecord.business_date == wdate,
                WasteRecord.ingredient_id == ing.id,
                WasteRecord.waste_category == w_cat,
            )
        )
        if existing_w is None:
            session.add(
                WasteRecord(
                    restaurant_id=restaurant.id,
                    created_by=owner.id,
                    branch_id=primary_branch.id,
                    ingredient_id=ing.id,
                    business_date=wdate,
                    item_name=ing.name,
                    quantity=Decimal(q_str),
                    unit=ing.unit,
                    reason=reason_txt,
                    waste_category=w_cat,
                )
            )
            counts["waste_records"] += 1

    for d_off in range(1, 17):
        obs_date = today - timedelta(days=d_off)
        for item_nm, prep_q, disc_q in [
            ("Masala Dosa", "24.00", "1.50"),
            ("Chicken Biryani", "22.00", "1.00"),
            ("Idli", "20.00", "1.00"),
        ]:
            existing_obs = session.scalar(
                select(WasteDailyObservation.id).where(
                    WasteDailyObservation.restaurant_id == restaurant.id,
                    WasteDailyObservation.branch_id == primary_branch.id,
                    WasteDailyObservation.business_date == obs_date,
                    func.lower(WasteDailyObservation.item_name) == item_nm.lower(),
                )
            )
            if existing_obs is None:
                session.add(
                    WasteDailyObservation(
                        restaurant_id=restaurant.id,
                        branch_id=primary_branch.id,
                        created_by=owner.id,
                        business_date=obs_date,
                        item_name=item_nm,
                        prepared_quantity=Decimal(prep_q),
                        discarded_quantity=Decimal(disc_q),
                    )
                )
                counts["waste_observations"] += 1

    # 9. Operational Expenses & Marketing Campaigns
    expenses_spec = [
        (3, "Rent", "65000.00", "Banjara Hills flagship monthly lease", "SG-EXP-RENT-BH"),
        (3, "Rent", "42000.00", "Jubilee Hills kitchen monthly lease", "SG-EXP-RENT-JH"),
        (5, "Staff Wages", "92000.00", "Kitchen & service team payroll", "SG-EXP-PAYROLL"),
        (8, "Utilities", "18400.00", "Electricity, PNG gas, and water utility bill", "SG-EXP-UTIL"),
        (11, "Packaging", "7250.00", "Eco-friendly biryani boxes & dosa foil", "SG-EXP-PACK"),
        (14, "Delivery Commission", "11400.00", "Aggregator logistics settlement", "SG-EXP-DELIV"),
    ]
    for d_off, exp_cat, exp_amt, exp_desc, ref_code in expenses_spec:
        if (
            session.scalar(
                select(Expense.id).where(
                    Expense.restaurant_id == restaurant.id,
                    Expense.receipt_reference == ref_code,
                )
            )
            is None
        ):
            session.add(
                Expense(
                    restaurant_id=restaurant.id,
                    branch_id=primary_branch.id,
                    created_by_id=owner.id,
                    category=exp_cat,
                    amount=Decimal(exp_amt),
                    currency=currency,
                    expense_date=today - timedelta(days=d_off),
                    description=exp_desc,
                    receipt_reference=ref_code,
                )
            )
            counts["expenses"] += 1

    campaigns_spec = [
        ("Weekend Hyderabadi Biryani Fest", "14500.00", 5200, 410, 12),
        ("Morning Filter Coffee & Tiffin Combo", "8200.00", 3400, 295, 22),
    ]
    for c_name, c_spend, c_clicks, c_conv, d_off in campaigns_spec:
        if (
            session.scalar(
                select(MarketingCampaign.id).where(
                    MarketingCampaign.restaurant_id == restaurant.id,
                    MarketingCampaign.campaign_name == c_name,
                )
            )
            is None
        ):
            session.add(
                MarketingCampaign(
                    restaurant_id=restaurant.id,
                    campaign_name=c_name,
                    spend=Decimal(c_spend),
                    currency=currency,
                    clicks=c_clicks,
                    conversions=c_conv,
                    campaign_date=today - timedelta(days=d_off),
                )
            )
            counts["campaigns"] += 1

    # 10. Multi-status POs (Received, Partially Received, Submitted, Pending Approval, Draft)
    po_defs: list[tuple[str, str, int, UUID, list[tuple[str, str, str, str]]]] = [
        (
            "SG-PO-RECEIVED-01",
            "received",
            0,
            primary_branch.id,
            [("Basmati Rice", "40.00", "115.00", "40.00"), ("Lentils", "25.00", "110.00", "25.00")],
        ),
        (
            "SG-PO-PARTIAL-02",
            "partially_received",
            2,
            primary_branch.id,
            [("Chicken", "30.00", "240.00", "18.00"), ("Paneer", "15.00", "360.00", "10.00")],
        ),
        (
            "SG-PO-SUBMITTED-03",
            "submitted",
            1,
            second_branch.id,
            [("Tomatoes", "25.00", "42.00", "0.00"), ("Onions", "35.00", "38.00", "0.00")],
        ),
        (
            "SG-PO-PENDING-04",
            "pending_approval",
            3,
            primary_branch.id,
            [("Ghee", "12.00", "580.00", "0.00"), ("Spices", "8.00", "420.00", "0.00")],
        ),
        (
            "SG-PO-DRAFT-05",
            "draft",
            2,
            second_branch.id,
            [("Paneer", "12.00", "360.00", "0.00")],
        ),
    ]
    for note_ref, po_status, sup_idx, br_id, items_spec in po_defs:
        existing_po = session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.restaurant_id == restaurant.id,
                PurchaseOrder.notes == note_ref,
            )
        )
        if existing_po is not None:
            continue
        po = PurchaseOrder(
            restaurant_id=restaurant.id,
            branch_id=br_id,
            supplier_id=suppliers[sup_idx].id,
            created_by_id=owner.id,
            status=po_status,
            currency=currency,
            tax_amount=Decimal("250.00")
            if po_status in {"received", "partially_received"}
            else Decimal("0.00"),
            payment_status="paid"
            if po_status == "received"
            else ("partial" if po_status == "partially_received" else "unpaid"),
            ordered_at=datetime.now(UTC) - timedelta(days=5),
            expected_at=datetime.now(UTC) + timedelta(days=2),
            received_at=datetime.now(UTC) - timedelta(days=2) if po_status == "received" else None,
            approved_by_id=owner.id
            if po_status in {"received", "partially_received", "submitted"}
            else None,
            approved_at=datetime.now(UTC) - timedelta(days=4)
            if po_status in {"received", "partially_received", "submitted"}
            else None,
            notes=note_ref,
        )
        session.add(po)
        session.flush()
        counts["purchase_orders"] += 1
        received_val = Decimal("0")
        for ing_nm, qty_ord_s, u_cost_s, qty_rec_s in items_spec:
            ing = ingredients[ing_nm]
            poi = PurchaseOrderItem(
                restaurant_id=restaurant.id,
                purchase_order_id=po.id,
                ingredient_id=ing.id,
                quantity_ordered=Decimal(qty_ord_s),
                unit_cost=Decimal(u_cost_s),
            )
            session.add(poi)
            session.flush()
            qty_rec = Decimal(qty_rec_s)
            if qty_rec > 0:
                received_val += qty_rec * Decimal(u_cost_s)
                session.add(
                    InventoryTransaction(
                        restaurant_id=restaurant.id,
                        branch_id=br_id,
                        ingredient_id=ing.id,
                        purchase_order_item_id=poi.id,
                        recorded_by_id=owner.id,
                        movement_type="purchase_receipt",
                        quantity_delta=qty_rec,
                        occurred_at=datetime.now(UTC) - timedelta(days=2),
                        note=f"Initial receipt for {note_ref}",
                    )
                )
        if received_val > 0:
            session.add(
                Expense(
                    restaurant_id=restaurant.id,
                    branch_id=br_id,
                    created_by_id=owner.id,
                    category="Ingredients & Procurement",
                    amount=(received_val + po.tax_amount).quantize(Decimal("0.01")),
                    currency=currency,
                    expense_date=today - timedelta(days=2),
                    description=f"Procurement stock receipt for {note_ref}",
                    receipt_reference=note_ref,
                    purchase_order_id=po.id,
                )
            )
            counts["expenses"] += 1

    session.commit()

    # 11. Run deterministic Demand Forecast for both restaurant-wide & primary branch if missing
    has_global_fc = session.scalar(
        select(ForecastRun.id).where(
            ForecastRun.restaurant_id == restaurant.id,
            ForecastRun.branch_id.is_(None),
            ForecastRun.status == "ready",
        )
    )
    if has_global_fc is None:
        build_demand_forecast(
            session,
            restaurant.id,
            owner.id,
            horizon_days=7,
            branch_id=None,
            method="day_of_week",
        )
    has_branch_fc = session.scalar(
        select(ForecastRun.id).where(
            ForecastRun.restaurant_id == restaurant.id,
            ForecastRun.branch_id == primary_branch.id,
            ForecastRun.status == "ready",
        )
    )
    if has_branch_fc is None:
        build_demand_forecast(
            session,
            restaurant.id,
            owner.id,
            horizon_days=7,
            branch_id=primary_branch.id,
            method="day_of_week",
        )

    # 12. Train & activate ML sales forecast & anomalies if missing
    has_active_fc = session.scalar(
        select(MlModelVersion.id).where(
            MlModelVersion.restaurant_id == restaurant.id,
            MlModelVersion.model_type == "sales_forecast",
            MlModelVersion.model_status == "active",
        )
    )
    if has_active_fc is None:
        queued_fc = queue_training_run(
            session,
            restaurant.id,
            MlTrainingRunCreate(
                model_type="sales_forecast",
                algorithm="hist_gradient_boosting",
                branch_id=primary_branch.id,
            ),
        )
        run_res = execute_training_run(session, queued_fc.id)
        if run_res.status == "completed":
            ver = session.scalar(
                select(MlModelVersion)
                .where(
                    MlModelVersion.restaurant_id == restaurant.id,
                    MlModelVersion.training_run_id == run_res.id,
                )
                .limit(1)
            )
            if ver is not None:
                activate_model_version(session, restaurant.id, ver.id)
                generate_ml_forecasts(
                    session,
                    restaurant.id,
                    model_type="sales_forecast",
                    horizon_days=7,
                    branch_id=primary_branch.id,
                )

        for anom_type in ("revenue_anomaly", "inventory_anomaly"):
            queued_anom = queue_training_run(
                session,
                restaurant.id,
                MlTrainingRunCreate(
                    model_type=anom_type,
                    algorithm="isolation_forest",
                    branch_id=primary_branch.id,
                ),
            )
            execute_training_run(session, queued_anom.id)

    return counts


def main() -> None:
    factory = get_session_factory()
    with factory() as session:
        summary = seed_spice_garden(session)
        print("Seeded Spice Garden – Indian Restaurant (INR) summary:", summary)


if __name__ == "__main__":
    main()
