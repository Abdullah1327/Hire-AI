"""
backend/langgraph_agents/graphs/hr_info_graph.py

LangGraph sub-graph for personal HR information queries.
Migrates: hr_info_agent.py

Graph: detect_query_type → fetch_profile | fetch_attendance | fetch_leave_balance → END
"""
from datetime import datetime
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState

LEAVE_ALLOCATION = {"annual": 20, "sick": 10, "casual": 10}


def _count_leave_days(leave) -> int:
    try:
        from datetime import datetime as dt
        start = dt.strptime(leave.start_date, "%Y-%m-%d").date()
        end   = dt.strptime(leave.end_date,   "%Y-%m-%d").date()
        return max((end - start).days + 1, 1)
    except Exception:
        return 1


def detect_query_type_node(state: HRAgentState) -> HRAgentState:
    """Classify the query into: profile | attendance | leave_balance."""
    msg = state["message"].lower()
    if any(kw in msg for kw in ["employee id", "emp id", "my id", "what is my id", "my profile", "who am i"]):
        return {**state, "intent": "profile"}
    if any(kw in msg for kw in ["attendance", "present", "absent", "check-in", "check in"]):
        return {**state, "intent": "attendance"}
    return {**state, "intent": "leave_balance"}


def fetch_profile_node(state: HRAgentState) -> HRAgentState:
    db      = state["db_session"]
    from backend.models.models import User
    user    = db.query(User).filter(User.id == state["user_id"]).first()
    emp_id  = (user.employee_id if user else None) or f"EMP-{str(state['user_id']).zfill(5)}"
    dept    = (user.department if user else None) or "Not set"
    role    = (user.role.value.title() if user else "Unknown")
    return {
        **state,
        "reply": (
            f"👤 **Your Profile**\n"
            f"• **Name:** {state['user_name']}\n"
            f"• **Employee ID:** {emp_id}\n"
            f"• **Email:** {state['user_email']}\n"
            f"• **Department:** {dept}\n"
            f"• **Role:** {role}"
        ),
        "action_taken": "profile_fetched",
    }


def fetch_attendance_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import Attendance
    db  = state["db_session"]
    now = datetime.utcnow()
    records = db.query(Attendance).filter(Attendance.user_id == state["user_id"]).all()
    this_month = [
        r for r in records
        if r.date.startswith(f"{now.year}-{str(now.month).zfill(2)}")
    ]
    present  = sum(1 for r in this_month if r.status.value == "present")
    absent   = sum(1 for r in this_month if r.status.value == "absent")
    half_day = sum(1 for r in this_month if r.status.value == "half_day")
    total    = len(this_month)
    if total == 0:
        summary = "No attendance records found for this month."
    else:
        summary = (
            f"This month ({now.strftime('%B %Y')}): "
            f"**{present}** present, **{absent}** absent, **{half_day}** half-day "
            f"(out of {total} recorded days)."
        )
    return {**state, "reply": f"📅 **Your Attendance**\n{summary}", "action_taken": "attendance_fetched"}


def fetch_leave_balance_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import Leave, LeaveStatus
    db           = state["db_session"]
    current_year = datetime.utcnow().year
    approved     = db.query(Leave).filter(
        Leave.user_id == state["user_id"],
        Leave.status  == LeaveStatus.approved,
    ).all()

    used = {"annual": 0, "sick": 0, "casual": 0}
    for lv in approved:
        try:
            year = int(lv.start_date[:4])
        except Exception:
            year = current_year
        if year == current_year:
            ltype = lv.leave_type.lower()
            if ltype in used:
                used[ltype] += _count_leave_days(lv)

    remaining = {k: max(LEAVE_ALLOCATION[k] - used[k], 0) for k in used}
    alloc     = LEAVE_ALLOCATION

    reply = (
        f"🌴 **Your Leave Balance ({current_year})**\n\n"
        f"| Type    | Allocated | Used | **Remaining** |\n"
        f"|---------|-----------|------|---------------|\n"
        f"| Annual  | {alloc['annual']}        | {used['annual']}    | **{remaining['annual']}** |\n"
        f"| Sick    | {alloc['sick']}        | {used['sick']}    | **{remaining['sick']}** |\n"
        f"| Casual  | {alloc['casual']}        | {used['casual']}    | **{remaining['casual']}** |\n\n"
        "_Tip: Use **Agent Mode** to apply for leave directly through the chat._"
    )
    return {**state, "reply": reply, "action_taken": "leave_balance_fetched"}


def _route_by_query_type(state: HRAgentState) -> str:
    intent = state.get("intent", "leave_balance")
    return {"profile": "fetch_profile", "attendance": "fetch_attendance"}.get(intent, "fetch_leave_balance")


def build_hr_info_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("detect_query_type",   detect_query_type_node)
    builder.add_node("fetch_profile",       fetch_profile_node)
    builder.add_node("fetch_attendance",    fetch_attendance_node)
    builder.add_node("fetch_leave_balance", fetch_leave_balance_node)

    builder.set_entry_point("detect_query_type")
    builder.add_conditional_edges(
        "detect_query_type", _route_by_query_type,
        {"fetch_profile": "fetch_profile", "fetch_attendance": "fetch_attendance", "fetch_leave_balance": "fetch_leave_balance"},
    )
    builder.add_edge("fetch_profile",       END)
    builder.add_edge("fetch_attendance",    END)
    builder.add_edge("fetch_leave_balance", END)
    return builder.compile()


hr_info_graph = build_hr_info_graph()
