import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    DECIMAL,
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


# ------------------------------------------------------------------ enums
class Role(str, enum.Enum):
    EMPLOYEE = "EMPLOYEE"
    STORE_MANAGER = "STORE_MANAGER"
    BRANCH_MANAGER = "BRANCH_MANAGER"
    ADMIN = "ADMIN"


class StoreStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"


class BranchVerdict(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"


class ItemStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class NotificationType(str, enum.Enum):
    REQUEST_SUBMITTED = "REQUEST_SUBMITTED"
    STORE_DECISION = "STORE_DECISION"
    VERDICT_REQUIRED = "VERDICT_REQUIRED"
    BRANCH_VERDICT = "BRANCH_VERDICT"
    MONTH_END_REMINDER = "MONTH_END_REMINDER"
    SYSTEM = "SYSTEM"


class TxType(str, enum.Enum):
    RECEIVED = "RECEIVED"
    ISSUED = "ISSUED"
    ADJUSTMENT = "ADJUSTMENT"


def _enum(e, length: int):
    return SAEnum(e, native_enum=False, length=length)


# ------------------------------------------------------------------ branches
class Branch(Base):
    __tablename__ = "branches"

    branch_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_name: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    users: Mapped[list["User"]] = relationship(back_populates="branch")


# ------------------------------------------------------------------ users
class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(_enum(Role, 30), nullable=False)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.branch_id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    branch: Mapped["Branch"] = relationship(back_populates="users")


# ------------------------------------------------------------------ items
class ItemType(Base):
    __tablename__ = "item_types"

    type_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type_name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))


class Item(Base):
    __tablename__ = "items"

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("item_types.type_id"), nullable=False)
    price: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)
    serial_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[ItemStatus] = mapped_column(
        _enum(ItemStatus, 20), default=ItemStatus.ACTIVE, nullable=False
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.branch_id"), nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    
    
    item_type: Mapped["ItemType"] = relationship(lazy="joined")
    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    branch: Mapped["Branch"] = relationship()
    
    @property
    def type_name(self) -> str | None:
        return self.item_type.type_name if self.item_type else None


# ------------------------------------------------------------------ requests
class ItemRequest(Base):
    __tablename__ = "item_requests"

    request_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.item_id"), nullable=False)
    quantity_requested: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_approved: Mapped[int | None] = mapped_column(Integer)
    request_reason: Mapped[str | None] = mapped_column(String(500))
    request_date: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), index=True
    )

    store_status: Mapped[StoreStatus] = mapped_column(
        _enum(StoreStatus, 20), default=StoreStatus.PENDING, nullable=False, index=True
    )
    store_decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    store_decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    store_comment: Mapped[str | None] = mapped_column(String(500))

    branch_verdict: Mapped[BranchVerdict] = mapped_column(
        _enum(BranchVerdict, 20), default=BranchVerdict.PENDING, nullable=False, index=True
    )
    branch_decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    branch_decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    branch_comment: Mapped[str | None] = mapped_column(String(500))

    employee: Mapped["User"] = relationship(foreign_keys=[employee_id], lazy="joined")
    store_decider: Mapped["User"] = relationship(foreign_keys=[store_decided_by], lazy="joined")
    branch_decider: Mapped["User"] = relationship(foreign_keys=[branch_decided_by], lazy="joined")
    item: Mapped["Item"] = relationship(lazy="joined")

    # convenience properties used by the API schemas
    @property
    def employee_name(self) -> str | None:
        return self.employee.full_name if self.employee else None

    @property
    def item_name(self) -> str | None:
        return self.item.item_name if self.item else None

    @property
    def item_serial_number(self) -> str | None:
        return self.item.serial_number if self.item else None

    @property
    def store_decider_name(self) -> str | None:
        return self.store_decider.full_name if self.store_decider else None

    @property
    def branch_decider_name(self) -> str | None:
        return self.branch_decider.full_name if self.branch_decider else None


class RequestStatusHistory(Base):
    __tablename__ = "request_status_history"

    history_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("item_requests.request_id"), nullable=False)
    old_status: Mapped[str | None] = mapped_column(String(40))
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    comment: Mapped[str | None] = mapped_column(String(500))


# ------------------------------------------------------------------ notifications
class Notification(Base):
    __tablename__ = "notifications"

    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False, index=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("item_requests.request_id"))
    type: Mapped[NotificationType] = mapped_column(_enum(NotificationType, 30), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ------------------------------------------------------------------ stock ledger
class StockTransaction(Base):
    __tablename__ = "stock_transactions"

    transaction_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.item_id"), nullable=False)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("item_requests.request_id"))
    transaction_type: Mapped[TxType] = mapped_column(_enum(TxType, 20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    performed_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ------------------------------------------------------------------ monthly snapshots
class MonthlyInventorySnapshot(Base):
    __tablename__ = "monthly_inventory_snapshots"
    __table_args__ = (UniqueConstraint('snapshot_month', 'branch_id', name='_month_branch_uc'),)

    snapshot_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_month: Mapped[date] = mapped_column(Date, nullable=False) # Removed unique=True
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.branch_id"), nullable=False) # <--- ADDED
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    generated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    items: Mapped[list["MonthlyInventorySnapshotItem"]] = relationship(
        back_populates="snapshot", lazy="selectin"
    )

    @property
    def item_count(self) -> int:
        return len(self.items)

    
    
class MonthlyInventorySnapshotItem(Base):
    __tablename__ = "monthly_inventory_snapshot_items"

    snapshot_item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("monthly_inventory_snapshots.snapshot_id"), nullable=False
    )
    item_id: Mapped[int] = mapped_column(ForeignKey("items.item_id"), nullable=False)
    
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.branch_id"), nullable=False) 
    
    # Item Details
    serial_number: Mapped[str] = mapped_column(String(100), nullable=False) # Acts as "Row/Role number"
    item_name: Mapped[str] = mapped_column(String(150), nullable=False)
    item_type: Mapped[str] = mapped_column(String(80), nullable=False)
    item_price: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)
    
    # Calculations
    prev_month_qty: Mapped[int] = mapped_column(Integer, default=0)      # Returned from prev month
    added_qty: Mapped[int] = mapped_column(Integer, default=0)           # Added this month
    requested_qty: Mapped[int] = mapped_column(Integer, default=0)       # Requested this month
    total_qty: Mapped[int] = mapped_column(Integer, default=0)           # Current balance
    total_price: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), default=0) # total_qty * price
    remark: Mapped[str | None] = mapped_column(String(255))              # e.g., "Low Stock"

    snapshot: Mapped["MonthlyInventorySnapshot"] = relationship(back_populates="items")
    
    
    
# ------------------------------------------------------------------ audit logs
class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(lazy="joined")



@property
def user_name(self) -> str | None:
     return self.user.full_name if self.user else None