"""Idempotent, realistic INR business dataset seeder for local/dev BizMind demonstration.

Targets "SR Restaurant" (INR) without deleting or overwriting existing users or other
restaurants. Safe to run repeatedly; uses deterministic natural keys and idempotency guards.

Usage (PowerShell from D:\\major_project\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.seed_indian_business
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    BranchIngredientStock,
    Customer,
    DatasetImport,
    DataSource,
    Expense,
    Ingredient,
    InventoryTransaction,
    MarketingCampaign,
    MenuCategory,
    MenuItem,
    Order,
    OrderItem,
    PaymentTransaction,
    PurchaseOrder,
    PurchaseOrderItem,
    Recipe,
    RecipeIngredient,
    Restaurant,
    SaleLine,
    Supplier,
    SupplierIngredient,
    TrainingInventoryDaily,
    TrainingSalesDaily,
    User,
    WasteRecord,
)
from app.db.session import get_session_factory
from app.schemas.ml import MlTrainingRunCreate
from app.services.inventory_alerts import evaluate_branch_stock_alert
from app.services.ml_pipeline import (
    activate_model_version,
    execute_training_run,
    generate_ml_forecasts,
    queue_training_run,
)

TARGET_RESTAURANT_NAME = "SR Restaurant"
OWNER_EMAIL = "srijareddy2504@gmail.com"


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


def _get_or_create_menu_item(
    session: Session,
    restaurant_id: UUID,
    category_id: UUID,
    name: str,
    selling_price: Decimal,
) -> MenuItem:
    existing = session.scalar(
        select(MenuItem).where(
            MenuItem.restaurant_id == restaurant_id,
            MenuItem.name == name,
        )
    )
    if existing:
        return existing
    item = MenuItem(
        restaurant_id=restaurant_id,
        category_id=category_id,
        name=name,
        selling_price=selling_price,
    )
    session.add(item)
    session.flush()
    return item


def seed_sr_restaurant(session: Session, today: date | None = None) -> dict[str, int]:
    """Seed realistic Indian restaurant data into SR Restaurant idempotently."""
    today = today or date.today()
    counts: dict[str, int] = {
        "categories": 0,
        "ingredients": 0,
        "menu_items": 0,
        "customers": 0,
        "orders": 0,
        "payments": 0,
        "expenses": 0,
        "waste_records": 0,
        "campaigns": 0,
        "suppliers": 0,
        "purchase_orders": 0,
        "training_sales_daily": 0,
        "training_inventory_daily": 0,
    }

    restaurant = session.scalar(select(Restaurant).where(Restaurant.name == TARGET_RESTAURANT_NAME))
    if restaurant is None:
        raise RuntimeError(f"Restaurant {TARGET_RESTAURANT_NAME!r} was not found.")

    owner = session.scalar(select(User).where(User.email == OWNER_EMAIL))
    if owner is None:
        owner = session.scalar(select(User).limit(1))
    if owner is None:
        raise RuntimeError("No user found in users table to attribute created records.")

    branches = list(
        session.scalars(
            select(Branch)
            .where(Branch.restaurant_id == restaurant.id, Branch.is_active.is_(True))
            .order_by(Branch.name)
        ).all()
    )
    if not branches:
        raise RuntimeError(f"No active branches found for {TARGET_RESTAURANT_NAME!r}.")

    primary_branch = branches[0]
    secondary_branch = branches[1] if len(branches) > 1 else branches[0]
    currency = restaurant.currency

    # 1. Categories
    cat_specs = [
        ("Biryani & Rice", "Authentic dum biryanis and aromatic rice bowls", 1),
        ("Tandoor & Starters", "Clay-oven kebabs and regional starters", 2),
        ("Curries & Gravies", "Rich north and south Indian signature gravies", 3),
        ("Indian Breads", "Freshly baked naans, rotis, and parathas", 4),
        ("Beverages & Desserts", "House chai, lassi, and classic sweets", 5),
    ]
    categories: dict[str, MenuCategory] = {}
    for cname, desc, order_idx in cat_specs:
        before = session.scalar(
            select(MenuCategory.id).where(
                MenuCategory.restaurant_id == restaurant.id,
                MenuCategory.name == cname,
            )
        )
        categories[cname] = _get_or_create_category(session, restaurant.id, cname, desc, order_idx)
        if before is None:
            counts["categories"] += 1

    # 2. Ingredients
    ing_specs = [
        ("Basmati Rice", "kg", Decimal("115.00"), Decimal("48.00")),
        ("Chicken Fresh Cut", "kg", Decimal("240.00"), Decimal("24.00")),
        ("Mutton Boneless", "kg", Decimal("720.00"), Decimal("14.00")),
        ("Paneer Blocks", "kg", Decimal("380.00"), Decimal("18.00")),
        ("Fresh Fish Fillet", "kg", Decimal("420.00"), Decimal("2.00")),
        ("Ghee & Butter", "kg", Decimal("560.00"), Decimal("12.00")),
        ("Biryani Spice Blend", "kg", Decimal("480.00"), Decimal("4.00")),
        ("Tomatoes & Onions", "kg", Decimal("42.00"), Decimal("40.00")),
        ("Wheat Flour & Maida", "kg", Decimal("48.00"), Decimal("35.00")),
        ("Mango Pulp & Curd", "litre", Decimal("110.00"), Decimal("22.00")),
        ("Tea Leaves & Milk", "litre", Decimal("68.00"), Decimal("30.00")),
        ("Cashew & Saffron Mix", "kg", Decimal("950.00"), Decimal("0.00")),
    ]
    ingredients: dict[str, Ingredient] = {}
    for iname, unit, cost, qty in ing_specs:
        before = session.scalar(
            select(Ingredient.id).where(
                Ingredient.restaurant_id == restaurant.id, Ingredient.name == iname
            )
        )
        ingredients[iname] = _get_or_create_ingredient(
            session, restaurant.id, iname, unit, cost, qty
        )
        if before is None:
            counts["ingredients"] += 1

    # Branch ingredient stocks (ensuring realistic healthy + low + critical + out of stock)
    for b_idx, branch in enumerate(branches):
        for iname, _unit, _cost, base_qty in ing_specs:
            ing = ingredients[iname]
            existing_stock = session.scalar(
                select(BranchIngredientStock).where(
                    BranchIngredientStock.restaurant_id == restaurant.id,
                    BranchIngredientStock.branch_id == branch.id,
                    BranchIngredientStock.ingredient_id == ing.id,
                )
            )
            if existing_stock is None:
                qty = base_qty if b_idx == 0 else max(Decimal("0.00"), base_qty - Decimal("1.00"))
                if iname == "Cashew & Saffron Mix":
                    qty = Decimal("0.00")
                elif iname == "Fresh Fish Fillet":
                    qty = Decimal("2.00")
                elif iname == "Biryani Spice Blend":
                    qty = Decimal("4.00")
                stock_row = BranchIngredientStock(
                    restaurant_id=restaurant.id,
                    branch_id=branch.id,
                    ingredient_id=ing.id,
                    current_stock=qty,
                    low_stock_threshold=Decimal("5.00"),
                    reorder_level=Decimal("10.00"),
                )
                session.add(stock_row)
                session.flush()
                if qty > 0:
                    session.add(
                        InventoryTransaction(
                            restaurant_id=restaurant.id,
                            branch_id=branch.id,
                            ingredient_id=ing.id,
                            movement_type="adjustment",
                            quantity_delta=qty,
                            note="Seeded Indian restaurant opening balance",
                            recorded_by_id=owner.id,
                        )
                    )
                evaluate_branch_stock_alert(
                    session,
                    restaurant_id=restaurant.id,
                    branch_id=branch.id,
                    ingredient=ing,
                    new_quantity=qty,
                )

    # 3. Menu Items & Recipes
    menu_specs: list[tuple[str, str, Decimal, str, list[tuple[str, Decimal]]]] = [
        (
            "Biryani & Rice",
            "Hyderabadi Chicken Dum Biryani",
            Decimal("320.00"),
            "Slow-cooked saffron basmati rice layered with marinated chicken",
            [
                ("Basmati Rice", Decimal("0.22")),
                ("Chicken Fresh Cut", Decimal("0.20")),
                ("Biryani Spice Blend", Decimal("0.03")),
                ("Ghee & Butter", Decimal("0.03")),
            ],
        ),
        (
            "Biryani & Rice",
            "Mutton Nizami Biryani",
            Decimal("420.00"),
            "Royal slow-simmered tender mutton biryani with fried onions",
            [
                ("Basmati Rice", Decimal("0.22")),
                ("Mutton Boneless", Decimal("0.18")),
                ("Biryani Spice Blend", Decimal("0.03")),
                ("Ghee & Butter", Decimal("0.03")),
            ],
        ),
        (
            "Curries & Gravies",
            "Paneer Butter Masala",
            Decimal("260.00"),
            "Chargrilled cottage cheese simmered in creamy tomato gravy",
            [
                ("Paneer Blocks", Decimal("0.18")),
                ("Tomatoes & Onions", Decimal("0.25")),
                ("Ghee & Butter", Decimal("0.04")),
            ],
        ),
        (
            "Tandoor & Starters",
            "Tandoori Chicken Half",
            Decimal("290.00"),
            "Smoky clay-oven spiced chicken served with mint chutney",
            [
                ("Chicken Fresh Cut", Decimal("0.35")),
                ("Biryani Spice Blend", Decimal("0.02")),
                ("Ghee & Butter", Decimal("0.02")),
            ],
        ),
        (
            "Tandoor & Starters",
            "Apollo Fish Fry",
            Decimal("340.00"),
            "Hyderabadi spiced crisp boneless fish tossed with curry leaves",
            [
                ("Fresh Fish Fillet", Decimal("0.22")),
                ("Biryani Spice Blend", Decimal("0.02")),
                ("Tomatoes & Onions", Decimal("0.08")),
            ],
        ),
        (
            "Tandoor & Starters",
            "Gobi Manchurian",
            Decimal("195.00"),
            "Crispy florets tossed in Indo-Chinese garlic chili glaze",
            [("Tomatoes & Onions", Decimal("0.20")), ("Wheat Flour & Maida", Decimal("0.08"))],
        ),
        (
            "Curries & Gravies",
            "Dal Tadka",
            Decimal("185.00"),
            "Tempered yellow lentils with roasted cumin and desi ghee",
            [("Tomatoes & Onions", Decimal("0.15")), ("Ghee & Butter", Decimal("0.02"))],
        ),
        (
            "Indian Breads",
            "Butter Naan",
            Decimal("55.00"),
            "Soft leavened tandoor bread brushed with butter",
            [("Wheat Flour & Maida", Decimal("0.12")), ("Ghee & Butter", Decimal("0.02"))],
        ),
        (
            "Beverages & Desserts",
            "Irani Chai & Osmania",
            Decimal("70.00"),
            "Classic dum tea paired with two crisp Osmania biscuits",
            [("Tea Leaves & Milk", Decimal("0.20")), ("Wheat Flour & Maida", Decimal("0.06"))],
        ),
        (
            "Beverages & Desserts",
            "Mango Lassi",
            Decimal("95.00"),
            "Chilled Alphonso mango churned with fresh thick curd",
            [("Mango Pulp & Curd", Decimal("0.28"))],
        ),
        (
            "Beverages & Desserts",
            "Double Ka Meetha",
            Decimal("130.00"),
            "Rich saffron bread pudding garnished with roasted cashews",
            [
                ("Wheat Flour & Maida", Decimal("0.08")),
                ("Ghee & Butter", Decimal("0.04")),
                ("Cashew & Saffron Mix", Decimal("0.03")),
            ],
        ),
    ]
    menu_items: dict[str, MenuItem] = {}
    for cname, mname, price, _desc, recipe_lines in menu_specs:
        before = session.scalar(
            select(MenuItem.id).where(
                MenuItem.restaurant_id == restaurant.id, MenuItem.name == mname
            )
        )
        mitem = _get_or_create_menu_item(session, restaurant.id, categories[cname].id, mname, price)
        menu_items[mname] = mitem
        if before is None:
            counts["menu_items"] += 1

        if (
            session.scalar(
                select(Recipe.id).where(
                    Recipe.restaurant_id == restaurant.id, Recipe.menu_item_id == mitem.id
                )
            )
            is None
        ):
            session.add(
                Recipe(
                    restaurant_id=restaurant.id,
                    menu_item_id=mitem.id,
                    yield_quantity=Decimal("1.0"),
                    yield_unit="portion",
                )
            )
            session.flush()
        for ing_name, req_qty in recipe_lines:
            ing = ingredients[ing_name]
            if (
                session.scalar(
                    select(RecipeIngredient.ingredient_id).where(
                        RecipeIngredient.restaurant_id == restaurant.id,
                        RecipeIngredient.menu_item_id == mitem.id,
                        RecipeIngredient.ingredient_id == ing.id,
                    )
                )
                is None
            ):
                session.add(
                    RecipeIngredient(
                        restaurant_id=restaurant.id,
                        menu_item_id=mitem.id,
                        ingredient_id=ing.id,
                        quantity=req_qty,
                    )
                )

    # 4. Customers across prior and current windows (INR Indian patrons)
    cust_specs = [
        ("Aarav Sharma", "aarav.sharma@customer.in", "+91-9848011101", "vip", 55),
        ("Priya Reddy", "priya.reddy@customer.in", "+91-9848011102", "vip", 48),
        ("Rohan Verma", "rohan.verma@customer.in", "+91-9848011103", "regular", 42),
        ("Ananya Nair", "ananya.nair@customer.in", "+91-9848011104", "regular", 38),
        ("Karthik Rao", "karthik.rao@customer.in", "+91-9848011105", "at_risk", 34),
        ("Sneha Kulkarni", "sneha.k@customer.in", "+91-9848011106", "vip", 26),
        ("Vikram Patel", "vikram.patel@customer.in", "+91-9848011107", "regular", 22),
        ("Divya Krishnan", "divya.k@customer.in", "+91-9848011108", "regular", 19),
        ("Siddharth Joshi", "siddharth.j@customer.in", "+91-9848011109", "new", 14),
        ("Meera Iyer", "meera.iyer@customer.in", "+91-9848011110", "vip", 11),
        ("Arjun Deshmukh", "arjun.d@customer.in", "+91-9848011111", "regular", 8),
        ("Kavya Menon", "kavya.menon@customer.in", "+91-9848011112", "new", 6),
        ("Nikhil Gupta", "nikhil.gupta@customer.in", "+91-9848011113", "new", 4),
        ("Pooja Chawla", "pooja.c@customer.in", "+91-9848011114", "new", 2),
        ("Harsha Vardhan", "harsha.v@customer.in", "+91-9848011115", "vip", 1),
    ]
    customers: list[Customer] = []
    for full_name, email, phone, seg, days_ago in cust_specs:
        existing_c = session.scalar(
            select(Customer).where(Customer.restaurant_id == restaurant.id, Customer.email == email)
        )
        if existing_c is None:
            created_dt = datetime.combine(today - timedelta(days=days_ago), time(11, 0), tzinfo=UTC)
            c = Customer(
                restaurant_id=restaurant.id,
                name=full_name,
                email=email,
                phone=phone,
                customer_category=seg,
                created_at=created_dt,
                updated_at=created_dt,
            )
            session.add(c)
            session.flush()
            customers.append(c)
            counts["customers"] += 1
        else:
            customers.append(existing_c)

    # 5. DataSource + DatasetImport for TrainingSalesDaily & TrainingInventoryDaily (for ML)
    ds = session.scalar(
        select(DataSource).where(
            DataSource.restaurant_id == restaurant.id,
            DataSource.source_name == "SR POS Historical Seed",
        )
    )
    if ds is None:
        ds = DataSource(
            restaurant_id=restaurant.id,
            branch_id=primary_branch.id,
            source_name="SR POS Historical Seed",
            source_type="postgres_existing",
            description="Verified seeded Indian POS & inventory dataset",
            created_by=owner.id,
            is_active=True,
        )
        session.add(ds)
        session.flush()

    imp = session.scalar(
        select(DatasetImport).where(
            DatasetImport.restaurant_id == restaurant.id,
            DatasetImport.filename == "sr_restaurant_indian_seed_60d.csv",
        )
    )
    if imp is None:
        imp = DatasetImport(
            restaurant_id=restaurant.id,
            branch_id=primary_branch.id,
            data_source_id=ds.id,
            created_by=owner.id,
            filename="sr_restaurant_indian_seed_60d.csv",
            file_hash=hashlib.sha256(b"sr_restaurant_indian_seed_60d_v1").hexdigest(),
            file_size=12800,
            file_type="postgres",
            dataset_type="sales",
            status="completed",
            total_rows=60,
            accepted_rows=60,
            rejected_rows=0,
            date_range_start=today - timedelta(days=59),
            date_range_end=today,
            completed_at=datetime.now(UTC),
        )
        session.add(imp)
        session.flush()

    # 6. Orders, OrderItems, SaleLines, PaymentTransactions, TrainingSalesDaily (60 days!)
    item_rotation = [
        ("Hyderabadi Chicken Dum Biryani", 3),
        ("Paneer Butter Masala", 2),
        ("Butter Naan", 5),
        ("Mutton Nizami Biryani", 2),
        ("Tandoori Chicken Half", 2),
        ("Apollo Fish Fry", 1),
        ("Irani Chai & Osmania", 4),
        ("Mango Lassi", 3),
        ("Gobi Manchurian", 2),
        ("Dal Tadka", 2),
        ("Double Ka Meetha", 2),
    ]
    pay_methods = ["upi", "upi", "card", "cash", "upi", "netbanking"]

    for day_offset in range(59, -1, -1):
        biz_date = today - timedelta(days=day_offset)
        # Weekend lift, plus recent 4-day dip from stockouts & UPI failures
        weekend_boost = Decimal("1.35") if biz_date.weekday() in (4, 5, 6) else Decimal("1.0")
        dip_factor = Decimal("0.68") if day_offset <= 3 else Decimal("1.0")

        for b_idx, branch in enumerate(branches):
            order_num = f"SR-{biz_date.strftime('%Y%m%d')}-{b_idx + 1:02d}"
            existing_order = session.scalar(
                select(Order).where(
                    Order.restaurant_id == restaurant.id,
                    Order.branch_id == branch.id,
                    Order.order_number == order_num,
                )
            )
            if existing_order is not None:
                continue

            cust = customers[(day_offset + b_idx) % len(customers)]
            hour = 13 if (day_offset + b_idx) % 2 == 0 else 20
            ordered_dt = datetime.combine(biz_date, time(hour, (day_offset * 7) % 50), tzinfo=UTC)
            is_cancelled_payment_issue = day_offset in (1, 2) and b_idx == 1
            order = Order(
                restaurant_id=restaurant.id,
                branch_id=branch.id,
                customer_id=cust.id,
                created_by_id=owner.id,
                order_number=order_num,
                currency=currency,
                status="cancelled" if is_cancelled_payment_issue else "completed",
                source="pos" if (day_offset + b_idx) % 3 != 0 else "online",
                business_date=biz_date,
                ordered_at=ordered_dt,
                completed_at=None
                if is_cancelled_payment_issue
                else ordered_dt + timedelta(minutes=22),
                cancelled_at=ordered_dt + timedelta(minutes=5)
                if is_cancelled_payment_issue
                else None,
                cancellation_reason="UPI gateway timeout" if is_cancelled_payment_issue else None,
            )
            session.add(order)
            session.flush()
            counts["orders"] += 1

            order_total = Decimal("0.00")
            selected_dishes = [
                item_rotation[(day_offset + b_idx + slot) % len(item_rotation)] for slot in range(3)
            ]
            for dish_name, base_qty in selected_dishes:
                # Skip out-of-stock fish/meetha in the last 3 days to reflect real shortage
                if day_offset <= 2 and dish_name in ("Apollo Fish Fry", "Double Ka Meetha"):
                    continue
                mitem = menu_items[dish_name]
                qty = (Decimal(base_qty) * weekend_boost * dip_factor).quantize(Decimal("1"))
                qty = max(Decimal("1"), qty)
                line_total = (qty * mitem.selling_price).quantize(Decimal("0.01"))
                order_total += line_total

                oi = OrderItem(
                    restaurant_id=restaurant.id,
                    order_id=order.id,
                    menu_item_id=mitem.id,
                    item_name=mitem.name,
                    quantity=qty,
                    unit_price=mitem.selling_price,
                )
                session.add(oi)
                session.flush()

                if not is_cancelled_payment_issue:
                    session.add(
                        SaleLine(
                            restaurant_id=restaurant.id,
                            branch_id=branch.id,
                            order_item_id=oi.id,
                            business_date=biz_date,
                            item_name=mitem.name,
                            quantity=qty,
                            unit_price=mitem.selling_price,
                            total_amount=line_total,
                            source="order",
                        )
                    )
                    rec_hash = hashlib.sha256(
                        f"{restaurant.id}:{branch.id}:{biz_date}:{mitem.name}".encode()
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
                        cat_obj = categories.get(
                            next(c for c, n, *_ in menu_specs if n == mitem.name), None
                        )
                        session.add(
                            TrainingSalesDaily(
                                restaurant_id=restaurant.id,
                                branch_id=branch.id,
                                data_source_id=ds.id,
                                import_id=imp.id,
                                business_date=biz_date,
                                menu_item_id=mitem.id,
                                item_name=mitem.name,
                                category=cat_obj.name if cat_obj else "Mains",
                                quantity_sold=qty,
                                order_count=1,
                                gross_revenue=line_total,
                                discount_amount=Decimal("0.00"),
                                net_revenue=line_total,
                                unit_price=mitem.selling_price,
                                source_record_hash=rec_hash,
                            )
                        )
                        counts["training_sales_daily"] += 1

            pay_ref = f"PAY-{order_num}"
            if (
                session.scalar(
                    select(PaymentTransaction.id).where(
                        PaymentTransaction.restaurant_id == restaurant.id,
                        PaymentTransaction.reference_code == pay_ref,
                    )
                )
                is None
                and order_total > 0
            ):
                method = pay_methods[(day_offset + b_idx) % len(pay_methods)]
                p_status = "failed" if is_cancelled_payment_issue else "paid"
                session.add(
                    PaymentTransaction(
                        restaurant_id=restaurant.id,
                        branch_id=branch.id,
                        order_id=order.id,
                        payment_method=method,
                        amount=order_total,
                        currency=currency,
                        payment_status=p_status,
                        transaction_date=biz_date,
                        reference_code=pay_ref,
                    )
                )
                counts["payments"] += 1

        # TrainingInventoryDaily for ML inventory_consumption / inventory_anomaly
        for iname in ("Basmati Rice", "Chicken Fresh Cut", "Paneer Blocks"):
            ing = ingredients[iname]
            inv_hash = hashlib.sha256(
                f"inv:{restaurant.id}:{primary_branch.id}:{biz_date}:{iname}".encode()
            ).hexdigest()
            if (
                session.scalar(
                    select(TrainingInventoryDaily.id).where(
                        TrainingInventoryDaily.restaurant_id == restaurant.id,
                        TrainingInventoryDaily.source_record_hash == inv_hash,
                    )
                )
                is None
            ):
                consumed = Decimal("4.50") if day_offset > 3 else Decimal("6.20")
                wasted = Decimal("0.20") if day_offset > 3 else Decimal("0.95")
                session.add(
                    TrainingInventoryDaily(
                        restaurant_id=restaurant.id,
                        branch_id=primary_branch.id,
                        data_source_id=ds.id,
                        import_id=imp.id,
                        business_date=biz_date,
                        ingredient_id=ing.id,
                        ingredient_name=iname,
                        opening_quantity=Decimal("25.00"),
                        received_quantity=Decimal("5.00")
                        if day_offset % 5 == 0
                        else Decimal("0.00"),
                        consumed_quantity=consumed,
                        wasted_quantity=wasted,
                        closing_quantity=Decimal("20.00"),
                        unit=ing.unit,
                        unit_cost=ing.unit_cost,
                        source_record_hash=inv_hash,
                    )
                )
                counts["training_inventory_daily"] += 1

    # 7. Expenses (monthly rent, payroll, utilities, marketing, packaging)
    exp_specs = [
        (
            "Rent",
            Decimal("45000.00"),
            primary_branch.id,
            25,
            "Kitchen & dining lease - Karimnagar",
            "RENT-KM-01",
        ),
        (
            "Rent",
            Decimal("38000.00"),
            secondary_branch.id,
            25,
            "Kitchen & dining lease - Hanamkonda",
            "RENT-HN-01",
        ),
        (
            "Staff Payroll",
            Decimal("62000.00"),
            primary_branch.id,
            18,
            "Chefs and floor team payroll",
            "PAYROLL-01",
        ),
        (
            "Utilities",
            Decimal("11500.00"),
            primary_branch.id,
            12,
            "Commercial LPG, electricity & water",
            "UTIL-KM-01",
        ),
        (
            "Utilities",
            Decimal("14800.00"),
            secondary_branch.id,
            3,
            "Peak cooling & oven power surge",
            "UTIL-HN-02",
        ),
        (
            "Packaging",
            Decimal("7200.00"),
            primary_branch.id,
            10,
            "Tamper-evident biryani tubs & bags",
            "PKG-01",
        ),
        (
            "Marketing",
            Decimal("9500.00"),
            primary_branch.id,
            8,
            "Local Swiggy & Zomato promoted listings",
            "MKT-01",
        ),
        (
            "Maintenance",
            Decimal("5400.00"),
            secondary_branch.id,
            2,
            "Deep-freezer compressor servicing",
            "MNT-02",
        ),
    ]
    for cat, amt, bid, days_ago, desc, ref in exp_specs:
        if (
            session.scalar(
                select(Expense.id).where(
                    Expense.restaurant_id == restaurant.id,
                    Expense.receipt_reference == ref,
                )
            )
            is None
        ):
            session.add(
                Expense(
                    restaurant_id=restaurant.id,
                    branch_id=bid,
                    created_by_id=owner.id,
                    category=cat,
                    amount=amt,
                    currency=currency,
                    expense_date=today - timedelta(days=days_ago),
                    description=desc,
                    receipt_reference=ref,
                )
            )
            counts["expenses"] += 1

    # 8. Waste Records linked to ingredients
    waste_specs = [
        ("Tomatoes & Onions", Decimal("3.50"), 15, "Humidity spoilage", primary_branch.id),
        ("Chicken Fresh Cut", Decimal("1.80"), 9, "Overprep batch", secondary_branch.id),
        ("Basmati Rice", Decimal("2.20"), 4, "Bottom pot scorching", primary_branch.id),
        (
            "Paneer Blocks",
            Decimal("1.50"),
            2,
            "Cold storage temperature fluctuation",
            secondary_branch.id,
        ),
    ]
    for iname, wqty, days_ago, reason, bid in waste_specs:
        wdate = today - timedelta(days=days_ago)
        ing = ingredients[iname]
        if (
            session.scalar(
                select(WasteRecord.id).where(
                    WasteRecord.restaurant_id == restaurant.id,
                    WasteRecord.branch_id == bid,
                    WasteRecord.business_date == wdate,
                    WasteRecord.item_name == iname,
                )
            )
            is None
        ):
            session.add(
                WasteRecord(
                    restaurant_id=restaurant.id,
                    branch_id=bid,
                    ingredient_id=ing.id,
                    created_by=owner.id,
                    business_date=wdate,
                    item_name=iname,
                    quantity=wqty,
                    unit=ing.unit,
                    reason=reason,
                )
            )
            counts["waste_records"] += 1

    # 9. Marketing Campaigns
    camp_specs = [
        ("Weekend Dum Biryani Combo", "swiggy", Decimal("6500.00"), 1840, 142, 20),
        ("Hanamkonda Family Feast", "zomato", Decimal("5200.00"), 1420, 96, 12),
        ("Instagram Reels Lunch Special", "instagram", Decimal("3800.00"), 2650, 74, 5),
        ("Google Local Search Dinner", "google_ads", Decimal("4100.00"), 690, 21, 1),
    ]
    for cname, ch, spend, clicks, conv, days_ago in camp_specs:
        cdate = today - timedelta(days=days_ago)
        if (
            session.scalar(
                select(MarketingCampaign.id).where(
                    MarketingCampaign.restaurant_id == restaurant.id,
                    MarketingCampaign.campaign_name == cname,
                    MarketingCampaign.campaign_date == cdate,
                )
            )
            is None
        ):
            session.add(
                MarketingCampaign(
                    restaurant_id=restaurant.id,
                    branch_id=primary_branch.id,
                    campaign_name=cname,
                    channel=ch,
                    spend=spend,
                    currency=currency,
                    clicks=clicks,
                    conversions=conv,
                    campaign_date=cdate,
                )
            )
            counts["campaigns"] += 1

    # 10. Suppliers & Purchase Orders
    sup_specs = [
        ("Deccan Agro & Rice Mills", "Srinivas Rao", "+91-9000112233", "orders@deccanagro.in"),
        ("Telangana Fresh Poultry & Meats", "Mahesh Reddy", "+91-9000445566", "supply@tgmeats.in"),
        ("Nizam Spices & Dairy Traders", "Farhan Ali", "+91-9000778899", "sales@nizamspices.in"),
    ]
    suppliers: list[Supplier] = []
    for sname, _contact, phone, email in sup_specs:
        sup = session.scalar(
            select(Supplier).where(Supplier.restaurant_id == restaurant.id, Supplier.name == sname)
        )
        if sup is None:
            sup = Supplier(
                restaurant_id=restaurant.id,
                name=sname,
                phone=phone,
                email=email,
                is_active=True,
            )
            session.add(sup)
            session.flush()
            counts["suppliers"] += 1
        suppliers.append(sup)

    if (
        session.scalar(
            select(SupplierIngredient.id).where(SupplierIngredient.restaurant_id == restaurant.id)
        )
        is None
    ):
        session.add(
            SupplierIngredient(
                restaurant_id=restaurant.id,
                supplier_id=suppliers[0].id,
                ingredient_id=ingredients["Basmati Rice"].id,
                supplier_sku="DA-BAS-25KG",
                unit_price=Decimal("112.00"),
                lead_time_days=2,
            )
        )
        session.add(
            SupplierIngredient(
                restaurant_id=restaurant.id,
                supplier_id=suppliers[1].id,
                ingredient_id=ingredients["Fresh Fish Fillet"].id,
                supplier_sku="TG-FISH-10KG",
                unit_price=Decimal("410.00"),
                lead_time_days=1,
            )
        )

    po_ref_overdue = "PO-SR-OVERDUE-01"
    if (
        session.scalar(
            select(PurchaseOrder.id).where(
                PurchaseOrder.restaurant_id == restaurant.id,
                PurchaseOrder.notes == po_ref_overdue,
            )
        )
        is None
    ):
        po = PurchaseOrder(
            restaurant_id=restaurant.id,
            branch_id=secondary_branch.id,
            supplier_id=suppliers[1].id,
            created_by_id=owner.id,
            status="submitted",
            currency=currency,
            ordered_at=datetime.now(UTC) - timedelta(days=4),
            expected_at=datetime.now(UTC) - timedelta(days=2),
            notes=po_ref_overdue,
        )
        session.add(po)
        session.flush()
        session.add(
            PurchaseOrderItem(
                restaurant_id=restaurant.id,
                purchase_order_id=po.id,
                ingredient_id=ingredients["Fresh Fish Fillet"].id,
                quantity_ordered=Decimal("15.00"),
                unit_cost=Decimal("410.00"),
            )
        )
        counts["purchase_orders"] += 1

    session.commit()

    # 11. Train & activate real scikit-learn ML sales forecast + anomaly models if none exist yet
    from app.db.models import MlModelVersion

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

        queued_rev = queue_training_run(
            session,
            restaurant.id,
            MlTrainingRunCreate(
                model_type="revenue_anomaly",
                algorithm="isolation_forest",
                branch_id=primary_branch.id,
            ),
        )
        execute_training_run(session, queued_rev.id)

        queued_inv = queue_training_run(
            session,
            restaurant.id,
            MlTrainingRunCreate(
                model_type="inventory_anomaly",
                algorithm="isolation_forest",
                branch_id=primary_branch.id,
            ),
        )
        execute_training_run(session, queued_inv.id)

    return counts


def main() -> None:
    factory = get_session_factory()
    with factory() as session:
        summary = seed_sr_restaurant(session)
        print("Seeded SR Restaurant (INR) summary:", summary)


if __name__ == "__main__":
    main()
