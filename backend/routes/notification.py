"""
routes/notification.py
Notification retrieval and mark-as-read endpoints.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List

from backend.database.db import get_db
from backend.models.models import User
from backend.schemas.schemas import NotificationOut
from backend.services.auth_service import get_current_user
from backend.services.notification_service import get_user_notifications, mark_read

router = APIRouter(prefix="/notification", tags=["Notification"])


@router.get("/", response_model=List[NotificationOut])
def my_notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all (or unread) notifications for the current user."""
    return get_user_notifications(db, current_user.id, unread_only)


@router.put("/{notification_id}/read")
def read_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a notification as read."""
    success = mark_read(db, notification_id, current_user.id)
    return {"success": success}
