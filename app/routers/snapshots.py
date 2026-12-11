from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_roles
from ..models import Branch, MonthlyInventorySnapshot, Role, User
from ..schemas import SnapshotGenerateIn, SnapshotOut, SnapshotSummary
from ..services import generate_snapshot, prev_month_start

router = APIRouter(prefix="/snapshots", tags=["snapshots"])


def _parse_month(value: str) -> date:
    try:
        y, m = map(int, value.split("-"))
        return date(y, m, 1)
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "month must be formatted as YYYY-MM")


@router.post("/generate", response_model=list[SnapshotSummary], status_code=status.HTTP_201_CREATED)
def create_snapshot(
    payload: SnapshotGenerateIn,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.STORE_MANAGER, Role.BRANCH_MANAGER, Role.ADMIN)),
):
    for_month = _parse_month(payload.month) if payload.month else prev_month_start(date.today())
    
    # If Store Manager, generate only for their branch. Admin can generate for ALL branches.
    if current.role == Role.STORE_MANAGER:
        branches_to_snap = [current.branch_id]
    else:
        branches_to_snap = [b.branch_id for b in db.scalars(select(Branch)).all()]

    snapshots = []
    for b_id in branches_to_snap:
        try:
            snap = generate_snapshot(db, current.user_id, for_month, b_id)
            snapshots.append(snap)
        except HTTPException as e:
            if e.status_code == status.HTTP_409_CONFLICT:
                pass # Skip if already exists
            else:
                raise e
    return snapshots


@router.get("", response_model=list[SnapshotSummary])
def list_snapshots(
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.STORE_MANAGER, Role.BRANCH_MANAGER, Role.ADMIN)),
):
    q = select(MonthlyInventorySnapshot).order_by(MonthlyInventorySnapshot.snapshot_month.desc())
    
    # Store managers only see their own branch's snapshots
    if current.role == Role.STORE_MANAGER:
        q = q.where(MonthlyInventorySnapshot.branch_id == current.branch_id)
        
    return db.scalars(q).all()


@router.get("/{month}", response_model=SnapshotOut)
def get_snapshot(
    month: str,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(Role.STORE_MANAGER, Role.BRANCH_MANAGER, Role.ADMIN)),
):
    for_month = _parse_month(month)
    
    q = select(MonthlyInventorySnapshot).where(MonthlyInventorySnapshot.snapshot_month == for_month)
    if current.role == Role.STORE_MANAGER:
        q = q.where(MonthlyInventorySnapshot.branch_id == current.branch_id)
        
    snapshot = db.scalar(q)
    if not snapshot:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No snapshot for {month}")
        
    # Because we generate per branch, we don't even need the custom `filtered_items` anymore
    return snapshot