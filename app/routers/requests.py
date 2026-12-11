from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_roles
from ..models import BranchVerdict, ItemRequest, Role, StoreStatus, User
from ..schemas import DecisionIn, RequestCreate, RequestOut, VerdictIn
from ..services import create_request, decide_request, set_branch_verdict

router = APIRouter(prefix="/requests", tags=["requests"])


def _month_range(month: str) -> tuple[datetime, datetime]:
    try:
        y, m = map(int, month.split("-"))
        start = datetime(y, m, 1)
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "month must be formatted as YYYY-MM")
    end = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
    return start, end


@router.post("", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def submit_request(
    payload: RequestCreate,
    db: Session = Depends(get_db),
    employee: User = Depends(require_roles(Role.EMPLOYEE, Role.STORE_MANAGER, Role.BRANCH_MANAGER)),
):
    return create_request(
        db, employee, payload.item_id, payload.quantity_requested, payload.request_reason
    )


@router.get("/me", response_model=list[RequestOut])
def my_requests(
    limit: int = 200,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    return db.scalars(
        select(ItemRequest)
        .where(ItemRequest.employee_id == current.user_id)
        .order_by(ItemRequest.request_date.desc())
        .limit(limit)
    ).all()


@router.get("", response_model=list[RequestOut])
def all_requests(
    store_status: StoreStatus | None = None,
    branch_verdict: BranchVerdict | None = None,
    month: str | None = None,
    limit: int = 500,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.STORE_MANAGER, Role.BRANCH_MANAGER)),
):
    q = select(ItemRequest).order_by(ItemRequest.request_date.desc()).limit(limit)
    
    if current.role == Role.STORE_MANAGER:
        # Join the User table (employee) and filter by manager's branch
        q = q.join(User, ItemRequest.employee_id == User.user_id).where(
            User.branch_id == current.branch_id
        )
     
    # Branch Managers only see requests from employees in their branch
    if current.role == Role.BRANCH_MANAGER:
        q = q.join(User, ItemRequest.employee_id == User.user_id).where(User.branch_id == current.branch_id)
        
    if store_status:
        q = q.where(ItemRequest.store_status == store_status)
    if branch_verdict:
        q = q.where(ItemRequest.branch_verdict == branch_verdict)
    if month:
        start, end = _month_range(month)
        q = q.where(ItemRequest.request_date >= start, ItemRequest.request_date < end)
    return db.scalars(q).all()


@router.get("/{request_id}", response_model=RequestOut)
def get_request(
    request_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    req = db.get(ItemRequest, request_id)
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")

    if current.role == Role.EMPLOYEE and req.employee_id != current.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only view your own requests")
        
    if current.role == Role.STORE_MANAGER and req.employee.branch_id != current.branch_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only view requests from your own branch")
        
    return req


@router.post("/{request_id}/decision", response_model=RequestOut)
def store_decision(
    request_id: int,
    payload: DecisionIn,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(Role.STORE_MANAGER)),
):
    return decide_request(
        db, manager, request_id, payload.decision, payload.quantity_approved, payload.comment
    )


@router.post("/{request_id}/branch-verdict", response_model=RequestOut)
def branch_verdict(
    request_id: int,
    payload: VerdictIn,
    db: Session = Depends(get_db),
    branch_manager: User = Depends(require_roles(Role.BRANCH_MANAGER)),
):
    return set_branch_verdict(db, branch_manager, request_id, payload.verdict, payload.comment, payload.password)