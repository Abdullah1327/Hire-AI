"""
routes/reminder.py
API endpoints for the Smart Task & Reminder Agent.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timedelta

from backend.database.db import get_db
from backend.models.models import Reminder, User
from backend.schemas.schemas import ReminderOut, ReminderCreate
from backend.services.auth_service import get_current_user

router = APIRouter(prefix="/reminder", tags=["Reminder"])


@router.get("/active", response_model=List[ReminderOut])
def get_active_reminders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Fetch reminders that are currently active for the user:
      - status == 'triggered'  → always show
      - status == 'snoozed' AND snooze_until has passed → show again
    Excludes completed (is_done=True) reminders.
    """
    now = datetime.now()

    # Triggered reminders (standard active)
    triggered = db.query(Reminder).filter(
        Reminder.user_id == current_user.id,
        Reminder.is_done == False,
        Reminder.status == "triggered"
    ).all()

    # Snoozed reminders whose snooze period has expired
    snooze_expired = db.query(Reminder).filter(
        Reminder.user_id == current_user.id,
        Reminder.is_done == False,
        Reminder.status == "snoozed",
        Reminder.snooze_until <= now
    ).all()

    return triggered + snooze_expired


@router.put("/{reminder_id}/done")
def mark_reminder_done(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Mark a reminder as completed — stops all future notifications."""
    reminder = db.query(Reminder).filter(
        Reminder.id == reminder_id,
        Reminder.user_id == current_user.id
    ).first()

    if not reminder:
        raise HTTPException(status_code=404, detail="Reminder not found")

    reminder.is_done    = True
    reminder.status     = "completed"
    reminder.snooze_until = None
    db.commit()
    return {"message": "Reminder marked as done"}


@router.put("/{reminder_id}/snooze")
def snooze_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Snooze a reminder for 15 minutes.
    Sets status='snoozed' and snooze_until = now + 15 min.
    The scheduler re-triggers once snooze_until is reached.
    """
    reminder = db.query(Reminder).filter(
        Reminder.id == reminder_id,
        Reminder.user_id == current_user.id
    ).first()

    if not reminder:
        raise HTTPException(status_code=404, detail="Reminder not found")

    reminder.status      = "snoozed"
    reminder.snooze_until = datetime.now() + timedelta(minutes=15)
    db.commit()
    return {"message": "Reminder snoozed for 15 minutes"}
