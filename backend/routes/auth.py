"""
routes/auth.py
Signup and login endpoints — returns JWT token on success.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.models.models import User, UserRole
from backend.schemas.schemas import SignupRequest, LoginRequest, TokenResponse, UserOut
from backend.services.auth_service import create_access_token

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    """Register a new user (employee or HR)."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        name=payload.name,
        email=payload.email,
        password=payload.password,      # plain text — no hashing per spec
        role=UserRole(payload.role.value),
        department=payload.department,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Generate unique employee ID using the DB-assigned primary key
    user.employee_id = f"EMP-{str(user.id).zfill(5)}"
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        name=user.name,
        role=user.role.value,
        employee_id=user.employee_id,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate a user and return a JWT."""
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or user.password != payload.password:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        name=user.name,
        role=user.role.value,
    )


@router.get("/me", response_model=UserOut)
def get_me(db: Session = Depends(get_db),
           current_user: User = Depends(__import__("backend.services.auth_service", fromlist=["get_current_user"]).get_current_user)):
    return current_user
