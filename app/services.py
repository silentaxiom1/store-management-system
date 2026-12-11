from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .security import verify_password

from .models import (
    BranchVerdict,
    Item,
    ItemRequest,
    ItemStatus,
    ItemType,
    MonthlyInventorySnapshot,
    MonthlyInventorySnapshotItem,
    Notification,
    NotificationType,
    RequestStatusHistory,
    Role,
    StockTransaction,
    StoreStatus,
    TxType,
    User,
    AuditLog,
)


def utcnow() -> datetime:
    return datetime.utcnow()


def add_history(db, request_id, old, new, changed_by, comment=None):
    db.add(
        RequestStatusHistory(
            request_id=request_id,
            old_status=str(old) if old else None,
            new_status=str(new),
            changed_by=changed_by,
            comment=comment,
        )
    )


def notify(db, recipient_id, ntype, title, message, request_id=None):
    db.add(
        Notification(
            recipient_id=recipient_id,
            type=ntype,
            title=title,
            message=message,
            request_id=request_id,
        )
    )


def prev_month_start(d: date) -> date:
    first = d.replace(day=1)
    return (first - timedelta(days=1)).replace(day=1)


# ------------------------------------------------------------------ item types
def get_or_create_type(db: Session, type_id: int | None, type_name: str | None) -> ItemType:
    if type_id is not None:
        item_type = db.get(ItemType, type_id)
        if not item_type:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid type_id")
        return item_type

    assert type_name is not None
    item_type = db.scalar(
        select(ItemType).where(func.lower(ItemType.type_name) == type_name.lower())
    )
    if not item_type:
        item_type = ItemType(type_name=type_name.strip())
        db.add(item_type)
        db.flush()
    return item_type


# ------------------------------------------------------------------ requests
def create_request(
    db: Session, employee: User, item_id: int, qty: int, reason: str | None
) -> ItemRequest:
    item = db.get(Item, item_id)
    if not item or item.status != ItemStatus.ACTIVE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found or inactive")

    req = ItemRequest(
        employee_id=employee.user_id,
        item_id=item.item_id,
        quantity_requested=qty,
        request_reason=reason,
    )
    db.add(req)
    db.flush()

    add_history(
        db, req.request_id, None, StoreStatus.PENDING.value, employee.user_id,
        "Request submitted",
    )

    managers = db.scalars(
        select(User).where(
            User.role == Role.STORE_MANAGER, User.is_active.is_(True), User.branch_id == employee.branch_id 
        )
    ).all()
    for manager in managers:
        notify(
            db,
            manager.user_id,
            NotificationType.REQUEST_SUBMITTED,
            "New item request",
            f"{employee.full_name} requested {qty} x {item.item_name}",
            req.request_id,
        )
    
    log_action(db, employee.user_id, "SUBMIT_REQUEST", f"Requested {qty} of item '{item.item_name}' (ID: {req.request_id})")
    
    db.commit()
    db.refresh(req)
    return req


def decide_request(
    db: Session,
    manager: User,
    request_id: int,
    decision: StoreStatus,
    approved_qty: int | None,
    comment: str | None,
) -> ItemRequest:
    req = db.get(ItemRequest, request_id)
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
        
    if req.employee.branch_id != manager.branch_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, 
            "You can only manage requests from employees in your own branch"
        )
        
    if req.store_status != StoreStatus.PENDING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Request already {req.store_status.value.lower()}",
        )

    old_status = req.store_status.value
    item = db.get(Item, req.item_id)

    if decision == StoreStatus.APPROVED:
        qty = approved_qty if approved_qty is not None else req.quantity_requested
        if qty <= 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "quantity_approved must be > 0")
        if qty > req.quantity_requested:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "quantity_approved cannot exceed quantity_requested",
            )
        if item.quantity_available < qty:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Insufficient stock: available={item.quantity_available}, requested={qty}",
            )

        item.quantity_available -= qty
        req.quantity_approved = qty
        db.add(
            StockTransaction(
                item_id=item.item_id,
                request_id=req.request_id,
                transaction_type=TxType.ISSUED,
                quantity=qty,
                performed_by=manager.user_id,
            )
        )
        message = f"{qty} x {item.item_name} approved"
    else:
        req.quantity_approved = 0
        message = f"Request for {item.item_name} declined"

    req.store_status = decision
    req.store_decided_by = manager.user_id
    req.store_decided_at = utcnow()
    req.store_comment = comment

    add_history(
        db, req.request_id, old_status, decision.value, manager.user_id,
        comment or message,
    )
    
    
    # 1. Notify the Employee who made the request
    notify(
        db,
        req.employee_id,
        NotificationType.STORE_DECISION,
        f"Request #{req.request_id} {decision.value}",
        f"Store manager {message}.",
        req.request_id,
    )

    # 2. Notify the Branch Manager(s) for the employee's branch
    branch_managers = db.scalars(
        select(User).where(
            User.role == Role.BRANCH_MANAGER,
            User.branch_id == req.employee.branch_id,
            User.is_active.is_(True)
        )
    ).all()
    
    for bm in branch_managers:
        notify(
            db,
            bm.user_id,
            NotificationType.VERDICT_REQUIRED,
            f"Action Required: Verdict for Request #{req.request_id}",
            f"Store manager {decision.value.lower()} the request for {item.item_name} from {req.employee.full_name}. Please review for final verdict.",
            req.request_id,
        )

    log_action(db, manager.user_id, f"STORE_{decision.value}", f"Store Manager {decision.value.lower()} Request ID {req.request_id}")
    
    db.commit()
    db.refresh(req)
    return req


