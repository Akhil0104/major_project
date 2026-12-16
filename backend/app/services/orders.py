from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Branch,
    Customer,
    MenuCategory,
    MenuItem,
    Order,
    OrderItem,
    Restaurant,
    SaleLine,
)
from app.db.session import commit_session
from app.schemas.orders import (
    AuditRecordResponse,
    CategorySalesMetric,
    CustomerCreate,
    CustomerResponse,
    DailyOrderMetric,
    OrderCreate,
    OrderItemCreate,
    OrderItemResponse,
    OrderItemUpdate,
    OrderResponse,
    OrderSummaryResponse,
    OrderUpdate,
)
from app.services.audit import list_entity_audit_records, record_audit_event
from app.services.branches import get_restaurant_branch_or_404

MONEY_QUANT = Decimal("0.0001")
VALID_ORDER_STATUSES = {"open", "completed", "cancelled"}
VALID_ORDER_SOURCES = {"pos", "online", "manual"}


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _compute_item_amounts(
    quantity: Decimal,
    unit_price: Decimal,
    discount_amount: Decimal,
    tax_amount: Decimal,
) -> tuple[Decimal, Decimal]:
    line_subtotal = _quantize_money(quantity * unit_price)
    if discount_amount > line_subtotal:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Item discount cannot exceed line subtotal.",
        )
    line_total = _quantize_money(line_subtotal - discount_amount + tax_amount)
    return line_subtotal, line_total


def _serialize_order_item(item: OrderItem) -> OrderItemResponse:
    line_subtotal = _quantize_money(item.quantity * item.unit_price)
    line_total = _quantize_money(line_subtotal - item.discount_amount + item.tax_amount)
    return OrderItemResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        order_id=item.order_id,
        menu_item_id=item.menu_item_id,
        item_name=item.item_name,
        quantity=item.quantity,
        unit_price=item.unit_price,
        discount_amount=item.discount_amount,
        tax_amount=item.tax_amount,
        line_subtotal=line_subtotal,
        line_total=line_total,
        created_at=item.created_at,
    )


def _serialize_order(
    order: Order,
    branch_name: str | None,
    customer_name: str | None,
    items: list[OrderItem],
) -> OrderResponse:
    serialized_items = [_serialize_order_item(item) for item in items]
    subtotal = _quantize_money(
        sum((entry.line_subtotal for entry in serialized_items), Decimal("0"))
    )
    discount_total = _quantize_money(
        sum((entry.discount_amount for entry in serialized_items), Decimal("0"))
    )
    tax_total = _quantize_money(
        sum((entry.tax_amount for entry in serialized_items), Decimal("0"))
    )
    total_amount = _quantize_money(
        sum((entry.line_total for entry in serialized_items), Decimal("0"))
    )
    return OrderResponse(
        id=order.id,
        restaurant_id=order.restaurant_id,
        branch_id=order.branch_id,
        branch_name=branch_name,
        customer_id=order.customer_id,
        customer_name=customer_name,
        order_number=order.order_number,
        currency=order.currency,
        status=order.status,  # type: ignore[arg-type]
        source=order.source,  # type: ignore[arg-type]
        business_date=order.business_date,
        ordered_at=order.ordered_at,
        completed_at=order.completed_at,
        cancelled_at=order.cancelled_at,
        cancellation_reason=order.cancellation_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        subtotal=subtotal,
        discount_total=discount_total,
        tax_total=tax_total,
        total_amount=total_amount,
        items=serialized_items,
    )


def _validate_customer(session: Session, restaurant_id: UUID, customer_id: UUID) -> Customer:
    customer = session.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.restaurant_id == restaurant_id,
            Customer.deleted_at.is_(None),
        )
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Customer was not found in this restaurant.",
        )
    return customer


def _load_menu_items_map(
    session: Session,
    restaurant_id: UUID,
    menu_item_ids: set[UUID],
) -> dict[UUID, MenuItem]:
    if not menu_item_ids:
        return {}
    rows = session.scalars(
        select(MenuItem).where(
            MenuItem.restaurant_id == restaurant_id,
            MenuItem.id.in_(menu_item_ids),
        )
    ).all()
    items_map = {item.id: item for item in rows}
    if len(items_map) != len(menu_item_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Every order item must reference a menu item in this restaurant.",
        )
    return items_map


