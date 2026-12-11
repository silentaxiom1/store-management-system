from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from datetime import date, datetime, time

from ..database import get_db
from ..deps import require_roles
from ..models import BranchVerdict, ItemRequest, Role, StoreStatus, User
from ..schemas import MonthlyReport, RequestOut, CustomReport

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/monthly", response_model=MonthlyReport)
def monthly_report(
    year: int,
    month: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.BRANCH_MANAGER, Role.STORE_MANAGER)),
):
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)


    q = select(ItemRequest).where(ItemRequest.request_date >= start, ItemRequest.request_date < end)
    
    if current.role == Role.BRANCH_MANAGER:
        q = q.join(User, ItemRequest.employee_id == User.user_id).where(User.branch_id == current.branch_id)

    requests = db.scalars(q.order_by(ItemRequest.request_date)).all()
    
   # requests = db.scalars(
    #    select(ItemRequest)
    #    .where(ItemRequest.request_date >= start, ItemRequest.request_date < end)
    #    .order_by(ItemRequest.request_date)
    #).all()

    def count(field, value):
        return sum(1 for r in requests if field(r) == value)

    return MonthlyReport(
        year=year,
        month=month,
        total_requests=len(requests),
        pending=count(lambda r: r.store_status, StoreStatus.PENDING),
        approved=count(lambda r: r.store_status, StoreStatus.APPROVED),
        declined=count(lambda r: r.store_status, StoreStatus.DECLINED),
        branch_approved=count(lambda r: r.branch_verdict, BranchVerdict.APPROVED),
        branch_declined=count(lambda r: r.branch_verdict, BranchVerdict.DECLINED),
        branch_pending=count(lambda r: r.branch_verdict, BranchVerdict.PENDING),
        requests=[RequestOut.model_validate(r) for r in requests],
    )
    
 
 

@router.get("/custom", response_model=CustomReport)
def custom_report(
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.STORE_MANAGER, Role.BRANCH_MANAGER, Role.ADMIN)),
):
    # Convert date to datetime for querying (start of day to end of day)
    start_dt = datetime.combine(start_date, time.min)
    end_dt = datetime.combine(end_date, time.max)

    # Base query
    q = select(ItemRequest).where(
        ItemRequest.request_date >= start_dt, 
        ItemRequest.request_date <= end_dt
    ).order_by(ItemRequest.request_date.desc())

    # Branch isolation for Store Managers
    if current_user.role == Role.STORE_MANAGER:
        q = q.join(User, ItemRequest.employee_id == User.user_id).where(
            User.branch_id == current_user.branch_id
        )

    requests = db.scalars(q).all()

    def count(field, value):
        return sum(1 for r in requests if field(r) == value)

    return CustomReport(
        start_date=start_date,
        end_date=end_date,
        total_requests=len(requests),
        pending=count(lambda r: r.store_status, StoreStatus.PENDING),
        approved=count(lambda r: r.store_status, StoreStatus.APPROVED),
        declined=count(lambda r: r.store_status, StoreStatus.DECLINED),
        branch_approved=count(lambda r: r.branch_verdict, BranchVerdict.APPROVED),
        branch_declined=count(lambda r: r.branch_verdict, BranchVerdict.DECLINED),
        branch_pending=count(lambda r: r.branch_verdict, BranchVerdict.PENDING),
        requests=[RequestOut.model_validate(r) for r in requests],
    )