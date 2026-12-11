import re
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import Token, UserCreate, UserOut, PasswordChange
from ..security import create_access_token, hash_password, verify_password
from ..services import log_action 



router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    """
    Bootstrap/registration endpoint. In production, restrict to admins
    or disable after initial seeding.
    """
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email already registered")

    user = User(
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


@router.post("/login", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    user = db.scalar(select(User).where(User.username == form.username))
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid User Name or Password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")

    log_action(db, user.user_id, "LOGIN", "User logged in successfully")

    return Token(access_token=create_access_token(user.user_id, user.role.value))


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)):
    return current
    





@router.post("/change-password")
def change_password(
    payload: PasswordChange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Verify current password
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect current password")

    # 2. Check if new password is the same as the old one
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, 
            "New password cannot be the same as the current password"
        )

    # 3. Validate password rules (Uppercase, Number, Special Character)
    if not re.search(r"[A-Z]", payload.new_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must contain at least one uppercase letter")
    if not re.search(r"[0-9]", payload.new_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must contain at least one number")
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", payload.new_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must contain at least one special character")

    # 4. Save the new password
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()

    return {"message": "Password updated successfully"}