def _check_duplicate_order_number(
    session: Session,
    restaurant_id: UUID,
    branch_id: UUID,
    order_number: str | None,
    exclude_order_id: UUID | None = None,
) -> None:
    if order_number is None:
        return
    normalized_number = order_number.strip().lower()
    if not normalized_number:
        return
    statement = select(Order.id).where(
        Order.restaurant_id == restaurant_id,
        Order.branch_id == branch_id,
        Order.order_number.is_not(None),
        func.lower(Order.order_number) == normalized_number,
    )
    if exclude_order_id is not None:
        statement = statement.where(Order.id != exclude_order_id)
    if session.scalar(statement) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An order with this order number already exists in this branch.",
        )


def _lock_order_or_404(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
) -> Order:
    """Lock the target order row without outer joins so PostgreSQL FOR UPDATE succeeds."""
    order = session.scalar(
        select(Order)
        .where(Order.id == order_id, Order.restaurant_id == restaurant_id)
        .with_for_update()
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order was not found.",
        )
    return order


def _get_order_with_context_or_404(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
) -> tuple[Order, str | None, str | None, list[OrderItem]]:
    row = session.execute(
        select(Order, Branch.name, Customer.name)
        .join(
            Branch,
            (Branch.id == Order.branch_id) & (Branch.restaurant_id == Order.restaurant_id),
        )
        .outerjoin(
            Customer,
            (Customer.id == Order.customer_id)
            & (Customer.restaurant_id == Order.restaurant_id),
        )
        .where(Order.id == order_id, Order.restaurant_id == restaurant_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order was not found.",
        )
    order, branch_name, customer_name = row
    items = list(
        session.scalars(
            select(OrderItem)
            .where(
                OrderItem.restaurant_id == restaurant_id,
                OrderItem.order_id == order.id,
            )
            .order_by(OrderItem.created_at.asc(), OrderItem.id.asc())
        ).all()
    )
    return order, branch_name, customer_name, items


def _require_open_order(order: Order) -> None:
    if order.status != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed or cancelled orders cannot be modified.",
        )


def list_customers(session: Session, restaurant_id: UUID) -> list[CustomerResponse]:
    rows = session.scalars(
        select(Customer)
        .where(Customer.restaurant_id == restaurant_id, Customer.deleted_at.is_(None))
        .order_by(func.lower(Customer.name).asc())
    ).all()
    return [CustomerResponse.model_validate(customer) for customer in rows]


def create_customer_record(
    session: Session,
    restaurant_id: UUID,
    payload: CustomerCreate,
) -> CustomerResponse:
    if payload.email is not None:
        duplicate = session.scalar(
            select(Customer.id).where(
                Customer.restaurant_id == restaurant_id,
                func.lower(Customer.email) == payload.email.lower(),
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A customer with this email already exists.",
            )
    customer = Customer(
        restaurant_id=restaurant_id,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
    )
    session.add(customer)
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A customer with this email already exists.",
        ) from None
    session.refresh(customer)
    return CustomerResponse.model_validate(customer)


def list_orders(
    session: Session,
    restaurant_id: UUID,
    *,
    branch_id: UUID | None = None,
    status_filter: str | None = None,
    source_filter: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    search: str | None = None,
    limit: int = 200,
) -> list[OrderResponse]:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)
    normalized_status = status_filter.strip().lower() if status_filter else None
    if normalized_status and normalized_status not in VALID_ORDER_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid order status filter.",
        )
    normalized_source = source_filter.strip().lower() if source_filter else None
    if normalized_source and normalized_source not in VALID_ORDER_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid order source filter.",
        )

    statement = (
        select(Order, Branch.name, Customer.name)
        .join(
            Branch,
            (Branch.id == Order.branch_id) & (Branch.restaurant_id == Order.restaurant_id),
        )
        .outerjoin(
            Customer,
            (Customer.id == Order.customer_id)
            & (Customer.restaurant_id == Order.restaurant_id),
        )
        .where(Order.restaurant_id == restaurant_id)
    )
    if branch_id is not None:
        statement = statement.where(Order.branch_id == branch_id)
    if normalized_status:
        statement = statement.where(Order.status == normalized_status)
    if normalized_source:
        statement = statement.where(Order.source == normalized_source)
    if start_date is not None:
        statement = statement.where(Order.business_date >= start_date)
    if end_date is not None:
        statement = statement.where(Order.business_date <= end_date)

    normalized_search = search.strip().lower() if search else ""
    if normalized_search:
        statement = statement.where(
            or_(
                func.lower(func.coalesce(Order.order_number, "")).contains(
                    normalized_search, autoescape=True
                ),
                func.lower(Branch.name).contains(normalized_search, autoescape=True),
                func.lower(func.coalesce(Customer.name, "")).contains(
                    normalized_search, autoescape=True
                ),
            )
        )

    statement = (
        statement.order_by(Order.business_date.desc(), Order.ordered_at.desc()).limit(limit)
    )
    order_rows = session.execute(statement).all()
    if not order_rows:
        return []

    order_ids = [order.id for order, _, _ in order_rows]
    items_by_order: dict[UUID, list[OrderItem]] = defaultdict(list)
    for line in session.scalars(
        select(OrderItem)
        .where(
            OrderItem.restaurant_id == restaurant_id,
            OrderItem.order_id.in_(order_ids),
        )
        .order_by(OrderItem.created_at.asc(), OrderItem.id.asc())
    ).all():
        items_by_order[line.order_id].append(line)

    return [
        _serialize_order(order, branch_name, customer_name, items_by_order.get(order.id, []))
        for order, branch_name, customer_name in order_rows
    ]


