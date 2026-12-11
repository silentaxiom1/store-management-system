from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_roles
from ..models import Branch, Role, User,AuditLog
from ..schemas import BranchCreate, BranchOut, BranchUpdate, UserCreate, UserOut, UserUpdate, AuditLogOut
from ..security import hash_password

router = APIRouter(
    prefix="/admin", 
    tags=["admin"],
    dependencies=[Depends(require_roles(Role.ADMIN))]
)

# --- BRANCH MANAGEMENT ---
@router.get("/branches", response_model=list[BranchOut])
def list_branches(db: Session = Depends(get_db)):
    return db.scalars(select(Branch).order_by(Branch.branch_name)).all()

@router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(payload: BranchCreate, db: Session = Depends(get_db)):
    branch = Branch(branch_name=payload.branch_name, location=payload.location)
    db.add(branch)
    db.commit()
    db.refresh(branch)
    return branch

@router.patch("/branches/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: int, payload: BranchUpdate, db: Session = Depends(get_db)):
    branch = db.get(Branch, branch_id)
    if not branch:
        raise HTTPException(404, "Branch not found")
        
    if payload.branch_name is not None:
        branch.branch_name = payload.branch_name
    if payload.location is not None:
        branch.location = payload.location
        
    db.commit()
    db.refresh(branch)
    return branch

@router.delete("/branches/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_branch(branch_id: int, db: Session = Depends(get_db)):
    branch = db.get(Branch, branch_id)
    if not branch:
        raise HTTPException(404, "Branch not found")
        
    # Safety Check: Don't delete if users are assigned to it
    user_count = db.scalar(select(func.count()).select_from(User).where(User.branch_id == branch_id))
    if user_count > 0:
        raise HTTPException(400, f"Cannot delete branch. {user_count} users are currently assigned to it.")
        
    db.delete(branch)
    db.commit()
    return None

# --- USER MANAGEMENT ---
@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.full_name)).all()

@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(400, "user name already registered")
   
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(400, "Email already registered")
   
    user = User(
        username=payload.username,
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        branch_id=payload.branch_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, payload: UserUpdate, db: Session = Depends(get_db), 
    current_admin: User = Depends(require_roles(Role.ADMIN))
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
        
    if user.user_id == current_admin.user_id and payload.is_active is False:
        raise HTTPException(400, "You cannot deactivate your own account")
        
    if payload.username is not None: 
        # Check if new username is taken by someone else
        existing = db.scalar(select(User).where(User.username == payload.username, User.user_id != user_id))
        if existing:
            raise HTTPException(400, "Username already taken")
        user.username = payload.username 
        
    if payload.full_name is not None: user.full_name = payload.full_name
    if payload.role is not None: user.role = payload.role
    if payload.branch_id is not None: user.branch_id = payload.branch_id
    if payload.is_active is not None: user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return user

@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int, db: Session = Depends(get_db), 
    current_admin: User = Depends(require_roles(Role.ADMIN))
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.user_id == current_admin.user_id:
        raise HTTPException(400, "You cannot delete your own account")
        
    try:
        db.delete(user)
        db.commit()
    except Exception:
        db.rollback()
        # This triggers if the user has historical item requests tied to their ID
        raise HTTPException(400, "Cannot delete user. They have existing request history. Try deactivating them instead.")
        
    return None


@router.get("/logs", response_model=list[AuditLogOut])
def get_audit_logs(
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.ADMIN)),
):
    # Fetch the latest logs, ordered by most recent
    logs = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return logs