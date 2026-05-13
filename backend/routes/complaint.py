"""
routes/complaint.py
Raise and track complaints (employees) / manage (HR).
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.database.db import get_db
from backend.models.models import Complaint, User, ComplaintStatus, NotificationType
from backend.schemas.schemas import ComplaintCreate, ComplaintOut
from backend.services.auth_service import get_current_user, require_hr
from backend.services.notification_service import create_notification, generate_ticket_id

router = APIRouter(prefix="/complaint", tags=["Complaint"])


@router.post("/raise", response_model=ComplaintOut)
def raise_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Employee raises a complaint — auto-assigns ticket and notifies HR."""
    ticket = generate_ticket_id("CMP")
    complaint = Complaint(
        user_id=current_user.id,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        ticket_id=ticket,
        status=ComplaintStatus.open,
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)

    # Notify all HR users
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title="New Complaint Raised",
            message=f"[{ticket}] {current_user.name} raised a complaint: {payload.title}",
            ntype=NotificationType.complaint,
        )

    # Notify employee of ticket creation
    create_notification(
        db, current_user.id,
        title="Complaint Submitted",
        message=f"Your complaint has been submitted. Ticket ID: {ticket}",
        ntype=NotificationType.complaint,
    )
    return complaint


@router.get("/my", response_model=List[ComplaintOut])
def my_complaints(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Complaint).filter(Complaint.user_id == current_user.id).all()


@router.get("/all", response_model=List[ComplaintOut])
def all_complaints(
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    return db.query(Complaint).order_by(Complaint.created_at.desc()).all()


@router.put("/{complaint_id}/status")
def update_complaint_status(
    complaint_id: int,
    status: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR updates complaint status."""
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    complaint.status = ComplaintStatus(status)
    db.commit()
    return {"message": f"Complaint {complaint_id} updated to {status}"}