def get_order_detail(session: Session, restaurant_id: UUID, order_id: UUID) -> OrderResponse:
    order, branch_name, customer_name, items = _get_order_with_context_or_404(
        session, restaurant_id, order_id
    )
    return _serialize_order(order, branch_name, customer_name, items)


def create_order_record(
    session: Session,
    restaurant_id: UUID,
    user_id: UUID,
    payload: OrderCreate,
    *,
    actor_email: str | None = None,
) -> OrderResponse:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )

    branch = get_restaurant_branch_or_404(
        session, restaurant_id, payload.branch_id, require_active=True
    )
    if payload.customer_id is not None:
        _validate_customer(session, restaurant_id, payload.customer_id)

    _check_duplicate_order_number(session, restaurant_id, branch.id, payload.order_number)

    menu_items_map = _load_menu_items_map(
        session, restaurant_id, {item.menu_item_id for item in payload.items}
    )

    order_items_to_create: list[OrderItem] = []
    for line_input in payload.items:
        menu_item = menu_items_map[line_input.menu_item_id]
        _compute_item_amounts(
            line_input.quantity,
            menu_item.selling_price,
            line_input.discount_amount,
            line_input.tax_amount,
        )
        order_items_to_create.append(
            OrderItem(
                restaurant_id=restaurant_id,
                order_id=UUID(int=0),  # overwritten after order flush
                menu_item_id=menu_item.id,
                item_name=menu_item.name,
                quantity=line_input.quantity,
                unit_price=menu_item.selling_price,
                discount_amount=line_input.discount_amount,
                tax_amount=line_input.tax_amount,
            )
        )

    now = datetime.now(UTC)
    order = Order(
        restaurant_id=restaurant_id,
        branch_id=branch.id,
        customer_id=payload.customer_id,
        created_by_id=user_id,
        order_number=payload.order_number,
        currency=restaurant.currency,
        status="open",
        source=payload.source,
        business_date=payload.business_date,
        ordered_at=now,
    )
    session.add(order)
    session.flush()
    for item in order_items_to_create:
        item.order_id = order.id
    session.add_all(order_items_to_create)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=user_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="create",
        changes={
            "branch_id": str(order.branch_id),
            "order_number": order.order_number,
            "source": order.source,
            "business_date": order.business_date.isoformat(),
            "item_count": len(order_items_to_create),
        },
    )

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An order with this order number already exists in this branch.",
        ) from None

    session.refresh(order)
    return get_order_detail(session, restaurant_id, order.id)


