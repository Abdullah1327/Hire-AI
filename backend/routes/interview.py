"""
routes/interview.py
Schedule, update and list interviews.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.database.db import get_db
from backend.models.models import Interview, User, InterviewStatus, NotificationType
from backend.schemas.schemas import InterviewCreate, InterviewUpdate, InterviewOut
from backend.services.auth_service import get_current_user, require_hr
from backend.services.notification_service import create_notification

router = APIRouter(prefix="/interview", tags=["Interview"])


@router.post("/schedule", response_model=InterviewOut)
def schedule_interview(
    payload: InterviewCreate,
    db: Session = Depends(get_db),
    hr_user: User = Depends(require_hr),
):
    """HR schedules an interview for a candidate."""
    interview = Interview(
        candidate_name=payload.candidate_name,
        candidate_email=payload.candidate_email,
        job_role=payload.job_role,
        scheduled_at=payload.scheduled_at,
        interviewer=payload.interviewer,
        notes=payload.notes,
        cv_id=payload.cv_id,
        status=InterviewStatus.scheduled,
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)

    # Notify all HR users about the scheduled interview
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title="Interview Scheduled",
            message=f"Interview for {payload.candidate_name} ({payload.job_role}) "
                    f"scheduled on {payload.scheduled_at}.",
            ntype=NotificationType.interview,
        )
    return interview


@router.get("/all", response_model=List[InterviewOut])
def list_interviews(
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR lists all interviews."""
    return db.query(Interview).order_by(Interview.created_at.desc()).all()


@router.get("/{interview_id}", response_model=InterviewOut)
def get_interview(
    interview_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    interview = db.query(Interview).filter(Interview.id == interview_id).first()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")
    return interview


@router.put("/{interview_id}", response_model=InterviewOut)
def update_interview(
    interview_id: int,
    payload: InterviewUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR updates interview status / notes."""
    interview = db.query(Interview).filter(Interview.id == interview_id).first()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")
    if payload.status:
        interview.status = InterviewStatus(payload.status)
    if payload.notes:
        interview.notes = payload.notes
    if payload.interviewer:
        interview.interviewer = payload.interviewer
    db.commit()
    db.refresh(interview)
    return interview
