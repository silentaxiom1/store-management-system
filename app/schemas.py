from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from .models import (
    BranchVerdict,
    ItemStatus,
    NotificationType,
    Role,
    StoreStatus,
)


# ------------------------------------------------------------------ auth / users
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str
    email: EmailStr
    password: str = Field(min_length=6)
    role: Role
    branch_id: int | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str
    full_name: str
    email: EmailStr
    role: Role
    branch_id: int | None
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ------------------------------------------------------------------ items
class ItemCreate(BaseModel):
    item_name: str
    type_id: int | None = None
    type_name: str | None = None
    price: Decimal = Field(ge=0)
    serial_number: str
    quantity_available: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _require_type(self):
        if self.type_id is None and not self.type_name:
            raise ValueError("Provide either type_id or type_name")
        return self


class StockReceive(BaseModel):
    quantity: int = Field(gt=0)


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    item_name: str
    type_id: int
    type_name: str | None = None
    price: Decimal
    serial_number: str
    quantity_available: int
    status: ItemStatus
    created_by: int
    branch_id: int 
    created_at: datetime
    updated_at: datetime | None = None
    
class ItemUpdate(BaseModel):
    item_name: str | None = None
    type_name: str | None = None
    price: Decimal | None = Field(default=None, ge=0)
    serial_number: str | None = None
    quantity_available: int | None = Field(default=None, ge=0)


# ------------------------------------------------------------------ requests
class RequestCreate(BaseModel):
    item_id: int
    quantity_requested: int = Field(gt=0)
    request_reason: str | None = None


class DecisionIn(BaseModel):
    decision: StoreStatus
    quantity_approved: int | None = Field(default=None, ge=0)
    comment: str | None = None

    @model_validator(mode="after")
    def _must_be_final(self):
        if self.decision == StoreStatus.PENDING:
            raise ValueError("decision must be APPROVED or DECLINED")
        return self


class VerdictIn(BaseModel):
    verdict: BranchVerdict
    comment: str | None = None
    password: str

    @model_validator(mode="after")
    def _must_be_final(self):
        if self.verdict == BranchVerdict.PENDING:
            raise ValueError("verdict must be APPROVED or DECLINED")
        return self


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: int
    employee_id: int
    employee_name: str | None = None
    item_id: int
    item_name: str | None = None
    item_serial_number: str | None = None
    quantity_requested: int
    quantity_approved: int | None
    request_reason: str | None
    request_date: datetime
    store_status: StoreStatus
    store_decided_by: int | None
    store_decider_name: str | None = None
    store_decided_at: datetime | None
    store_comment: str | None
    branch_verdict: BranchVerdict
    branch_decided_by: int | None
    branch_decider_name: str | None = None
    branch_decided_at: datetime | None
    branch_comment: str | None


# ------------------------------------------------------------------ notifications
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    notification_id: int
    recipient_id: int
    request_id: int | None
    type: NotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime


# ------------------------------------------------------------------ snapshots
class SnapshotGenerateIn(BaseModel):
    month: str | None = Field(default=None, description="YYYY-MM; defaults to previous month")

class SnapshotItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    branch_id: int
    serial_number: str
    item_name: str
    item_type: str
    prev_month_qty: int
    added_qty: int
    requested_qty: int
    item_price: Decimal
    total_qty: int
    total_price: Decimal
    remark: str | None = None

class SnapshotSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    snapshot_id: int
    snapshot_month: date
    branch_id: int
    generated_by: int | None
    generated_at: datetime
    item_count: int

class SnapshotOut(SnapshotSummary):
    items: list[SnapshotItemOut] = []

# ------------------------------------------------------------------ reports
class MonthlyReport(BaseModel):
    year: int
    month: int
    total_requests: int
    pending: int
    approved: int
    declined: int
    branch_approved: int
    branch_declined: int
    branch_pending: int
    requests: list[RequestOut]
    
    
# ------------------------------------------------------------------ admin
class BranchCreate(BaseModel):
    branch_name: str
    location: str | None = None

class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    branch_id: int
    branch_name: str
    location: str | None
    created_at: datetime

class UserUpdate(BaseModel):
    username: str | None = None
    full_name: str | None = None
    role: Role | None = None
    branch_id: int | None = None
    is_active: bool | None = None
    
    
class BranchCreate(BaseModel):
    branch_name: str
    location: str | None = None

class BranchUpdate(BaseModel):
    branch_name: str | None = None
    location: str | None = None

class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    branch_id: int
    branch_name: str
    location: str | None
    created_at: datetime
    
    
    
class PasswordChange(BaseModel):
    current_password: str
    new_password: str
  
  

class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    log_id: int
    user_id: int
    action: str
    details: str | None
    created_at: datetime
    
    # We will use a property on the model to get the user's name
    user_name: str | None = None
    

class CustomReport(BaseModel):
    start_date: date
    end_date: date
    total_requests: int
    pending: int
    approved: int
    declined: int
    branch_approved: int
    branch_declined: int
    branch_pending: int
    requests: list[RequestOut]