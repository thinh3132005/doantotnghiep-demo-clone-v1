"""100% Standalone SIA-Lite Data Mart & Operational Schema (SQLAlchemy 2.0).

Decoupled completely from external repositories while preserving clean natural keys
(`store.code`, `product.sku`) so external POS / Warehouse systems can sync effortlessly later.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

VN_TZ = timezone(timedelta(hours=7))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def vn_now() -> datetime:
    return datetime.now(VN_TZ)


def vn_today() -> date:
    return datetime.now(VN_TZ).date()


def to_vn_dt(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(VN_TZ)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).astimezone(VN_TZ)
    return dt.astimezone(VN_TZ)


def format_vn_dt(dt: datetime | None, fmt: str = "%H:%M %d/%m/%Y") -> str:
    return to_vn_dt(dt).strftime(fmt)


class LiveInvoiceItem(Base):
    __tablename__ = "live_invoice_item"
    invoice_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(Integer, index=True)
    sold_on: Mapped[date] = mapped_column(Date, index=True)


class LiveItem(Base):
    __tablename__ = "live_pos_item"
    pos_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    product_id: Mapped[int] = mapped_column(Integer, unique=True)
    location_id: Mapped[int] = mapped_column(Integer)
    minimum: Mapped[float] = mapped_column(Float)
    warehouse: Mapped[bool] = mapped_column(Boolean)
    active: Mapped[bool] = mapped_column(Boolean)
    threshold: Mapped[float] = mapped_column(Float, default=0)


class LiveSync(Base):
    __tablename__ = "live_pos_sync"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SourceKind:
    LIVE = "pos_live"
    SYNTHETIC = "synthetic"
    CSV_IMPORT = "csv_import"
    OPERATIONAL = "operational"

    CHOICES = [
        (LIVE, "Bán hàng và tồn kho thực tế"),
        (SYNTHETIC, "Dữ liệu mẫu 400 ngày"),
        (CSV_IMPORT, "Dữ liệu Excel"),
        (OPERATIONAL, "Đồng bộ Sổ kho liên đề tài"),
    ]
    LABELS = dict(CHOICES)


class SIARole:
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    PLANNER = "PLANNER"
    STORE_MANAGER = "STORE_MANAGER"

    CHOICES = [
        (ADMIN, "Quản trị hệ thống"),
        (MANAGER, "Chủ cửa hàng"),
        (PLANNER, "Nhân viên kế hoạch"),
        (STORE_MANAGER, "Cửa hàng trưởng"),
    ]
    LABELS = dict(CHOICES)


class ProposalStatus:
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SENT = "SENT"
    TRANSIT = "TRANSIT"
    RECEIVED = "RECEIVED"

    LABELS = {
        DRAFT: "Nháp",
        PENDING: "Chờ duyệt",
        APPROVED: "Đã duyệt",
        REJECTED: "Từ chối",
        SENT: "Đã gửi nhà cung cấp",
        TRANSIT: "Đang về",
        RECEIVED: "Đã nhận hàng",
    }


class DimStore(Base):
    __tablename__ = "dim_store"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(80), default="TP.HCM")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class DimProduct(Base):
    __tablename__ = "dim_product"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_name: Mapped[str] = mapped_column(String(32), default="Đơn vị")
    category_name: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    supplier_code: Mapped[str] = mapped_column(String(32), index=True, default="NCC01")
    supplier_name: Mapped[str] = mapped_column(String(160), default="Nhà cung cấp chuẩn")
    default_unit_price: Mapped[float] = mapped_column(Float, default=30000.0)
    default_unit_cost: Mapped[float] = mapped_column(Float, default=20000.0)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=5)
    lead_time_std: Mapped[float] = mapped_column(Float, default=1.0)
    moq: Mapped[int] = mapped_column(Integer, default=48)
    pack_size: Mapped[int] = mapped_column(Integer, default=12)
    abc_class: Mapped[str] = mapped_column(String(4), default="B")
    xyz_class: Mapped[str] = mapped_column(String(4), default="Y")
    service_level_pct: Mapped[float] = mapped_column(Float, default=95.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class FactSalesDaily(Base):
    __tablename__ = "fact_sales_daily"
    __table_args__ = (
        UniqueConstraint("date", "location_id", "product_id", "source_kind", name="uq_sales_daily"),
        Index("ix_sales_lookup", "source_kind", "date", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("dim_product.id", ondelete="CASCADE"), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(24), default=SourceKind.SYNTHETIC, nullable=False)

    orders_count: Mapped[int] = mapped_column(Integer, default=0)
    quantity_sold: Mapped[float] = mapped_column(Float, default=0.0)
    gross_revenue: Mapped[float] = mapped_column(Float, default=0.0)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0)
    net_revenue: Mapped[float] = mapped_column(Float, default=0.0)
    cogs: Mapped[float] = mapped_column(Float, default=0.0)
    return_quantity: Mapped[float] = mapped_column(Float, default=0.0)


class FactInventoryDaily(Base):
    __tablename__ = "fact_inventory_daily"
    __table_args__ = (
        UniqueConstraint("date", "location_id", "product_id", "source_kind", name="uq_inv_daily"),
        Index("ix_inv_lookup", "source_kind", "date", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("dim_product.id", ondelete="CASCADE"), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(24), default=SourceKind.SYNTHETIC, nullable=False)

    opening_stock: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_in: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_out: Mapped[float] = mapped_column(Float, default=0.0)
    closing_stock: Mapped[float] = mapped_column(Float, default=0.0)
    in_transit_qty: Mapped[float] = mapped_column(Float, default=0.0)
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    inventory_value: Mapped[float] = mapped_column(Float, default=0.0)
    lots: Mapped[str] = mapped_column(Text, default="", server_default="")
    unit_name: Mapped[str] = mapped_column(String(32), default="", server_default="")
    expiring_soon_qty: Mapped[float] = mapped_column(Float, default=0.0)


class ForecastOverride(Base):
    __tablename__ = "forecast_override"
    __table_args__ = (
        UniqueConstraint("location_id", "product_id", "week_start", name="uq_fc_override"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("dim_product.id", ondelete="CASCADE"), nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    original_qty: Mapped[float] = mapped_column(Float, default=0.0)
    adjusted_qty: Mapped[float] = mapped_column(Float, default=0.0)
    reason: Mapped[str] = mapped_column(String(300), default="")
    updated_by: Mapped[str] = mapped_column(String(80), default="planner01")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReplenishmentProposal(Base):
    __tablename__ = "replenishment_proposal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    proposal_code: Mapped[str] = mapped_column(String(48), unique=True, index=True, nullable=False)
    cycle_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("dim_product.id", ondelete="CASCADE"), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(24), default=SourceKind.SYNTHETIC, index=True)

    supplier_code: Mapped[str] = mapped_column(String(32), index=True)
    supplier_name: Mapped[str] = mapped_column(String(160))
    abc_class: Mapped[str] = mapped_column(String(4), default="B")
    xyz_class: Mapped[str] = mapped_column(String(4), default="Y")
    service_level_pct: Mapped[float] = mapped_column(Float, default=95.0)

    current_stock: Mapped[float] = mapped_column(Float, default=0.0)
    in_transit_qty: Mapped[float] = mapped_column(Float, default=0.0)
    avg_daily_demand: Mapped[float] = mapped_column(Float, default=0.0)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=5)
    safety_stock: Mapped[float] = mapped_column(Float, default=0.0)
    rop: Mapped[float] = mapped_column(Float, default=0.0)
    target_stock: Mapped[float] = mapped_column(Float, default=0.0)
    raw_needed_qty: Mapped[float] = mapped_column(Float, default=0.0)
    moq: Mapped[int] = mapped_column(Integer, default=48)
    pack_size: Mapped[int] = mapped_column(Integer, default=12)
    suggested_qty: Mapped[int] = mapped_column(Integer, default=0)
    adjusted_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_qty: Mapped[int] = mapped_column(Integer, default=0)
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    total_value: Mapped[float] = mapped_column(Float, default=0.0)
    expected_arrival_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    urgency: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    rounding_note: Mapped[str] = mapped_column(String(260), default="")
    formula_note: Mapped[str] = mapped_column(String(400), default="")
    planner_reason: Mapped[str] = mapped_column(String(300), default="")
    extreme_change_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default=ProposalStatus.DRAFT, index=True)
    reviewed_by: Mapped[str] = mapped_column(String(80), default="")
    manager_reason: Mapped[str] = mapped_column(String(300), default="")
    history_json: Mapped[str] = mapped_column(Text, default="[]")


class AnomalyEvent(Base):
    __tablename__ = "anomaly_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=True
    )
    source_kind: Mapped[str] = mapped_column(String(24), default=SourceKind.SYNTHETIC, index=True)
    category_name: Mapped[str] = mapped_column(String(100), default="Toàn ngành hàng")
    anomaly_kind: Mapped[str] = mapped_column(String(24), default="BUSINESS")
    severity: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    actual_value: Mapped[float] = mapped_column(Float, default=0.0)
    expected_value: Mapped[float] = mapped_column(Float, default=0.0)
    deviation_pct: Mapped[float] = mapped_column(Float, default=0.0)
    is_planted_ground_truth: Mapped[bool] = mapped_column(Boolean, default=False)
    feedback: Mapped[str] = mapped_column(String(24), default="UNREVIEWED")
    reviewed_by: Mapped[str] = mapped_column(String(80), default="")
    explanation: Mapped[str] = mapped_column(String(500), default="")


class SIAAlert(Base):
    __tablename__ = "sia_alert"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dedup_key: Mapped[str] = mapped_column(String(140), unique=True, index=True, nullable=False)
    alert_type: Mapped[str] = mapped_column(String(32), default="LOW_STOCK")
    severity: Mapped[str] = mapped_column(String(16), default="HIGH")
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=True
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("dim_product.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    current_stock: Mapped[float | None] = mapped_column(Float, nullable=True)
    rop: Mapped[float | None] = mapped_column(Float, nullable=True)
    in_transit_qty: Mapped[float | None] = mapped_column(Float, nullable=True)
    days_until_stockout: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="NEW", index=True)
    telegram_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    handled_by: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PlannerAssignment(Base):
    __tablename__ = "planner_assignment"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False)


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    full_name: Mapped[str] = mapped_column(String(140), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    department: Mapped[str] = mapped_column(String(140), default="")
    role: Mapped[str] = mapped_column(String(24), default=SIARole.MANAGER, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")
    receive_low_stock_alert: Mapped[bool] = mapped_column(Boolean, default=True)
    receive_anomaly_alert: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    store_grants: Mapped[list["UserStoreGrant"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserStoreGrant(Base):
    __tablename__ = "user_store_grant"
    __table_args__ = (UniqueConstraint("user_id", "store_id", name="uq_user_store"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False)
    store_id: Mapped[int] = mapped_column(ForeignKey("dim_store.id", ondelete="CASCADE"), nullable=False)

    user: Mapped["AppUser"] = relationship(back_populates="store_grants")
    store: Mapped["DimStore"] = relationship()


class SystemParameter(Base):
    __tablename__ = "system_parameter"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    singleton_key: Mapped[str] = mapped_column(String(24), unique=True, default="default")
    service_level_a: Mapped[float] = mapped_column(Float, default=98.0)
    service_level_b: Mapped[float] = mapped_column(Float, default=95.0)
    service_level_c: Mapped[float] = mapped_column(Float, default=90.0)
    abc_a_pct: Mapped[float] = mapped_column(Float, default=80.0)
    abc_b_pct: Mapped[float] = mapped_column(Float, default=95.0)
    xyz_x_cv: Mapped[float] = mapped_column(Float, default=0.5)
    xyz_y_cv: Mapped[float] = mapped_column(Float, default=1.0)
    dead_stock_days: Mapped[int] = mapped_column(Integer, default=90)
    slow_moving_doh: Mapped[int] = mapped_column(Integer, default=60)
    order_cycle_days: Mapped[int] = mapped_column(Integer, default=7)
    anomaly_min_amount: Mapped[float] = mapped_column(Float, default=1500000.0)
    telegram_bot_token: Mapped[str] = mapped_column(String(160), default="")
    telegram_default_chat_id: Mapped[str] = mapped_column(String(64), default="")
    smtp_host: Mapped[str] = mapped_column(String(120), default="smtp.gmail.com")
    smtp_port: Mapped[int] = mapped_column(Integer, default=587)
    smtp_user: Mapped[str] = mapped_column(String(160), default="")
    smtp_password: Mapped[str] = mapped_column(String(160), default="")


class PasswordResetOTP(Base):
    __tablename__ = "password_reset_otp"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(32), default="PASSWORD_RESET", index=True)
    otp_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AIChatLog(Base):
    __tablename__ = "ai_chat_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), index=True)
    conversation_key: Mapped[str] = mapped_column(String(64), default="default")
    question: Mapped[str] = mapped_column(String(600))
    understood_json: Mapped[str] = mapped_column(Text, default="{}")
    generated_sql: Mapped[str] = mapped_column(Text, default="")
    was_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    answer_text: Mapped[str] = mapped_column(Text, default="")
    rating: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AssistantResult(Base):
    """Immutable answer snapshot, exported only by its owner within current permissions."""

    __tablename__ = "assistant_result"

    log_id: Mapped[int] = mapped_column(ForeignKey("ai_chat_log.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    store_ids_json: Mapped[str] = mapped_column(Text)
    hide_cost_profit: Mapped[bool] = mapped_column(Boolean)
    payload_json: Mapped[str] = mapped_column(Text)


class LoginSession(Base):
    __tablename__ = "login_session"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires: Mapped[int] = mapped_column(Integer, index=True)
    device: Mapped[str] = mapped_column(String(240), default="")
    address: Mapped[str] = mapped_column(String(64), default="")


class ActivityLog(Base):
    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(80), default="system")
    action_type: Mapped[str] = mapped_column(String(48))
    target_summary: Mapped[str] = mapped_column(String(200), default="")
    detail: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SyncLog(Base):
    __tablename__ = "sync_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(100))
    source_kind: Mapped[str] = mapped_column(String(24), default=SourceKind.SYNTHETIC)
    actor_username: Mapped[str] = mapped_column(String(80), default="system")
    records_upserted: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="COMPLETED")
    notes_json: Mapped[str] = mapped_column(Text, default="[]")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CsvChangeSet(Base):
    __tablename__ = "csv_change_set"
    log_id: Mapped[int] = mapped_column(ForeignKey("sync_log.id", ondelete="CASCADE"), primary_key=True)
    changes: Mapped[str] = mapped_column(Text)


class ActivityOrigin(Base):
    __tablename__ = "activity_origin"
    log_id: Mapped[int] = mapped_column(ForeignKey("activity_log.id", ondelete="CASCADE"), primary_key=True)
    address: Mapped[str] = mapped_column(String(64), default="")
    device: Mapped[str] = mapped_column(String(240), default="")
