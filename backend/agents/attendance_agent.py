"""
agents/attendance_agent.py
Handles attendance marking via agent chat mode.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/attendance_graph.py
    All active chat traffic now flows through the LangGraph attendance_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from datetime import datetime
from sqlalchemy.orm import Session
from backend.models.models import Attendance, User, AttendanceStatus


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data keys:
      action    : "mark_attendance"
      date      : str  (YYYY-MM-DD, defaults to today)
      check_in  : str  (HH:MM, optional)
      check_out : str  (HH:MM, optional)
      status    : str  (present / absent / half_day)
    """
    action    = intent_data.get("action", "mark_attendance")
    date      = intent_data.get("date",     datetime.today().strftime("%Y-%m-%d"))
    check_in  = intent_data.get("check_in",  datetime.now().strftime("%H:%M"))
    check_out = intent_data.get("check_out", None)
    status    = intent_data.get("status",   "present")

    # Prevent duplicate
    existing = (
        db.query(Attendance)
        .filter(Attendance.user_id == user.id, Attendance.date == date)
        .first()
    )
    if existing:
        return {
            "reply": f"⚠️ Attendance for {date} is already marked as '{existing.status.value}'.",
            "action_taken": "attendance_already_marked",
        }

    record = Attendance(
        user_id=user.id,
        date=date,
        check_in=check_in,
        check_out=check_out,
        status=AttendanceStatus(status),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "reply": f"✅ Attendance marked as '{status}' for {date}."
                 + (f" Check-in: {check_in}" if check_in else ""),
        "action_taken": f"attendance_marked:id={record.id}",
    }
