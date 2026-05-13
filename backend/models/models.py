"""
models/models.py
All SQLAlchemy ORM models for the HR system.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean,
    DateTime, Float, ForeignKey, Enum
)
from sqlalchemy.orm import relationship
from backend.database.db import Base
import enum


# ── Enums ─────────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    employee = "employee"
    hr = "hr"

class LeaveStatus(str, enum.Enum):
    pending  = "pending"
    approved = "approved"
    rejected = "rejected"

class AttendanceStatus(str, enum.Enum):
    present = "present"
    absent  = "absent"
    half_day = "half_day"

class ComplaintStatus(str, enum.Enum):
    open       = "open"
    in_progress = "in_progress"
    resolved   = "resolved"

class InterviewStatus(str, enum.Enum):
    scheduled = "scheduled"
    completed = "completed"
    cancelled = "cancelled"

class NotificationType(str, enum.Enum):
    leave       = "leave"
    attendance  = "attendance"
    interview   = "interview"
    complaint   = "complaint"
    offer       = "offer"
    task_reminder = "task_reminder"
    general     = "general"


# ── Models ────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id          = Column(Integer, primary_key=True, index=True)
    employee_id = Column(String(20), unique=True, index=True, nullable=True)   # e.g. EMP-00001
    name        = Column(String(100), nullable=False)
    email       = Column(String(150), unique=True, index=True, nullable=False)
    password    = Column(String(255), nullable=False)   # plain or hashed — no hashing required per spec
    role        = Column(Enum(UserRole), default=UserRole.employee, nullable=False)
    department  = Column(String(100), nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)
    is_active   = Column(Boolean, default=True)

    # relationships
    leaves        = relationship("Leave",        back_populates="user")
    attendances   = relationship("Attendance",   back_populates="user")
    complaints    = relationship("Complaint",    back_populates="user")
    notifications = relationship("Notification", back_populates="user")
    tasks         = relationship("Task",         back_populates="user")
    reminders     = relationship("Reminder",     back_populates="user")


class Leave(Base):
    __tablename__ = "leaves"

    id          = Column(Integer, primary_key=True, index=True)
    user_id     = Column(Integer, ForeignKey("users.id"), nullable=False)
    leave_type  = Column(String(50), nullable=False)   # sick, casual, annual
    start_date  = Column(String(20), nullable=False)
    end_date    = Column(String(20), nullable=False)
    reason      = Column(Text, nullable=True)
    status      = Column(Enum(LeaveStatus), default=LeaveStatus.pending)
    hr_comment  = Column(Text, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="leaves")


class Attendance(Base):
    __tablename__ = "attendance"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    date       = Column(String(20), nullable=False)
    check_in   = Column(String(10), nullable=True)
    check_out  = Column(String(10), nullable=True)
    status     = Column(Enum(AttendanceStatus), default=AttendanceStatus.present)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="attendances")


class Complaint(Base):
    __tablename__ = "complaints"

    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=False)
    employee_name  = Column(String(150), nullable=True)   # collected via chatbot
    department     = Column(String(150), nullable=True)   # collected via chatbot
    title          = Column(String(200), nullable=False)
    description    = Column(Text, nullable=False)
    category       = Column(String(100), nullable=True)   # salary, harassment, etc.
    status         = Column(Enum(ComplaintStatus), default=ComplaintStatus.open)
    ticket_id      = Column(String(20), unique=True, nullable=False)
    assigned_to    = Column(String(150), nullable=True)   # HR email
    created_at     = Column(DateTime, default=datetime.utcnow)
    updated_at     = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="complaints")


class Interview(Base):
    __tablename__ = "interviews"

    id            = Column(Integer, primary_key=True, index=True)
    candidate_name  = Column(String(150), nullable=False)
    candidate_email = Column(String(150), nullable=False)
    job_role        = Column(String(150), nullable=False)
    scheduled_at    = Column(String(30), nullable=False)   # ISO string
    interviewer     = Column(String(150), nullable=True)
    status          = Column(Enum(InterviewStatus), default=InterviewStatus.scheduled)
    notes           = Column(Text, nullable=True)
    cv_id           = Column(Integer, ForeignKey("cvs.id"), nullable=True)
    created_at      = Column(DateTime, default=datetime.utcnow)

    cv = relationship("CV", back_populates="interviews")


class CV(Base):
    __tablename__ = "cvs"

    id            = Column(Integer, primary_key=True, index=True)
    file_name     = Column(String(255), nullable=False)
    candidate_name = Column(String(150), nullable=True)
    email         = Column(String(150), nullable=True)
    job_role      = Column(String(150), nullable=True)
    raw_text      = Column(Text, nullable=True)
    match_score   = Column(Float, nullable=True)
    summary       = Column(Text, nullable=True)
    status        = Column(String(50), default="new")   # new, shortlisted, rejected
    created_at    = Column(DateTime, default=datetime.utcnow)

    interviews = relationship("Interview", back_populates="cv")


class Notification(Base):
    __tablename__ = "notifications"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    title      = Column(String(200), nullable=False)
    message    = Column(Text, nullable=False)
    type       = Column(Enum(NotificationType), default=NotificationType.general)
    is_read    = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="notifications")


class Policy(Base):
    __tablename__ = "policies"

    id         = Column(Integer, primary_key=True, index=True)
    title      = Column(String(200), nullable=False)
    content    = Column(Text, nullable=False)
    category   = Column(String(100), nullable=True)
    created_by = Column(String(150), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class OfferLetter(Base):
    __tablename__ = "offer_letters"

    id             = Column(Integer, primary_key=True, index=True)
    candidate_name = Column(String(150), nullable=False)
    job_role       = Column(String(150), nullable=False)
    salary         = Column(String(50), nullable=True)
    content        = Column(Text, nullable=False)
    created_by     = Column(String(150), nullable=True)
    created_at     = Column(DateTime, default=datetime.utcnow)

class Task(Base):
    __tablename__ = "tasks"

    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=False)
    description    = Column(String(255), nullable=False)
    deadline       = Column(DateTime, nullable=False)
    notified_1h    = Column(Boolean, default=False)
    notified_30m   = Column(Boolean, default=False)
    last_notified_at = Column(DateTime, nullable=True) # For 5-min intervals
    is_completed   = Column(Boolean, default=False)
    created_at     = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="tasks")

class Reminder(Base):
    __tablename__ = "reminders"

    id             = Column(Integer, primary_key=True, index=True)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=False)
    task           = Column(String(255), nullable=False)
    deadline       = Column(DateTime, nullable=True)   # The actual deadline HR set (local tz-aware)
    remind_at      = Column(DateTime, nullable=False)  # First trigger = deadline - 1h
    status         = Column(String(20), default="pending")  # pending, triggered, snoozed, completed
    last_notified  = Column(DateTime, nullable=True)   # Tracks last 15-min notification time
    snooze_until   = Column(DateTime, nullable=True)   # Non-null when HR clicks Snooze
    is_done        = Column(Boolean, default=False)
    created_at     = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="reminders")
