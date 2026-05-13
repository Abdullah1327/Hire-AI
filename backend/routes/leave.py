"""
routes/leave.py
Leave application (employee) and approval (HR) endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.database.db import get_db
from backend.models.models import Leave, User, LeaveStatus, NotificationType
from backend.schemas.schemas import LeaveCreate, LeaveUpdate, LeaveOut
from backend.services.auth_service import get_current_user, require_hr
from backend.services.notification_service import create_notification

router = APIRouter(prefix="/leave", tags=["Leave"])


@router.post("/apply", response_model=LeaveOut)
def apply_leave(
    payload: LeaveCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Employee applies for leave."""
    leave = Leave(
        user_id=current_user.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
        status=LeaveStatus.pending,
    )
    db.add(leave)
    db.commit()
    db.refresh(leave)

    # Notify all HR users
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title="New Leave Application",
            message=f"{current_user.name} applied for {payload.leave_type} leave "
                    f"from {payload.start_date} to {payload.end_date}.",
            ntype=NotificationType.leave,
        )

    return leave


@router.get("/my", response_model=List[LeaveOut])
def my_leaves(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Employee views their own leave history."""
    return db.query(Leave).filter(Leave.user_id == current_user.id).all()


@router.get("/all", response_model=List[LeaveOut])
def all_leaves(
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR views all leave applications."""
    return db.query(Leave).order_by(Leave.created_at.desc()).all()


@router.put("/{leave_id}/decision", response_model=LeaveOut)
def decide_leave(
    leave_id: int,
    payload: LeaveUpdate,
    db: Session = Depends(get_db),
    hr_user: User = Depends(require_hr),
):
    """HR approves or rejects a leave request."""
    leave = db.query(Leave).filter(Leave.id == leave_id).first()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave not found")

    leave.status = LeaveStatus(payload.status)
    leave.hr_comment = payload.hr_comment
    db.commit()
    db.refresh(leave)

    # Notify the employee
    create_notification(
        db, leave.user_id,
        title=f"Leave {payload.status.capitalize()}",
        message=f"Your leave request ({leave.leave_type}, {leave.start_date} – {leave.end_date}) "
                f"has been {payload.status}." + (f" HR comment: {payload.hr_comment}" if payload.hr_comment else ""),
        ntype=NotificationType.leave,
    )
    return leave
