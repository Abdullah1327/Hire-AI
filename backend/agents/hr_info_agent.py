"""
agents/hr_info_agent.py
Handles personal HR information queries from employees.
Fetches leave balance, attendance records, and profile info from the DB.

Triggered when an employee asks things like:
  - "How many leaves do I have remaining?"
  - "What is my employee ID?"
  - "Show my attendance this month"
  - "How many sick leaves have I taken?"

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/hr_info_graph.py
    All active chat traffic now flows through the LangGraph hr_info_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from datetime import datetime, date
from sqlalchemy.orm import Session
from sqlalchemy import extract
from backend.models.models import User, Leave, Attendance, LeaveStatus

# ── Leave allocation policy (days per year per type) ─────────────────────────
LEAVE_ALLOCATION = {
    "annual":  20,
    "sick":    10,
    "casual":  10,
}


def _count_leave_days(leave: Leave) -> int:
    """Calculate number of calendar days for a leave record."""
    try:
        fmt = "%Y-%m-%d"
        start = datetime.strptime(leave.start_date, fmt).date()
        end   = datetime.strptime(leave.end_date,   fmt).date()
        return max((end - start).days + 1, 1)
    except Exception:
        return 1


def _get_leave_summary(user: User, db: Session) -> dict:
    """Compute approved leaves taken per type for the current year."""
    current_year = datetime.utcnow().year
    approved_leaves = (
        db.query(Leave)
        .filter(
            Leave.user_id == user.id,
            Leave.status  == LeaveStatus.approved,
        )
        .all()
    )

    used = {"annual": 0, "sick": 0, "casual": 0}
    for lv in approved_leaves:
        # Only count leaves in the current year
        try:
            year = int(lv.start_date[:4])
        except Exception:
            year = current_year
        if year == current_year:
            ltype = lv.leave_type.lower()
            if ltype in used:
                used[ltype] += _count_leave_days(lv)

    remaining = {k: max(LEAVE_ALLOCATION[k] - used[k], 0) for k in used}
    return {"used": used, "remaining": remaining, "allocation": LEAVE_ALLOCATION}


def _get_attendance_summary(user: User, db: Session) -> str:
    """Return a brief attendance summary for the current month."""
    now = datetime.utcnow()
    records = (
        db.query(Attendance)
        .filter(Attendance.user_id == user.id)
        .all()
    )
    # Filter to current month
    this_month = [
        r for r in records
        if r.date.startswith(f"{now.year}-{str(now.month).zfill(2)}")
    ]
    present   = sum(1 for r in this_month if r.status.value == "present")
    absent    = sum(1 for r in this_month if r.status.value == "absent")
    half_day  = sum(1 for r in this_month if r.status.value == "half_day")
    total     = len(this_month)

    if total == 0:
        return "No attendance records found for this month."
    return (
        f"This month ({now.strftime('%B %Y')}): "
        f"**{present}** present, **{absent}** absent, **{half_day}** half-day "
        f"(out of {total} recorded days)."
    )


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Entry point called by the orchestrator.
    Detects what personal info the employee wants and returns it.
    """
    message = intent_data.get("message", "").lower()

    # ── Employee ID / profile query ───────────────────────────────────────────
    if any(kw in message for kw in ["employee id", "emp id", "my id", "what is my id"]):
        emp_id = user.employee_id or f"EMP-{str(user.id).zfill(5)}"
        return {
            "reply": (
                f"👤 **Your Profile**\n"
                f"• **Name:** {user.name}\n"
                f"• **Employee ID:** {emp_id}\n"
                f"• **Email:** {user.email}\n"
                f"• **Department:** {user.department or 'Not set'}\n"
                f"• **Role:** {user.role.value.title()}"
            ),
            "action_taken": "profile_fetched",
        }

    # ── Attendance query ──────────────────────────────────────────────────────
    if any(kw in message for kw in ["attendance", "present", "absent", "check-in", "check in"]):
        summary = _get_attendance_summary(user, db)
        return {
            "reply": f"📅 **Your Attendance**\n{summary}",
            "action_taken": "attendance_fetched",
        }

    # ── Leave balance query (default for this agent) ──────────────────────────
    data = _get_leave_summary(user, db)
    used      = data["used"]
    remaining = data["remaining"]
    alloc     = data["allocation"]

    reply = (
        f"🌴 **Your Leave Balance ({datetime.utcnow().year})**\n\n"
        f"| Type    | Allocated | Used | **Remaining** |\n"
        f"|---------|-----------|------|---------------|\n"
        f"| Annual  | {alloc['annual']}        | {used['annual']}    | **{remaining['annual']}** |\n"
        f"| Sick    | {alloc['sick']}        | {used['sick']}    | **{remaining['sick']}** |\n"
        f"| Casual  | {alloc['casual']}        | {used['casual']}    | **{remaining['casual']}** |\n\n"
        f"_Tip: Use **Agent Mode** to apply for leave directly through the chat._"
    )

    return {
        "reply": reply,
        "action_taken": "leave_balance_fetched",
    }