def update_order_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    payload: OrderUpdate,
    *,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    _lock_order_or_404(session, restaurant_id, order_id)
    order, branch_name, customer_name, items = _get_order_with_context_or_404(
        session, restaurant_id, order_id
    )
    _require_open_order(order)

    changes: dict[str, object] = {}
    if "customer_id" in payload.model_fields_set:
        previous_customer = str(order.customer_id) if order.customer_id is not None else None
        if payload.customer_id is None:
            order.customer_id = None
            customer_name = None
        else:
            customer = _validate_customer(session, restaurant_id, payload.customer_id)
            order.customer_id = customer.id
            customer_name = customer.name
        new_customer = str(order.customer_id) if order.customer_id is not None else None
        if new_customer != previous_customer:
            changes["customer_id"] = {"from": previous_customer, "to": new_customer}

    if "order_number" in payload.model_fields_set:
        _check_duplicate_order_number(
            session,
            restaurant_id,
            order.branch_id,
            payload.order_number,
            exclude_order_id=order.id,
        )
        if payload.order_number != order.order_number:
            changes["order_number"] = {"from": order.order_number, "to": payload.order_number}
        order.order_number = payload.order_number

    order.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="update",
        changes=changes or None,
    )
    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An order with this order number already exists in this branch.",
        ) from None
    session.refresh(order)
    return _serialize_order(order, branch_name, customer_name, items)


def add_order_item_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    payload: OrderItemCreate,
    *,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    _lock_order_or_404(session, restaurant_id, order_id)
    order, _, _, _ = _get_order_with_context_or_404(session, restaurant_id, order_id)
    _require_open_order(order)

    menu_item = _load_menu_items_map(session, restaurant_id, {payload.menu_item_id})[
        payload.menu_item_id
    ]
    _compute_item_amounts(
        payload.quantity,
        menu_item.selling_price,
        payload.discount_amount,
        payload.tax_amount,
    )
    line = OrderItem(
        restaurant_id=restaurant_id,
        order_id=order.id,
        menu_item_id=menu_item.id,
        item_name=menu_item.name,
        quantity=payload.quantity,
        unit_price=menu_item.selling_price,
        discount_amount=payload.discount_amount,
        tax_amount=payload.tax_amount,
    )
    session.add(line)
    session.flush()
    order.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="add_item",
        changes={
            "order_item_id": str(line.id),
            "item_name": line.item_name,
            "quantity": str(line.quantity),
            "unit_price": str(line.unit_price),
        },
    )
    commit_session(session)
    return get_order_detail(session, restaurant_id, order.id)


def update_order_item_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    order_item_id: UUID,
    payload: OrderItemUpdate,
    *,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    _lock_order_or_404(session, restaurant_id, order_id)
    order, _, _, _ = _get_order_with_context_or_404(session, restaurant_id, order_id)
    _require_open_order(order)

    line = session.scalar(
        select(OrderItem).where(
            OrderItem.id == order_item_id,
            OrderItem.order_id == order.id,
            OrderItem.restaurant_id == restaurant_id,
        )
    )
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order item was not found.",
        )

    new_qty = (
        payload.quantity
        if "quantity" in payload.model_fields_set and payload.quantity is not None
        else line.quantity
    )
    new_discount = (
        payload.discount_amount
        if "discount_amount" in payload.model_fields_set and payload.discount_amount is not None
        else line.discount_amount
    )
    new_tax = (
        payload.tax_amount
        if "tax_amount" in payload.model_fields_set and payload.tax_amount is not None
        else line.tax_amount
    )

    _compute_item_amounts(new_qty, line.unit_price, new_discount, new_tax)
    item_changes: dict[str, object] = {"order_item_id": str(line.id), "item_name": line.item_name}
    if new_qty != line.quantity:
        item_changes["quantity"] = {"from": str(line.quantity), "to": str(new_qty)}
    if new_discount != line.discount_amount:
        item_changes["discount_amount"] = {
            "from": str(line.discount_amount),
            "to": str(new_discount),
        }
    if new_tax != line.tax_amount:
        item_changes["tax_amount"] = {"from": str(line.tax_amount), "to": str(new_tax)}

    line.quantity = new_qty
    line.discount_amount = new_discount
    line.tax_amount = new_tax
    order.updated_at = datetime.now(UTC)
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="update_item",
        changes=item_changes,
    )
    commit_session(session)
    return get_order_detail(session, restaurant_id, order.id)


def delete_order_item_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    order_item_id: UUID,
    *,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    _lock_order_or_404(session, restaurant_id, order_id)
    order, _, _, items = _get_order_with_context_or_404(session, restaurant_id, order_id)
    _require_open_order(order)

    line = next((entry for entry in items if entry.id == order_item_id), None)
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order item was not found.",
        )
    if len(items) <= 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="An order must contain at least one item.",
        )
    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="remove_item",
        changes={
            "order_item_id": str(line.id),
            "item_name": line.item_name,
            "quantity": str(line.quantity),
        },
    )
    session.delete(line)
    order.updated_at = datetime.now(UTC)
    commit_session(session)
    return get_order_detail(session, restaurant_id, order.id)