def set_branch_verdict(
    db: Session,
    branch_manager: User,
    request_id: int,
    verdict: BranchVerdict,
    comment: str | None,
     password: str,
) -> ItemRequest:
    req = db.get(ItemRequest, request_id)
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
        
            # <---  PASSWORD VERIFICATION --->
    if not verify_password(password, branch_manager.password_hash):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, 
            "Incorrect password. Verdict denied."
        )
        
    if req.store_status == StoreStatus.PENDING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Store manager must decide before the branch verdict",
        )
        
    if req.branch_verdict != BranchVerdict.PENDING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Branch verdict already recorded as {req.branch_verdict.value}",
        )

    req.branch_verdict = verdict
    req.branch_decided_by = branch_manager.user_id
    req.branch_decided_at = utcnow()
    req.branch_comment = comment

    add_history(
        db, req.request_id, req.branch_verdict.value, verdict.value,
        branch_manager.user_id, comment,
    )
    notify(
        db,
        req.employee_id,
        NotificationType.BRANCH_VERDICT,
        f"Branch verdict on request #{req.request_id}",
        f"Branch manager recorded the final verdict: {verdict.value}.",
        req.request_id,
    )
    
    log_action(db, branch_manager.user_id, f"BRANCH_{verdict.value}", f"Branch Manager {verdict.value.lower()} Request ID {req.request_id}")
    
    db.commit()
    db.refresh(req)
    return req


# ------------------------------------------------------------------ snapshots
def generate_snapshot(
    db: Session, generated_by: int | None, for_month: date, branch_id: int
) -> MonthlyInventorySnapshot:
    existing = db.scalar(
        select(MonthlyInventorySnapshot).where(
            MonthlyInventorySnapshot.snapshot_month == for_month,
            MonthlyInventorySnapshot.branch_id == branch_id
        )
    )
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Snapshot for {for_month:%Y-%m} already exists for this branch",
        )

    snapshot = MonthlyInventorySnapshot(
        snapshot_month=for_month, generated_by=generated_by, branch_id=branch_id
    )
    db.add(snapshot)
    db.flush()

    # Calculate month boundaries
    month_start = datetime(for_month.year, for_month.month, 1)
    if for_month.month == 12:
        month_end = datetime(for_month.year + 1, 1, 1)
    else:
        month_end = datetime(for_month.year, for_month.month + 1, 1)

    # Fetch previous month's snapshot to get opening balances
    prev_month = prev_month_start(for_month)
    prev_snapshot = db.scalar(
        select(MonthlyInventorySnapshot).where(
            MonthlyInventorySnapshot.snapshot_month == prev_month,
            MonthlyInventorySnapshot.branch_id == branch_id
        )
    )

    # Only get items for this specific branch
    items = db.scalars(
        select(Item).where(
            Item.status == ItemStatus.ACTIVE,
            Item.branch_id == branch_id
        )
    ).all()
    
    for item in items:
        # 1. Previous Month Balance
        prev_qty = 0
        if prev_snapshot:
            prev_item = next((i for i in prev_snapshot.items if i.item_id == item.item_id), None)
            if prev_item:
                prev_qty = prev_item.total_qty
        else:
            # Fallback: Calculate historical balance from transactions before month_start
            received_sum = db.scalar(
                select(func.coalesce(func.sum(StockTransaction.quantity), 0))
                .where(
                    StockTransaction.item_id == item.item_id,
                    StockTransaction.transaction_type == TxType.RECEIVED,
                    StockTransaction.created_at < month_start
                )
            )
            issued_sum = db.scalar(
                select(func.coalesce(func.sum(StockTransaction.quantity), 0))
                .where(
                    StockTransaction.item_id == item.item_id,
                    StockTransaction.transaction_type == TxType.ISSUED,
                    StockTransaction.created_at < month_start
                )
            )
            prev_qty = max(0, received_sum - issued_sum)

        # 2. Amount Added This Month
        added_qty = db.scalar(
            select(func.coalesce(func.sum(StockTransaction.quantity), 0))
            .where(
                StockTransaction.item_id == item.item_id,
                StockTransaction.transaction_type == TxType.RECEIVED,
                StockTransaction.created_at >= month_start,
                StockTransaction.created_at < month_end
            )
        )

        # 3. Amount Requested/Approved This Month
        requested_qty = db.scalar(
            select(func.coalesce(func.sum(ItemRequest.quantity_approved), 0))
            .where(
                ItemRequest.item_id == item.item_id,
                ItemRequest.store_status == StoreStatus.APPROVED,
                ItemRequest.store_decided_at >= month_start,
                ItemRequest.store_decided_at < month_end
            )
        )

        # 4. Totals
        total_qty = prev_qty + added_qty - requested_qty
        total_price = Decimal(total_qty) * item.price

        # 5. Remarks
        remark = "Low Stock" if total_qty <= 10 else ""

        db.add(
            MonthlyInventorySnapshotItem(
                snapshot_id=snapshot.snapshot_id,
                branch_id=branch_id, # <--- Added here
                item_id=item.item_id,
                serial_number=item.serial_number,
                item_name=item.item_name,
                item_type=item.type_name or "UNKNOWN",
                item_price=item.price,
                prev_month_qty=prev_qty,
                added_qty=added_qty,
                requested_qty=requested_qty,
                total_qty=total_qty,
                total_price=total_price,
                remark=remark,
            )
        )

    db.commit()
    db.refresh(snapshot)
    return snapshot
    
    
def log_action(db: Session, user_id: int, action: str, details: str = None):
    """Helper to add an audit log. Call before db.commit()."""
    db.add(AuditLog(user_id=user_id, action=action, details=details))