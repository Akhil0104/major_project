from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    two_factor_enabled: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    token_version: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    memberships: Mapped[list[RestaurantMembership]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    imports_created: Mapped[list[ImportBatch]] = relationship(back_populates="creator")
    waste_records_created: Mapped[list[WasteRecord]] = relationship(
        back_populates="created_by_user"
    )
    waste_observations_created: Mapped[list[WasteDailyObservation]] = relationship(
        back_populates="created_by_user"
    )
    forecasts_created: Mapped[list[ForecastRun]] = relationship(
        back_populates="created_by_user"
    )
    orders_created: Mapped[list[Order]] = relationship(back_populates="created_by")
    purchase_orders_created: Mapped[list[PurchaseOrder]] = relationship(
        back_populates="created_by",
        foreign_keys="[PurchaseOrder.created_by_id]",
    )
    inventory_transactions_recorded: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="recorded_by"
    )
    expenses_created: Mapped[list[Expense]] = relationship(back_populates="created_by")
    audit_records: Mapped[list[AuditRecord]] = relationship(back_populates="actor")
    otp_challenges: Mapped[list[AuthOtpChallenge]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    refresh_tokens: Mapped[list[AuthRefreshToken]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    two_factor_recovery_codes: Mapped[list[TwoFactorRecoveryCode]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AuthOtpChallenge(Base):
    __tablename__ = "auth_otp_challenges"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('email_verification', 'password_reset', 'two_factor_login')",
            name="ck_auth_otp_purpose",
        ),
        CheckConstraint("attempts >= 0", name="ck_auth_otp_attempts_nonnegative"),
        CheckConstraint("max_attempts > 0", name="ck_auth_otp_max_attempts_positive"),
        Index(
            "ix_auth_otp_email_purpose_created",
            "email_normalized",
            "purpose",
            "created_at",
        ),
        Index("ix_auth_otp_challenge_token_hash", "challenge_token_hash"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    email_normalized: Mapped[str] = mapped_column(String(320), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    challenge_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    otp_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=5, server_default=text("5"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    user: Mapped[User | None] = relationship(back_populates="otp_challenges")


class AuthRefreshToken(Base):
    __tablename__ = "auth_refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_auth_refresh_tokens_token_hash"),
        Index("ix_auth_refresh_tokens_user_expires", "user_id", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class TwoFactorRecoveryCode(Base):
    __tablename__ = "two_factor_recovery_codes"
    __table_args__ = (
        Index("ix_two_factor_recovery_codes_user_used", "user_id", "used_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    user: Mapped[User] = relationship(back_populates="two_factor_recovery_codes")


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("length(trim(key)) > 0", name="ck_role_key_not_blank"),
        CheckConstraint("length(trim(name)) > 0", name="ck_role_name_not_blank"),
        UniqueConstraint("name", name="uq_roles_name"),
    )

    key: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    permissions: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    memberships: Mapped[list[RestaurantMembership]] = relationship(
        back_populates="role_definition"
    )


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    memberships: Mapped[list[RestaurantMembership]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    branches: Mapped[list[Branch]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sales_lines: Mapped[list[SaleLine]] = relationship(back_populates="restaurant")
    forecast_runs: Mapped[list[ForecastRun]] = relationship(back_populates="restaurant")
    waste_records: Mapped[list[WasteRecord]] = relationship(back_populates="restaurant")
    waste_observations: Mapped[list[WasteDailyObservation]] = relationship(
        back_populates="restaurant"
    )
    import_batches: Mapped[list[ImportBatch]] = relationship(back_populates="restaurant")
    menu_categories: Mapped[list[MenuCategory]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    menu_items: Mapped[list[MenuItem]] = relationship(back_populates="restaurant")
    ingredients: Mapped[list[Ingredient]] = relationship(back_populates="restaurant")
    customers: Mapped[list[Customer]] = relationship(back_populates="restaurant")
    orders: Mapped[list[Order]] = relationship(back_populates="restaurant")
    suppliers: Mapped[list[Supplier]] = relationship(back_populates="restaurant")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="restaurant")
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="restaurant"
    )
    expenses: Mapped[list[Expense]] = relationship(back_populates="restaurant")
    audit_records: Mapped[list[AuditRecord]] = relationship(back_populates="restaurant")


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_branches_restaurant_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_branch_name_not_blank"),
        Index(
            "uq_branch_restaurant_name_ci",
            "restaurant_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str | None] = mapped_column(String(64))
    address: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="branches")
    sales_lines: Mapped[list[SaleLine]] = relationship(back_populates="branch", viewonly=True)
    forecast_runs: Mapped[list[ForecastRun]] = relationship(
        back_populates="branch", viewonly=True
    )
    waste_observations: Mapped[list[WasteDailyObservation]] = relationship(
        back_populates="branch", viewonly=True
    )
    orders: Mapped[list[Order]] = relationship(back_populates="branch", viewonly=True)
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(
        back_populates="branch", viewonly=True
    )
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="branch", viewonly=True
    )
    waste_records: Mapped[list[WasteRecord]] = relationship(
        back_populates="branch", viewonly=True
    )
    expenses: Mapped[list[Expense]] = relationship(back_populates="branch", viewonly=True)


class RestaurantMembership(Base):
    __tablename__ = "restaurant_memberships"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'manager', 'analyst')", name="ck_membership_role"),
        ForeignKeyConstraint(
            ["role"],
            ["roles.key"],
            ondelete="RESTRICT",
            name="fk_membership_role",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("branches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=True,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    user: Mapped[User] = relationship(back_populates="memberships")
    restaurant: Mapped[Restaurant] = relationship(back_populates="memberships")
    role_definition: Mapped[Role] = relationship(back_populates="memberships")


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("row_count > 0", name="ck_import_batch_row_count_positive"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_import_batch_branch_restaurant",
        ),
        Index(
            "uq_import_batch_branch_sha256",
            "restaurant_id",
            "branch_id",
            "file_sha256",
            unique=True,
            postgresql_where=text("file_sha256 IS NOT NULL AND branch_id IS NOT NULL"),
            sqlite_where=text("file_sha256 IS NOT NULL AND branch_id IS NOT NULL"),
        ),
        Index(
            "uq_import_batch_restaurant_sha256",
            "restaurant_id",
            "file_sha256",
            unique=True,
            postgresql_where=text("file_sha256 IS NOT NULL AND branch_id IS NULL"),
            sqlite_where=text("file_sha256 IS NOT NULL AND branch_id IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    row_count: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="import_batches")
    creator: Mapped[User] = relationship(back_populates="imports_created")
    sales_lines: Mapped[list[SaleLine]] = relationship(back_populates="import_batch")


class SaleLine(Base):
    __tablename__ = "sales_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sales_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sales_price_nonnegative"),
        CheckConstraint("total_amount >= 0", name="ck_sales_total_nonnegative"),
        CheckConstraint("length(trim(item_name)) > 0", name="ck_sales_item_name_not_blank"),
        CheckConstraint("source IN ('manual', 'import', 'order')", name="ck_sales_source"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_sales_line_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_item_id"],
            ["order_items.restaurant_id", "order_items.id"],
            ondelete="RESTRICT",
            name="fk_sales_line_order_item_restaurant",
        ),
        Index(
            "ix_sales_lines_restaurant_branch_date",
            "restaurant_id",
            "branch_id",
            "business_date",
        ),
        Index(
            "uq_sales_line_order_item_unique",
            "restaurant_id",
            "order_item_id",
            unique=True,
            postgresql_where=text("order_item_id IS NOT NULL"),
            sqlite_where=text("order_item_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    import_batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )
    order_item_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    business_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(32, 4), nullable=False)
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default=text("'manual'")
    )
    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    void_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="sales_lines")
    branch: Mapped[Branch | None] = relationship(
        back_populates="sales_lines", viewonly=True
    )
    import_batch: Mapped[ImportBatch | None] = relationship(back_populates="sales_lines")


class WasteRecord(Base):
    __tablename__ = "waste_records"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_waste_records_restaurant_id_id"),
        CheckConstraint("quantity > 0", name="ck_waste_quantity_positive"),
        CheckConstraint("length(trim(item_name)) > 0", name="ck_waste_item_name_not_blank"),
        CheckConstraint("length(trim(unit)) > 0", name="ck_waste_unit_not_blank"),
        CheckConstraint("length(trim(reason)) > 0", name="ck_waste_reason_not_blank"),
        CheckConstraint(
            "waste_category IN ('expired', 'over_preparation', 'spoilage', "
            "'preparation_mistakes', 'damaged', 'unsold')",
            name="ck_waste_record_category",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_waste_record_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_waste_record_ingredient_restaurant",
        ),
        Index("ix_waste_records_restaurant_date", "restaurant_id", "business_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    business_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    ingredient_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    waste_category: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="over_preparation",
        server_default=text("'over_preparation'"),
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=True,
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="waste_records")
    created_by_user: Mapped[User] = relationship(back_populates="waste_records_created")
    branch: Mapped[Branch | None] = relationship(
        back_populates="waste_records", viewonly=True
    )
    ingredient: Mapped[Ingredient | None] = relationship(
        back_populates="waste_records", viewonly=True
    )
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="waste_record", viewonly=True
    )


class WasteDailyObservation(Base):
    __tablename__ = "waste_daily_observations"
    __table_args__ = (
        CheckConstraint(
            "prepared_quantity >= 0",
            name="ck_waste_observation_prepared_nonnegative",
        ),
        CheckConstraint(
            "discarded_quantity >= 0",
            name="ck_waste_observation_discarded_nonnegative",
        ),
        CheckConstraint(
            "discarded_quantity <= prepared_quantity",
            name="ck_waste_observation_discarded_not_over_prepared",
        ),
        CheckConstraint(
            "length(trim(item_name)) > 0",
            name="ck_waste_observation_item_name_not_blank",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_waste_observation_branch_restaurant",
        ),
        Index(
            "uq_waste_observation_restaurant_date_item_global_ci",
            "restaurant_id",
            "business_date",
            text("lower(item_name)"),
            unique=True,
            postgresql_where=text("branch_id IS NULL"),
            sqlite_where=text("branch_id IS NULL"),
        ),
        Index(
            "uq_waste_observation_restaurant_branch_date_item_ci",
            "restaurant_id",
            "branch_id",
            "business_date",
            text("lower(item_name)"),
            unique=True,
            postgresql_where=text("branch_id IS NOT NULL"),
            sqlite_where=text("branch_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    business_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    prepared_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    discarded_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    restaurant: Mapped[Restaurant] = relationship(back_populates="waste_observations")
    created_by_user: Mapped[User] = relationship(
        back_populates="waste_observations_created"
    )
    branch: Mapped[Branch | None] = relationship(
        back_populates="waste_observations", viewonly=True
    )


class ForecastRun(Base):
    __tablename__ = "forecast_runs"
    __table_args__ = (
        CheckConstraint("history_start <= history_end", name="ck_forecast_history_range"),
        CheckConstraint("horizon_days BETWEEN 1 AND 14", name="ck_forecast_horizon"),
        CheckConstraint("coverage_days BETWEEN 0 AND 28", name="ck_forecast_coverage"),
        CheckConstraint(
            "status IN ('ready', 'insufficient_data')",
            name="ck_forecast_status",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_forecast_run_branch_restaurant",
        ),
        Index(
            "ix_forecast_runs_restaurant_branch_created",
            "restaurant_id",
            "branch_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    history_start: Mapped[date] = mapped_column(Date, nullable=False)
    history_end: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(nullable=False)
    coverage_days: Mapped[int] = mapped_column(nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="forecast_runs")
    branch: Mapped[Branch | None] = relationship(
        back_populates="forecast_runs", viewonly=True
    )
    created_by_user: Mapped[User] = relationship(back_populates="forecasts_created")
    points: Mapped[list[ForecastPoint]] = relationship(
        back_populates="forecast_run",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ForecastPoint(Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        CheckConstraint("expected_quantity >= 0", name="ck_forecast_expected_nonnegative"),
        CheckConstraint("observed_minimum >= 0", name="ck_forecast_minimum_nonnegative"),
        CheckConstraint(
            "observed_maximum >= observed_minimum",
            name="ck_forecast_maximum_not_below_minimum",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    forecast_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("forecast_runs.id", ondelete="CASCADE"), index=True
    )
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    observed_minimum: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    observed_maximum: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    forecast_run: Mapped[ForecastRun] = relationship(back_populates="points")


class Ingredient(Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_ingredients_restaurant_id_id",
        ),
        CheckConstraint("unit_cost >= 0", name="ck_ingredient_cost_nonnegative"),
        CheckConstraint("current_stock >= 0", name="ck_ingredient_stock_nonnegative"),
        CheckConstraint("length(trim(name)) > 0", name="ck_ingredient_name_not_blank"),
        CheckConstraint("length(trim(unit)) > 0", name="ck_ingredient_unit_not_blank"),
        Index(
            "uq_ingredient_restaurant_name_ci",
            "restaurant_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    current_stock: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=True,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="ingredients")
    recipe_lines: Mapped[list[RecipeIngredient]] = relationship(
        back_populates="ingredient", viewonly=True
    )
    purchase_order_items: Mapped[list[PurchaseOrderItem]] = relationship(
        back_populates="ingredient", viewonly=True
    )
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="ingredient", viewonly=True
    )
    waste_records: Mapped[list[WasteRecord]] = relationship(
        back_populates="ingredient", viewonly=True
    )
    supplier_catalog: Mapped[list[SupplierIngredient]] = relationship(
        back_populates="ingredient", viewonly=True
    )


class MenuCategory(Base):
    __tablename__ = "menu_categories"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_menu_categories_restaurant_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_menu_category_name_not_blank"),
        CheckConstraint("display_order >= 0", name="ck_menu_category_display_order_nonnegative"),
        Index(
            "uq_menu_category_restaurant_name_ci",
            "restaurant_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    display_order: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="menu_categories")
    menu_items: Mapped[list[MenuItem]] = relationship(
        back_populates="category", viewonly=True
    )


class MenuItem(Base):
    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_menu_items_restaurant_id_id",
        ),
        CheckConstraint("selling_price >= 0", name="ck_menu_item_price_nonnegative"),
        CheckConstraint("length(trim(name)) > 0", name="ck_menu_item_name_not_blank"),
        ForeignKeyConstraint(
            ["restaurant_id", "category_id"],
            ["menu_categories.restaurant_id", "menu_categories.id"],
            ondelete="RESTRICT",
            name="fk_menu_item_category_restaurant",
        ),
        Index(
            "uq_menu_item_restaurant_name_ci",
            "restaurant_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=True,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="menu_items")
    category: Mapped[MenuCategory | None] = relationship(
        back_populates="menu_items", viewonly=True
    )
    recipe: Mapped[Recipe | None] = relationship(
        back_populates="menu_item",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    order_items: Mapped[list[OrderItem]] = relationship(
        back_populates="menu_item", viewonly=True
    )


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "menu_item_id",
            name="uq_recipe_restaurant_menu_item",
        ),
        CheckConstraint("yield_quantity > 0", name="ck_recipe_yield_quantity_positive"),
        CheckConstraint("length(trim(yield_unit)) > 0", name="ck_recipe_yield_unit_not_blank"),
        Index("ix_recipes_menu_item_id", "menu_item_id"),
        Index("ix_recipes_restaurant_id", "restaurant_id"),
        ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="CASCADE",
            name="fk_recipe_menu_item_restaurant",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    menu_item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    yield_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("1"),
        server_default=text("1"),
    )
    yield_unit: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="portion",
        server_default=text("'portion'"),
    )
    instructions: Mapped[str | None] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=True,
    )
    menu_item: Mapped[MenuItem] = relationship(back_populates="recipe")
    ingredient_lines: Mapped[list[RecipeIngredient]] = relationship(
        back_populates="recipe",
        viewonly=True,
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_recipe_quantity_positive"),
        ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["recipes.restaurant_id", "recipes.menu_item_id"],
            ondelete="CASCADE",
            name="fk_recipe_ingredients_recipe",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_recipe_ingredient_restaurant",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    menu_item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True
    )
    ingredient_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    recipe: Mapped[Recipe] = relationship(
        back_populates="ingredient_lines", viewonly=True
    )
    ingredient: Mapped[Ingredient] = relationship(
        back_populates="recipe_lines", viewonly=True
    )


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_customers_restaurant_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_customer_name_not_blank"),
        Index(
            "uq_customer_restaurant_email_ci",
            "restaurant_id",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("email IS NOT NULL"),
            sqlite_where=text("email IS NOT NULL"),
        ),
        Index("ix_customers_restaurant_created_at", "restaurant_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(32))
    customer_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="regular", server_default=text("'regular'")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="customers")
    orders: Mapped[list[Order]] = relationship(back_populates="customer", viewonly=True)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_orders_restaurant_id_id"),
        UniqueConstraint(
            "restaurant_id",
            "branch_id",
            "order_number",
            name="uq_orders_branch_order_number",
        ),
        CheckConstraint(
            "status IN ('open', 'completed', 'cancelled')",
            name="ck_order_status",
        ),
        CheckConstraint(
            "source IN ('pos', 'online', 'manual')",
            name="ck_order_source",
        ),
        CheckConstraint("length(currency) = 3", name="ck_order_currency_length"),
        CheckConstraint(
            "(status = 'completed' AND completed_at IS NOT NULL) "
            "OR (status <> 'completed' AND completed_at IS NULL)",
            name="ck_order_completion_timestamp",
        ),
        CheckConstraint(
            "(status = 'cancelled' AND cancelled_at IS NOT NULL) "
            "OR (status <> 'cancelled' AND cancelled_at IS NULL)",
            name="ck_order_cancellation_timestamp",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_order_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
            name="fk_order_customer_restaurant",
        ),
        Index(
            "uq_orders_branch_order_number_ci",
            "restaurant_id",
            "branch_id",
            text("lower(order_number)"),
            unique=True,
            postgresql_where=text("order_number IS NOT NULL"),
            sqlite_where=text("order_number IS NOT NULL"),
        ),
        Index("ix_orders_restaurant_business_date", "restaurant_id", "business_date"),
        Index("ix_orders_branch_business_date", "branch_id", "business_date"),
        Index("ix_orders_restaurant_status_created", "restaurant_id", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    customer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    order_number: Mapped[str | None] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="pos")
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    ordered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="orders")
    branch: Mapped[Branch] = relationship(back_populates="orders", viewonly=True)
    customer: Mapped[Customer | None] = relationship(
        back_populates="orders", viewonly=True
    )
    created_by: Mapped[User] = relationship(back_populates="orders_created")
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        viewonly=True,
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_order_items_restaurant_id_id"),
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_order_item_unit_price_nonnegative"),
        CheckConstraint("discount_amount >= 0", name="ck_order_item_discount_nonnegative"),
        CheckConstraint("tax_amount >= 0", name="ck_order_item_tax_nonnegative"),
        CheckConstraint("length(trim(item_name)) > 0", name="ck_order_item_name_not_blank"),
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
            name="fk_order_item_order_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="RESTRICT",
            name="fk_order_item_menu_item_restaurant",
        ),
        Index("ix_order_items_order_id", "order_id"),
        Index("ix_order_items_restaurant_menu_item", "restaurant_id", "menu_item_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    menu_item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    order: Mapped[Order] = relationship(back_populates="items", viewonly=True)
    menu_item: Mapped[MenuItem] = relationship(
        back_populates="order_items", viewonly=True
    )
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="order_item", viewonly=True
    )


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_suppliers_restaurant_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_supplier_name_not_blank"),
        Index(
            "uq_supplier_restaurant_name_ci",
            "restaurant_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="suppliers")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(
        back_populates="supplier", viewonly=True
    )
    catalog_items: Mapped[list[SupplierIngredient]] = relationship(
        back_populates="supplier", viewonly=True
    )


class SupplierIngredient(Base):
    __tablename__ = "supplier_ingredients"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "supplier_id",
            "ingredient_id",
            name="uq_supplier_ingredient_restaurant_sup_ing",
        ),
        CheckConstraint("unit_price >= 0", name="ck_supplier_ingredient_price_nonnegative"),
        CheckConstraint(
            "min_order_quantity > 0", name="ck_supplier_ingredient_moq_positive"
        ),
        CheckConstraint(
            "lead_time_days >= 0", name="ck_supplier_ingredient_lead_time_nonnegative"
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "supplier_id"],
            ["suppliers.restaurant_id", "suppliers.id"],
            ondelete="CASCADE",
            name="fk_supplier_ingredient_supplier_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="CASCADE",
            name="fk_supplier_ingredient_ingredient_restaurant",
        ),
        Index(
            "ix_supplier_ingredients_restaurant_ingredient",
            "restaurant_id",
            "ingredient_id",
        ),
        Index(
            "ix_supplier_ingredients_restaurant_supplier",
            "restaurant_id",
            "supplier_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_sku: Mapped[str | None] = mapped_column(String(64))
    purchase_unit: Mapped[str | None] = mapped_column(String(32))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    min_order_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("1.0000"),
        server_default=text("1"),
    )
    lead_time_days: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    is_preferred: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    supplier: Mapped[Supplier] = relationship(
        back_populates="catalog_items", viewonly=True
    )
    ingredient: Mapped[Ingredient] = relationship(
        back_populates="supplier_catalog", viewonly=True
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_purchase_orders_restaurant_id_id"),
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', 'submitted', "
            "'ordered', 'partially_received', 'received', 'cancelled')",
            name="ck_purchase_order_status",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_purchase_order_tax_nonnegative"),
        CheckConstraint(
            "payment_status IN ('unpaid', 'partial', 'paid')",
            name="ck_purchase_order_payment_status",
        ),
        CheckConstraint("length(currency) = 3", name="ck_purchase_order_currency_length"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "supplier_id"],
            ["suppliers.restaurant_id", "suppliers.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_supplier_restaurant",
        ),
        Index("ix_purchase_orders_restaurant_ordered", "restaurant_id", "ordered_at"),
        Index("ix_purchase_orders_branch_status", "branch_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    supplier_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("0"),
        server_default=text("0"),
    )
    payment_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="unpaid",
        server_default=text("'unpaid'"),
    )
    ordered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    expected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="purchase_orders")
    branch: Mapped[Branch] = relationship(
        back_populates="purchase_orders", viewonly=True
    )
    supplier: Mapped[Supplier] = relationship(
        back_populates="purchase_orders", viewonly=True
    )
    created_by: Mapped[User] = relationship(
        back_populates="purchase_orders_created",
        foreign_keys=[created_by_id],
    )
    items: Mapped[list[PurchaseOrderItem]] = relationship(
        back_populates="purchase_order",
        viewonly=True,
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "id",
            "ingredient_id",
            name="uq_purchase_order_items_restaurant_id_ingredient",
        ),
        CheckConstraint("quantity_ordered > 0", name="ck_purchase_order_item_quantity_positive"),
        CheckConstraint("unit_cost >= 0", name="ck_purchase_order_item_cost_nonnegative"),
        ForeignKeyConstraint(
            ["restaurant_id", "purchase_order_id"],
            ["purchase_orders.restaurant_id", "purchase_orders.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_item_order_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_purchase_order_item_ingredient_restaurant",
        ),
        Index("ix_purchase_order_items_order_id", "purchase_order_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity_ordered: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    purchase_order: Mapped[PurchaseOrder] = relationship(
        back_populates="items", viewonly=True
    )
    ingredient: Mapped[Ingredient] = relationship(
        back_populates="purchase_order_items", viewonly=True
    )
    inventory_transactions: Mapped[list[InventoryTransaction]] = relationship(
        back_populates="purchase_order_item", viewonly=True
    )


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_inventory_transactions_restaurant_id_id"),
        CheckConstraint(
            "movement_type IN "
            "('purchase_receipt', 'sale_deduction', 'waste', 'adjustment', "
            "'transfer_in', 'transfer_out', 'return')",
            name="ck_inventory_transaction_type",
        ),
        CheckConstraint("quantity_delta <> 0", name="ck_inventory_transaction_nonzero"),
        CheckConstraint(
            "(movement_type = 'purchase_receipt' AND quantity_delta > 0 "
            "AND purchase_order_item_id IS NOT NULL AND order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'sale_deduction' AND quantity_delta < 0 "
            "AND order_item_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'waste' AND quantity_delta < 0 "
            "AND waste_record_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL) OR "
            "(movement_type = 'return' AND quantity_delta > 0 "
            "AND order_item_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND waste_record_id IS NULL) OR "
            "(movement_type = 'adjustment' AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL AND waste_record_id IS NULL) OR "
            "(movement_type IN ('transfer_in', 'transfer_out') "
            "AND transfer_group_id IS NOT NULL AND purchase_order_item_id IS NULL "
            "AND order_item_id IS NULL AND waste_record_id IS NULL)",
            name="ck_inventory_transaction_source_type",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_ingredient_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "purchase_order_item_id", "ingredient_id"],
            [
                "purchase_order_items.restaurant_id",
                "purchase_order_items.id",
                "purchase_order_items.ingredient_id",
            ],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_purchase_item_ingredient",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_item_id"],
            ["order_items.restaurant_id", "order_items.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_order_item_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "waste_record_id"],
            ["waste_records.restaurant_id", "waste_records.id"],
            ondelete="RESTRICT",
            name="fk_inventory_transaction_waste_restaurant",
        ),
        Index(
            "ix_inventory_transactions_branch_ingredient_time",
            "branch_id",
            "ingredient_id",
            "occurred_at",
        ),
        Index(
            "ix_inventory_transactions_restaurant_time",
            "restaurant_id",
            "occurred_at",
        ),
        Index(
            "uq_inventory_sale_deduction_per_order_item_ingredient",
            "restaurant_id",
            "order_item_id",
            "ingredient_id",
            unique=True,
            postgresql_where=text("movement_type = 'sale_deduction'"),
            sqlite_where=text("movement_type = 'sale_deduction'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    recorded_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    purchase_order_item_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    order_item_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    waste_record_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    transfer_group_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="inventory_transactions")
    branch: Mapped[Branch] = relationship(
        back_populates="inventory_transactions", viewonly=True
    )
    ingredient: Mapped[Ingredient] = relationship(
        back_populates="inventory_transactions", viewonly=True
    )
    recorded_by: Mapped[User] = relationship(back_populates="inventory_transactions_recorded")
    purchase_order_item: Mapped[PurchaseOrderItem | None] = relationship(
        back_populates="inventory_transactions", viewonly=True
    )
    order_item: Mapped[OrderItem | None] = relationship(
        back_populates="inventory_transactions", viewonly=True
    )
    waste_record: Mapped[WasteRecord | None] = relationship(
        back_populates="inventory_transactions", viewonly=True
    )


class BranchIngredientStock(Base):
    __tablename__ = "branch_ingredient_stocks"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "branch_id",
            "ingredient_id",
            name="uq_branch_ingredient_stock",
        ),
        CheckConstraint("current_stock >= 0", name="ck_branch_stock_nonnegative"),
        CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="ck_branch_stock_threshold_nonnegative",
        ),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_branch_stock_reorder_nonnegative",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_branch_stock_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="CASCADE",
            name="fk_branch_stock_ingredient_restaurant",
        ),
        Index(
            "ix_branch_ingredient_stocks_restaurant_branch",
            "restaurant_id",
            "branch_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    current_stock: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("0"),
        server_default=text("0"),
    )
    low_stock_threshold: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    reorder_level: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    branch: Mapped[Branch] = relationship(viewonly=True)
    ingredient: Mapped[Ingredient] = relationship(viewonly=True)


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_expenses_restaurant_id_id"),
        CheckConstraint("amount > 0", name="ck_expense_amount_positive"),
        CheckConstraint("length(trim(category)) > 0", name="ck_expense_category_not_blank"),
        CheckConstraint("length(currency) = 3", name="ck_expense_currency_length"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_expense_branch_restaurant",
        ),
        Index("ix_expenses_restaurant_date", "restaurant_id", "expense_date"),
        Index("ix_expenses_branch_date", "branch_id", "expense_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    receipt_reference: Mapped[str | None] = mapped_column(String(255))
    purchase_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant] = relationship(back_populates="expenses")
    branch: Mapped[Branch | None] = relationship(back_populates="expenses", viewonly=True)
    created_by: Mapped[User] = relationship(back_populates="expenses_created")


class AuditRecord(Base):
    __tablename__ = "audit_records"
    __table_args__ = (
        CheckConstraint("length(trim(action)) > 0", name="ck_audit_action_not_blank"),
        CheckConstraint("length(trim(entity_type)) > 0", name="ck_audit_entity_type_not_blank"),
        Index("ix_audit_records_restaurant_time", "restaurant_id", "occurred_at"),
        Index("ix_audit_records_entity", "entity_type", "entity_id"),
        Index("ix_audit_records_actor_time", "actor_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("restaurants.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_email_snapshot: Mapped[str | None] = mapped_column(String(320))
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    changes: Mapped[dict[str, object] | None] = mapped_column(JSON)
    request_id: Mapped[str | None] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    restaurant: Mapped[Restaurant | None] = relationship(back_populates="audit_records")
    actor: Mapped[User | None] = relationship(back_populates="audit_records")


class DataSource(Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_data_sources_restaurant_id_id"),
        CheckConstraint("length(trim(source_name)) > 0", name="ck_data_source_name_not_blank"),
        CheckConstraint(
            "source_type IN ('excel_upload', 'csv_upload', 'postgres_existing', "
            "'manual_entry', 'external_pos_api', 'public_dataset', 'synthetic_demo')",
            name="ck_data_source_type",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_data_source_branch_restaurant",
        ),
        Index(
            "uq_data_sources_restaurant_name_ci",
            "restaurant_id",
            text("lower(source_name)"),
            unique=True,
        ),
        Index("ix_data_sources_restaurant_branch", "restaurant_id", "branch_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    configuration_metadata: Mapped[dict[str, object]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    imports: Mapped[list[DatasetImport]] = relationship(back_populates="data_source")


class DatasetImport(Base):
    __tablename__ = "dataset_imports"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_dataset_imports_restaurant_id_id"),
        CheckConstraint(
            "length(trim(filename)) > 0", name="ck_dataset_import_filename_not_blank"
        ),
        CheckConstraint("file_size > 0", name="ck_dataset_import_file_size_positive"),
        CheckConstraint(
            "file_type IN ('csv', 'xlsx', 'postgres', 'manual', 'api', 'synthetic')",
            name="ck_dataset_import_file_type",
        ),
        CheckConstraint(
            "dataset_type IN ('sales', 'orders', 'menu_items', 'inventory', "
            "'ingredients', 'procurement', 'expenses', 'customer_activity')",
            name="ck_dataset_import_dataset_type",
        ),
        CheckConstraint(
            "status IN ('uploaded', 'previewed', 'validated', 'confirmed', "
            "'completed', 'failed', 'cancelled')",
            name="ck_dataset_import_status",
        ),
        CheckConstraint(
            "total_rows >= 0 AND accepted_rows >= 0 AND rejected_rows >= 0",
            name="ck_dataset_import_counts_nonnegative",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_dataset_import_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_dataset_import_source_restaurant",
        ),
        Index(
            "uq_dataset_import_confirmed_hash",
            "restaurant_id",
            "dataset_type",
            "file_hash",
            unique=True,
            postgresql_where=text("status IN ('confirmed', 'completed')"),
            sqlite_where=text("status IN ('confirmed', 'completed')"),
        ),
        Index("ix_dataset_imports_restaurant_status", "restaurant_id", "status"),
        Index("ix_dataset_imports_source", "data_source_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    data_source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    dataset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    selected_sheet: Mapped[str | None] = mapped_column(String(128), nullable=True)
    column_mapping: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    staged_payload: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded")
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    date_range_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_range_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    data_source: Mapped[DataSource] = relationship(back_populates="imports")
    errors: Mapped[list[DatasetImportError]] = relationship(
        back_populates="dataset_import", cascade="all, delete-orphan"
    )


class DatasetImportError(Base):
    __tablename__ = "dataset_import_errors"
    __table_args__ = (
        CheckConstraint("row_number >= 1", name="ck_dataset_import_error_row_positive"),
        Index("ix_dataset_import_errors_import_row", "import_id", "row_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    import_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dataset_imports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    dataset_import: Mapped[DatasetImport] = relationship(back_populates="errors")


class TrainingSalesDaily(Base):
    __tablename__ = "training_sales_daily"
    __table_args__ = (
        CheckConstraint("quantity_sold > 0", name="ck_training_sales_qty_positive"),
        CheckConstraint("order_count >= 0", name="ck_training_sales_order_count_nonnegative"),
        CheckConstraint("gross_revenue >= 0", name="ck_training_sales_gross_nonnegative"),
        CheckConstraint("discount_amount >= 0", name="ck_training_sales_discount_nonnegative"),
        CheckConstraint("net_revenue >= 0", name="ck_training_sales_net_nonnegative"),
        CheckConstraint("unit_price >= 0", name="ck_training_sales_unit_price_nonnegative"),
        CheckConstraint(
            "length(trim(item_name)) > 0", name="ck_training_sales_item_not_blank"
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_source_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="CASCADE",
            name="fk_training_sales_import_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "menu_item_id"],
            ["menu_items.restaurant_id", "menu_items.id"],
            ondelete="RESTRICT",
            name="fk_training_sales_menu_item_restaurant",
        ),
        Index(
            "uq_training_sales_record_hash",
            "restaurant_id",
            "source_record_hash",
            unique=True,
        ),
        Index("ix_training_sales_restaurant_date", "restaurant_id", "business_date"),
        Index("ix_training_sales_branch_date", "branch_id", "business_date"),
        Index("ix_training_sales_import", "import_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    data_source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    import_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    menu_item_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    item_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    quantity_sold: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    order_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    gross_revenue: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    net_revenue: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    source_record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class TrainingInventoryDaily(Base):
    __tablename__ = "training_inventory_daily"
    __table_args__ = (
        CheckConstraint("opening_quantity >= 0", name="ck_training_inv_opening_nonnegative"),
        CheckConstraint("received_quantity >= 0", name="ck_training_inv_received_nonnegative"),
        CheckConstraint("consumed_quantity >= 0", name="ck_training_inv_consumed_nonnegative"),
        CheckConstraint("wasted_quantity >= 0", name="ck_training_inv_wasted_nonnegative"),
        CheckConstraint("closing_quantity >= 0", name="ck_training_inv_closing_nonnegative"),
        CheckConstraint("unit_cost >= 0", name="ck_training_inv_unit_cost_nonnegative"),
        CheckConstraint(
            "length(trim(ingredient_name)) > 0", name="ck_training_inv_ingredient_not_blank"
        ),
        CheckConstraint("length(trim(unit)) > 0", name="ck_training_inv_unit_not_blank"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "data_source_id"],
            ["data_sources.restaurant_id", "data_sources.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_source_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="CASCADE",
            name="fk_training_inv_import_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            ondelete="RESTRICT",
            name="fk_training_inv_ingredient_restaurant",
        ),
        Index(
            "uq_training_inv_record_hash",
            "restaurant_id",
            "source_record_hash",
            unique=True,
        ),
        Index("ix_training_inv_restaurant_date", "restaurant_id", "business_date"),
        Index("ix_training_inv_branch_date", "branch_id", "business_date"),
        Index("ix_training_inv_import", "import_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    data_source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    import_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    ingredient_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    ingredient_name: Mapped[str] = mapped_column(String(160), nullable=False)
    opening_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    received_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    consumed_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    wasted_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    closing_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0")
    )
    source_record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class MlTrainingRun(Base):
    __tablename__ = "ml_training_runs"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_ml_training_runs_restaurant_id_id"),
        CheckConstraint(
            "model_type IN ('sales_forecast', 'menu_item_demand', 'inventory_consumption', "
            "'revenue_anomaly', 'inventory_anomaly', 'menu_performance')",
            name="ck_ml_run_model_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'insufficient_data')",
            name="ck_ml_run_status",
        ),
        CheckConstraint(
            "training_rows >= 0 AND validation_rows >= 0 AND test_rows >= 0",
            name="ck_ml_run_row_counts_nonnegative",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_ml_run_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "dataset_import_id"],
            ["dataset_imports.restaurant_id", "dataset_imports.id"],
            ondelete="RESTRICT",
            name="fk_ml_run_import_restaurant",
        ),
        Index("ix_ml_training_runs_restaurant_status", "restaurant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    dataset_import_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    model_type: Mapped[str] = mapped_column(String(48), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    target_variable: Mapped[str] = mapped_column(String(64), nullable=False)
    training_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    training_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    training_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metrics_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class MlModelVersion(Base):
    __tablename__ = "ml_model_versions"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_ml_model_versions_restaurant_id_id"),
        UniqueConstraint(
            "restaurant_id",
            "model_type",
            "version",
            name="uq_ml_model_versions_type_ver",
        ),
        CheckConstraint("version >= 1", name="ck_ml_model_version_positive"),
        CheckConstraint(
            "model_status IN ('candidate', 'active', 'archived', 'failed')",
            name="ck_ml_model_status",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "training_run_id"],
            ["ml_training_runs.restaurant_id", "ml_training_runs.id"],
            ondelete="RESTRICT",
            name="fk_ml_model_training_run_restaurant",
        ),
        Index(
            "ix_ml_model_versions_restaurant_type",
            "restaurant_id",
            "model_type",
            "model_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_name: Mapped[str] = mapped_column(String(160), nullable=False)
    model_type: Mapped[str] = mapped_column(String(48), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    target_variable: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_columns_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    hyperparameters_json: Mapped[dict[str, object]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    evaluation_metrics_json: Mapped[dict[str, object]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    artifact_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    artifact_blob: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    training_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    model_status: Mapped[str] = mapped_column(String(24), nullable=False, default="candidate")
    trained_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class MlPrediction(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (
        CheckConstraint("prediction_horizon >= 1", name="ck_ml_prediction_horizon_positive"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_ml_prediction_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "model_version_id"],
            ["ml_model_versions.restaurant_id", "ml_model_versions.id"],
            ondelete="CASCADE",
            name="fk_ml_prediction_model_restaurant",
        ),
        Index("ix_ml_predictions_restaurant_date", "restaurant_id", "target_date"),
        Index("ix_ml_predictions_model_date", "model_version_id", "target_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    model_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(160), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    prediction_horizon: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    actual_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class BusinessAnomaly(Base):
    __tablename__ = "business_anomalies"
    __table_args__ = (
        CheckConstraint(
            "anomaly_type IN ('revenue_anomaly', 'inventory_anomaly')",
            name="ck_business_anomaly_type",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_business_anomaly_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'dismissed')",
            name="ck_business_anomaly_status",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_business_anomaly_branch_restaurant",
        ),
        Index("ix_business_anomalies_restaurant_detected", "restaurant_id", "detected_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    anomaly_type: Mapped[str] = mapped_column(String(48), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False)
    observed_value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    expected_value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    anomaly_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)


class InventoryAlert(Base):
    __tablename__ = "inventory_alerts"
    __table_args__ = (
        CheckConstraint(
            "alert_level IN ('LOW_STOCK_WARNING', 'CRITICAL_STOCK', 'OUT_OF_STOCK')",
            name="ck_inventory_alert_level",
        ),
        CheckConstraint("severity IN ('warning', 'critical')", name="ck_inventory_alert_severity"),
        CheckConstraint("status IN ('open', 'resolved')", name="ck_inventory_alert_status"),
        CheckConstraint("current_quantity >= 0", name="ck_inventory_alert_qty_nonnegative"),
        Index("ix_inventory_alerts_restaurant_status", "restaurant_id", "status", "triggered_at"),
        Index(
            "ix_inventory_alerts_lookup",
            "restaurant_id",
            "branch_id",
            "ingredient_id",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("branches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ingredient_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ingredients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ingredient_name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    current_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    alert_level: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    is_read: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint(
            "payment_method IN ('upi', 'card', 'cash', 'netbanking', 'wallet')",
            name="ck_payment_tx_method",
        ),
        CheckConstraint(
            "payment_status IN ('paid', 'failed', 'pending', 'refunded')",
            name="ck_payment_tx_status",
        ),
        CheckConstraint("amount >= 0", name="ck_payment_tx_amount_nonnegative"),
        CheckConstraint("length(currency) = 3", name="ck_payment_tx_currency_length"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_payment_tx_branch_restaurant",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="SET NULL",
            name="fk_payment_tx_order_restaurant",
        ),
        Index("ix_payment_tx_restaurant_date", "restaurant_id", "transaction_date"),
        Index("ix_payment_tx_restaurant_status", "restaurant_id", "payment_status"),
        Index(
            "uq_payment_tx_restaurant_ref",
            "restaurant_id",
            "reference_code",
            unique=True,
            postgresql_where=text("reference_code IS NOT NULL"),
            sqlite_where=text("reference_code IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    order_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="paid")
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        CheckConstraint("length(trim(campaign_name)) > 0", name="ck_marketing_name_not_blank"),
        CheckConstraint("spend >= 0", name="ck_marketing_spend_nonnegative"),
        CheckConstraint("clicks >= 0 AND conversions >= 0", name="ck_marketing_counts_nonnegative"),
        CheckConstraint("length(currency) = 3", name="ck_marketing_currency_length"),
        ForeignKeyConstraint(
            ["restaurant_id", "branch_id"],
            ["branches.restaurant_id", "branches.id"],
            ondelete="RESTRICT",
            name="fk_marketing_branch_restaurant",
        ),
        Index("ix_marketing_campaigns_restaurant_date", "restaurant_id", "campaign_date"),
        UniqueConstraint(
            "restaurant_id",
            "campaign_name",
            "campaign_date",
            name="uq_marketing_campaign_rest_name_date",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    restaurant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    campaign_name: Mapped[str] = mapped_column(String(160), nullable=False)
    channel: Mapped[str] = mapped_column(String(48), nullable=False, default="digital")
    spend: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conversions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    campaign_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