def complete_order_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    *,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    """Transition an open order to completed, recording branch sales lines atomically once."""
    _lock_order_or_404(session, restaurant_id, order_id)
    order, branch_name, customer_name, items = _get_order_with_context_or_404(
        session, restaurant_id, order_id
    )
    _require_open_order(order)
    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="An order must contain at least one item before completion.",
        )

    now = datetime.now(UTC)
    transition = session.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.restaurant_id == restaurant_id,
            Order.status == "open",
        )
        .values(
            status="completed",
            completed_at=now,
            cancelled_at=None,
            updated_at=now,
        )
    )
    if transition.rowcount != 1:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed or cancelled orders cannot be modified.",
        )

    net_total = Decimal("0")
    tax_total = Decimal("0")
    for item in items:
        net_amount = max(
            _quantize_money(item.quantity * item.unit_price - item.discount_amount),
            Decimal("0"),
        )
        effective_unit_price = _quantize_money(net_amount / item.quantity)
        net_total += net_amount
        tax_total += item.tax_amount
        session.add(
            SaleLine(
                restaurant_id=restaurant_id,
                branch_id=order.branch_id,
                order_item_id=item.id,
                source="order",
                business_date=order.business_date,
                item_name=item.item_name,
                quantity=item.quantity,
                unit_price=effective_unit_price,
                total_amount=net_amount,
                created_at=now,
            )
        )

    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="complete",
        changes={
            "item_count": len(items),
            "net_revenue": str(_quantize_money(net_total)),
            "tax_total": str(_quantize_money(tax_total)),
            "total_amount": str(_quantize_money(net_total + tax_total)),
        },
    )

    try:
        commit_session(session)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed or cancelled orders cannot be modified.",
        ) from None
    session.refresh(order)
    return _serialize_order(order, branch_name, customer_name, items)


def cancel_order_record(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
    *,
    reason: str | None = None,
    actor_id: UUID | None = None,
    actor_email: str | None = None,
) -> OrderResponse:
    """Transition an open order to cancelled without generating sales records."""
    _lock_order_or_404(session, restaurant_id, order_id)
    order, branch_name, customer_name, items = _get_order_with_context_or_404(
        session, restaurant_id, order_id
    )
    _require_open_order(order)
    cleaned_reason = reason.strip() if reason and reason.strip() else None
    now = datetime.now(UTC)
    transition = session.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.restaurant_id == restaurant_id,
            Order.status == "open",
        )
        .values(
            status="cancelled",
            completed_at=None,
            cancelled_at=now,
            cancellation_reason=cleaned_reason,
            updated_at=now,
        )
    )
    if transition.rowcount != 1:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed or cancelled orders cannot be modified.",
        )

    record_audit_event(
        session,
        restaurant_id=restaurant_id,
        actor_id=actor_id,
        actor_email=actor_email,
        entity_type="order",
        entity_id=order.id,
        action="cancel",
        changes={"cancellation_reason": cleaned_reason},
    )
    commit_session(session)
    session.refresh(order)
    return _serialize_order(order, branch_name, customer_name, items)


def list_order_audit_events(
    session: Session,
    restaurant_id: UUID,
    order_id: UUID,
) -> list[AuditRecordResponse]:
    """Return chronological audit trail entries for a restaurant order."""
    order_exists = session.scalar(
        select(Order.id).where(Order.id == order_id, Order.restaurant_id == restaurant_id)
    )
    if order_exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order was not found.",
        )
    rows = list_entity_audit_records(session, restaurant_id, "order", order_id)
    return [AuditRecordResponse.model_validate(entry) for entry in rows]


