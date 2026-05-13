"""
services/notification_service.py
Creates notifications in the database and (optionally) broadcasts them.
"""
import random
import string
from datetime import datetime
from sqlalchemy.orm import Session
from backend.models.models import Notification, NotificationType


def create_notification(
    db:      Session,
    user_id: int,
    title:   str,
    message: str,
    ntype:   NotificationType = NotificationType.general,
) -> Notification:
    """Insert a notification record for a user."""
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        type=ntype,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def mark_read(db: Session, notification_id: int, user_id: int) -> bool:
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if notif:
        notif.is_read = True
        db.commit()
        return True
    return False


def get_user_notifications(db: Session, user_id: int, unread_only: bool = False):
    q = db.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        q = q.filter(Notification.is_read == False)
    return q.order_by(Notification.created_at.desc()).all()


def generate_ticket_id(prefix: str = "TKT") -> str:
    """Generate a random ticket ID, e.g. TKT-A3F9."""
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}-{suffix}"
