"""
schemas/schemas.py
Pydantic v2 request/response schemas for all endpoints.
"""
from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime
from enum import Enum


# ── Auth ──────────────────────────────────────────────────────────

class UserRole(str, Enum):
    employee = "employee"
    hr       = "hr"

class SignupRequest(BaseModel):
    name:       str
    email:      EmailStr
    password:   str
    role:       UserRole = UserRole.employee
    department: Optional[str] = None

class LoginRequest(BaseModel):
    email:    EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    user_id:      int
    name:         str
    role:         str
    employee_id:  Optional[str] = None

class UserOut(BaseModel):
    id:          int
    employee_id: Optional[str]
    name:        str
    email:       str
    role:        str
    department:  Optional[str]
    created_at:  datetime

    model_config = {"from_attributes": True}


# ── Leave ─────────────────────────────────────────────────────────

class LeaveCreate(BaseModel):
    leave_type: str
    start_date: str
    end_date:   str
    reason:     Optional[str] = None

class LeaveUpdate(BaseModel):
    status:     str          # approved / rejected
    hr_comment: Optional[str] = None

class LeaveOut(BaseModel):
    id:         int
    user_id:    int
    leave_type: str
    start_date: str
    end_date:   str
    reason:     Optional[str]
    status:     str
    hr_comment: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Attendance ────────────────────────────────────────────────────

class AttendanceCreate(BaseModel):
    date:      str
    check_in:  Optional[str] = None
    check_out: Optional[str] = None
    status:    str = "present"

class AttendanceOut(BaseModel):
    id:        int
    user_id:   int
    date:      str
    check_in:  Optional[str]
    check_out: Optional[str]
    status:    str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Complaint ─────────────────────────────────────────────────────

class ComplaintCreate(BaseModel):
    title:       str
    description: str
    category:    Optional[str] = None

class ComplaintOut(BaseModel):
    id:            int
    user_id:       int
    employee_name: Optional[str]
    department:    Optional[str]
    title:         str
    description:   str
    category:      Optional[str]
    status:        str
    ticket_id:     str
    assigned_to:   Optional[str]
    created_at:    datetime

    model_config = {"from_attributes": True}


# ── Interview ─────────────────────────────────────────────────────

class InterviewCreate(BaseModel):
    candidate_name:  str
    candidate_email: str
    job_role:        str
    scheduled_at:    str
    interviewer:     Optional[str] = None
    notes:           Optional[str] = None
    cv_id:           Optional[int] = None

class InterviewUpdate(BaseModel):
    status:      Optional[str] = None
    notes:       Optional[str] = None
    interviewer: Optional[str] = None

class InterviewOut(BaseModel):
    id:              int
    candidate_name:  str
    candidate_email: str
    job_role:        str
    scheduled_at:    str
    interviewer:     Optional[str]
    status:          str
    notes:           Optional[str]
    created_at:      datetime

    model_config = {"from_attributes": True}


# ── CV ────────────────────────────────────────────────────────────

class CVOut(BaseModel):
    id:             int
    file_name:      str
    candidate_name: Optional[str]
    email:          Optional[str]
    job_role:       Optional[str]
    match_score:    Optional[float]
    summary:        Optional[str]
    raw_text:       Optional[str]
    status:         str
    created_at:     datetime

    model_config = {"from_attributes": True}

class CVRankRequest(BaseModel):
    job_description: str
    cv_ids:          Optional[List[int]] = None   # None = rank all


# ── Chat ──────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    message:    str
    mode:       str = "chatbot"   # "chatbot" | "agent"
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    reply:      str
    mode:       str
    sources:    Optional[List[str]] = None
    action_taken: Optional[str]   = None


# ── Notification ──────────────────────────────────────────────────

class NotificationOut(BaseModel):
    id:         int
    title:      str
    message:    str
    type:       str
    is_read:    bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Policy ────────────────────────────────────────────────────────

class PolicyCreate(BaseModel):
    title:    str
    content:  str
    category: Optional[str] = None

class PolicyOut(BaseModel):
    id:         int
    title:      str
    content:    str
    category:   Optional[str]
    created_by: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}

# ── Offer ─────────────────────────────────────────────────────────

class OfferCreate(BaseModel):
    candidate_name: str
    job_role:       str
    salary:         Optional[str] = None
    start_date:     Optional[str] = None

class OfferOut(BaseModel):
    id:             int
    candidate_name: str
    job_role:       str
    salary:         Optional[str]
    content:        str
    created_at:     datetime

    model_config = {"from_attributes": True}

# ── Task ──────────────────────────────────────────────────────────

class TaskOut(BaseModel):
    id:           int
    user_id:      int
    description:  str
    deadline:     datetime
    is_completed: bool
    created_at:   datetime

    model_config = {"from_attributes": True}

class TaskResponse(BaseModel):
    action: str  # "complete" | "snooze"

# ── Reminder ──────────────────────────────────────────────────────

class ReminderCreate(BaseModel):
    task:      str
    remind_at: str # ISO String

class ReminderOut(BaseModel):
    id:            int
    user_id:       int
    task:          str
    deadline:      Optional[datetime]
    remind_at:     datetime
    status:        str
    last_notified: Optional[datetime]
    snooze_until:  Optional[datetime]
    is_done:       bool
    created_at:    datetime

    model_config = {"from_attributes": True}