def calculate_order_summary(
    session: Session,
    restaurant_id: UUID,
    start_date: date,
    end_date: date,
    *,
    branch_id: UUID | None = None,
) -> OrderSummaryResponse:
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )
    currency = session.scalar(select(Restaurant.currency).where(Restaurant.id == restaurant_id))
    if currency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant was not found.",
        )
    if branch_id is not None:
        get_restaurant_branch_or_404(session, restaurant_id, branch_id)

    conditions = [
        Order.restaurant_id == restaurant_id,
        Order.business_date >= start_date,
        Order.business_date <= end_date,
    ]
    if branch_id is not None:
        conditions.append(Order.branch_id == branch_id)

    orders = list(session.scalars(select(Order).where(*conditions)).all())

    open_orders = sum(1 for entry in orders if entry.status == "open")
    completed_orders = [entry for entry in orders if entry.status == "completed"]
    cancelled_orders = sum(1 for entry in orders if entry.status == "cancelled")
    completed_ids = [entry.id for entry in completed_orders]
    order_dates_by_id = {entry.id: entry.business_date for entry in completed_orders}

    completed_revenue = Decimal("0")
    net_revenue = Decimal("0")
    discount_total = Decimal("0")
    tax_total = Decimal("0")
    daily_order_ids: dict[date, set[UUID]] = defaultdict(set)
    daily_revenue: dict[date, Decimal] = defaultdict(Decimal)
    category_totals: dict[tuple[UUID | None, str], tuple[Decimal, Decimal, Decimal]] = {}

    for entry in completed_orders:
        daily_order_ids[entry.business_date].add(entry.id)

    if completed_ids:
        item_rows = session.execute(
            select(OrderItem, MenuItem.category_id, MenuCategory.name)
            .join(
                MenuItem,
                (MenuItem.id == OrderItem.menu_item_id)
                & (MenuItem.restaurant_id == OrderItem.restaurant_id),
            )
            .outerjoin(
                MenuCategory,
                (MenuCategory.id == MenuItem.category_id)
                & (MenuCategory.restaurant_id == MenuItem.restaurant_id),
            )
            .where(
                OrderItem.restaurant_id == restaurant_id,
                OrderItem.order_id.in_(completed_ids),
            )
        ).all()

        for line, category_id, category_name in item_rows:
            line_subtotal, line_total = _compute_item_amounts(
                line.quantity, line.unit_price, line.discount_amount, line.tax_amount
            )
            line_net = max(_quantize_money(line_subtotal - line.discount_amount), Decimal("0"))
            completed_revenue += line_total
            net_revenue += line_net
            discount_total += line.discount_amount
            tax_total += line.tax_amount
            b_date = order_dates_by_id[line.order_id]
            daily_revenue[b_date] = daily_revenue[b_date] + line_total

            cat_label = category_name if category_name is not None else "Uncategorized"
            cat_key = (category_id, cat_label)
            prev_qty, prev_rev, prev_net = category_totals.get(
                cat_key, (Decimal("0"), Decimal("0"), Decimal("0"))
            )
            category_totals[cat_key] = (
                prev_qty + line.quantity,
                prev_rev + line_total,
                prev_net + line_net,
            )

    completed_revenue = _quantize_money(completed_revenue)
    net_revenue = _quantize_money(net_revenue)
    discount_total = _quantize_money(discount_total)
    tax_total = _quantize_money(tax_total)
    completed_count = len(completed_orders)
    average_order_value = (
        _quantize_money(completed_revenue / Decimal(completed_count))
        if completed_count > 0
        else None
    )

    daily_counts = [
        DailyOrderMetric(
            business_date=b_date,
            order_count=len(daily_order_ids[b_date]),
            revenue=_quantize_money(daily_revenue.get(b_date, Decimal("0"))),
        )
        for b_date in sorted(daily_order_ids.keys())
    ]
    category_sales = [
        CategorySalesMetric(
            category_id=cat_id,
            category_name=cat_label,
            units_sold=qty,
            revenue=_quantize_money(rev),
            net_revenue=_quantize_money(net_rev),
        )
        for (cat_id, cat_label), (qty, rev, net_rev) in sorted(
            category_totals.items(),
            key=lambda pair: (-pair[1][1], pair[0][1].casefold()),
        )
    ]

    return OrderSummaryResponse(
        restaurant_id=restaurant_id,
        branch_id=branch_id,
        start_date=start_date,
        end_date=end_date,
        currency=currency,
        open_orders=open_orders,
        completed_orders=completed_count,
        cancelled_orders=cancelled_orders,
        total_orders=len(orders),
        completed_revenue=completed_revenue,
        net_revenue=net_revenue,
        discount_total=discount_total,
        tax_total=tax_total,
        average_order_value=average_order_value,
        daily_counts=daily_counts,
        category_sales=category_sales,
    )
