"""
backend/langgraph_agents/graphs/attendance_graph.py

LangGraph sub-graph for marking attendance.
Migrates: attendance_agent.py

Graph: check_duplicate_node → mark_attendance_node → END
"""
from datetime import datetime
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState


def check_duplicate_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import Attendance
    db      = state["db_session"]
    data    = state.get("intent_data") or {}
    date    = data.get("date", datetime.today().strftime("%Y-%m-%d"))

    existing = (
        db.query(Attendance)
        .filter(Attendance.user_id == state["user_id"], Attendance.date == date)
        .first()
    )
    if existing:
        return {
            **state,
            "reply":        f"⚠️ Attendance for {date} is already marked as '{existing.status.value}'.",
            "action_taken": "attendance_already_marked",
        }
    return {**state, "reply": None}


def mark_attendance_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import Attendance, AttendanceStatus
    db        = state["db_session"]
    data      = state.get("intent_data") or {}
    date      = data.get("date",      datetime.today().strftime("%Y-%m-%d"))
    check_in  = data.get("check_in",  datetime.now().strftime("%H:%M"))
    check_out = data.get("check_out", None)
    status    = data.get("status",    "present")

    record = Attendance(
        user_id=state["user_id"],
        date=date, check_in=check_in, check_out=check_out,
        status=AttendanceStatus(status),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        **state,
        "reply": f"✅ Attendance marked as '{status}' for {date}." + (f" Check-in: {check_in}" if check_in else ""),
        "action_taken": f"attendance_marked:id={record.id}",
    }


def _route_after_check(state: HRAgentState) -> str:
    return END if state.get("reply") else "mark_attendance"


def build_attendance_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("check_duplicate", check_duplicate_node)
    builder.add_node("mark_attendance", mark_attendance_node)
    builder.set_entry_point("check_duplicate")
    builder.add_conditional_edges("check_duplicate", _route_after_check,
                                  {"mark_attendance": "mark_attendance", END: END})
    builder.add_edge("mark_attendance", END)
    return builder.compile()


attendance_graph = build_attendance_graph()
