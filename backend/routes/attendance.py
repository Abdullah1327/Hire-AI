"""
routes/attendance.py
Mark and view attendance records.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, date

from backend.database.db import get_db
from backend.models.models import Attendance, User, AttendanceStatus
from backend.schemas.schemas import AttendanceCreate, AttendanceOut
from backend.services.auth_service import get_current_user, require_hr

router = APIRouter(prefix="/attendance", tags=["Attendance"])


@router.get("/today", response_model=AttendanceOut)
def get_today_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get today's attendance record for the current user."""
    today_str = str(date.today())
    record = (
        db.query(Attendance)
        .filter(Attendance.user_id == current_user.id, Attendance.date == today_str)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="No attendance record for today")
    return record


@router.post("/mark", response_model=AttendanceOut)
def mark_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Employee marks their attendance for today.
    - If no record: Check-in.
    - If record exists without check-out: Check-out.
    """
    today_str = str(date.today())
    now_time = datetime.now().strftime("%H:%M:%S")
    
    existing = (
        db.query(Attendance)
        .filter(Attendance.user_id == current_user.id, Attendance.date == today_str)
        .first()
    )

    if not existing:
        # Check-in flow
        record = Attendance(
            user_id=current_user.id,
            date=today_str,
            check_in=now_time,
            status=AttendanceStatus.present
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    
    if existing.check_out:
        raise HTTPException(status_code=400, detail="Attendance already completed for today")
    
    # Check-out flow
    existing.check_out = now_time
    db.commit()
    db.refresh(existing)
    return existing


@router.get("/my", response_model=List[AttendanceOut])
def my_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Employee views their own attendance records."""
    return (
        db.query(Attendance)
        .filter(Attendance.user_id == current_user.id)
        .order_by(Attendance.date.desc())
        .all()
    )


@router.get("/all", response_model=List[AttendanceOut])
def all_attendance(
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR views all attendance records."""
    return db.query(Attendance).order_by(Attendance.date.desc()).all()


@router.get("/user/{user_id}", response_model=List[AttendanceOut])
def user_attendance(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR views a specific employee's attendance."""
    return (
        db.query(Attendance)
        .filter(Attendance.user_id == user_id)
        .order_by(Attendance.date.desc())
        .all()
    )
