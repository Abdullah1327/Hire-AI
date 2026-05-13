"""
backend/langgraph_agents/graphs/leave_graph.py

LangGraph sub-graph for the Leave domain.
Handles both multi-turn employee leave applications and HR leave approvals.

Migrates:
  - conversation_manager.py  (leave flow: collect → limit check → submit)
  - leave_agent.py           (apply_leave + approve_leave actions)

Graph structure:
  check_active_flow
      │
      ├── has active flow ──► collect_leave_info ──► [all collected?]
      │                                                    │
      │                                               check_leave_limit
      │                                                    │
      │                                               submit_leave ──► END
      │
      └── new flow (apply_leave)  ──► start_leave_flow ──► collect_leave_info
      └── approve_leave           ──► approve_leave_node ──► END
"""
from datetime import datetime
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents import conversation_store as store
from backend.langgraph_agents.llm_responder import ask_question, smart_cancel_reply

# ── Field definitions ─────────────────────────────────────────────────────────
# name + department are auto-filled from the logged-in session
_STEPS = ["leave_type", "start_date", "end_date", "reason"]


# ── Helper ────────────────────────────────────────────────────────────────────

def _check_monthly_limit(user_id: int, db) -> dict:
    """Return {used, exceeded} — max 2 leaves per month policy."""
    from backend.models.models import Leave, LeaveStatus
    now   = datetime.utcnow()
    month = now.strftime("%Y-%m")
    leaves = (
        db.query(Leave)
        .filter(
            Leave.user_id == user_id,
            Leave.status.in_([LeaveStatus.approved, LeaveStatus.pending]),
        )
        .all()
    )
    used = sum(1 for lv in leaves if str(lv.start_date).startswith(month))
    return {"used": used, "exceeded": used >= 2}


def _next_missing_field(flow_data: dict) -> str | None:
    for key in _STEPS:
        if not str(flow_data.get(key, "")).strip():
            return key
    return None



# ── Nodes ─────────────────────────────────────────────────────────────────────

def start_leave_flow_node(state: HRAgentState) -> HRAgentState:
    """Auto-fill name/dept, check leave limit, and ask for leave type."""
    uid = state["user_id"]
    db  = state["db_session"]

    # Check leave limit BEFORE starting the flow
    result = _check_monthly_limit(uid, db)
    if result["exceeded"]:
        return {
            **state,
            "flow": None,
            "reply": (
                f"Sorry {state['user_name']}, I checked your balance and you've already used "
                f"**{result['used']} leave(s)** this month.\n\n"
                "Our policy allows a maximum of **2 leaves per month**.\n"
                "If you have an emergency, please contact HR directly."
            ),
            "action_taken": "leave_limit_exceeded",
        }

    # Auto-fill from session
    initial_data = {
        "name":       state["user_name"],
        "department": state.get("user_dept") or "N/A",
    }
    store.set_flow_state(uid, {
        "flow": "leave", "flow_data": initial_data,
        "flow_flags": {"limit_checked": True},
    })

    reply = ask_question("leave", "leave_type", initial_data, state["user_name"])
    return {
        **state,
        "flow":       "leave",
        "flow_data":  initial_data,
        "reply":      reply,
        "action_taken": "leave_collecting:leave_type",
    }


def collect_leave_info_node(state: HRAgentState) -> HRAgentState:
    """Store the user's answer and ask the next smart question."""
    uid     = state["user_id"]
    message = state["message"].strip()
    db      = state["db_session"]

    # Handle cancellation
    if message.lower() in ("cancel", "stop", "abort", "quit", "exit"):
        store.clear_flow_state(uid)
        return {
            **state,
            "flow": None,
            "reply": smart_cancel_reply("leave", state["user_name"]),
            "action_taken": "flow_cancelled",
        }

    flow_data = store.get_flow_data(uid)

    # Store current answer into the next missing field
    missing = _next_missing_field(flow_data)
    if missing:
        store.update_flow_data(uid, missing, message)
        flow_data = store.get_flow_data(uid)

    # Ask next missing field with an LLM-generated question
    next_field = _next_missing_field(flow_data)
    if next_field:
        question = ask_question("leave", next_field, flow_data, state["user_name"])
        return {
            **state,
            "flow":         "leave",
            "flow_data":    flow_data,
            "reply":        question,
            "action_taken": f"leave_collecting:{next_field}",
        }

    # All fields collected — ready to submit
    return {**state, "flow": "leave", "flow_data": flow_data, "reply": None}


def submit_leave_node(state: HRAgentState) -> HRAgentState:
    """Create the Leave DB record and notify HR."""
    from backend.models.models import Leave, User, LeaveStatus, NotificationType
    from backend.services.notification_service import create_notification

    uid  = state["user_id"]
    db   = state["db_session"]
    data = store.get_flow_data(uid)
    store.clear_flow_state(uid)

    # Double-check limit at submit time
    limit = _check_monthly_limit(uid, db)
    if limit["exceeded"]:
        return {
            **state,
            "flow": None,
            "reply": (
                f"Sorry, I cannot submit this leave request.\n"
                f"You have already used **{limit['used']} leave(s)** this month.\n"
                "Our policy allows a maximum of **2 leaves per month**.\n\n"
                "Please contact HR directly if this is an emergency."
            ),
            "action_taken": "leave_limit_exceeded",
        }

    leave_type = data.get("leave_type", "casual").lower().strip()
    valid_types = ("sick", "casual", "annual")
    if leave_type not in valid_types:
        for vt in valid_types:
            if vt in leave_type:
                leave_type = vt
                break
        else:
            leave_type = "casual"

    start_date = data.get("start_date", "").strip()
    end_date   = data.get("end_date",   "").strip()
    reason     = data.get("reason", "Not provided")
    name       = data.get("name", state["user_name"])
    department = data.get("department", "N/A")

    leave = Leave(
        user_id=uid,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        reason=reason,
        status=LeaveStatus.pending,
    )
    db.add(leave)
    db.commit()
    db.refresh(leave)

    # Notify HR
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title=f"New Leave Request from {name} — Leave #{leave.id}",
            message=(
                f"Employee:  {name} | Dept: {department}\n"
                f"Type:      {leave_type.title()} Leave\n"
                f"Period:    {start_date} to {end_date}\n"
                f"Reason:    {reason}\n"
                f"Leave ID:  #{leave.id}"
            ),
            ntype=NotificationType.leave,
        )

    # Notify employee
    create_notification(
        db, uid,
        title="Leave Application Submitted",
        message=(
            f"Your {leave_type} leave application (Leave #{leave.id}) "
            f"from {start_date} to {end_date} has been submitted. Pending HR approval."
        ),
        ntype=NotificationType.leave,
    )

    return {
        **state,
        "flow": None,
        "reply": (
            f"Your leave application has been submitted successfully!\n\n"
            f"**Leave ID:** `#{leave.id}`\n"
            f"**Type:** {leave_type.title()} Leave\n"
            f"**Duration:** {start_date} to {end_date}\n"
            f"**Reason:** {reason}\n"
            f"**Status:** Pending HR Approval\n\n"
            "HR has been notified and will review your request soon."
        ),
        "action_taken": f"leave_applied:id={leave.id}",
    }


def approve_leave_node(state: HRAgentState) -> HRAgentState:
    """HR action: approve or reject a leave request by ID."""
    from backend.models.models import Leave, LeaveStatus, NotificationType
    from backend.services.notification_service import create_notification

    db       = state["db_session"]
    data     = state.get("intent_data") or {}
    leave_id = data.get("leave_id")
    status   = data.get("status", "approved")

    if not leave_id:
        return {**state, "reply": "❌ Please specify the Leave ID to approve or reject.", "action_taken": None}

    leave = db.query(Leave).filter(Leave.id == leave_id).first()
    if not leave:
        return {**state, "reply": f"❌ Leave request #{leave_id} not found.", "action_taken": None}

    try:
        leave.status = LeaveStatus(status)
        db.commit()
        create_notification(
            db, leave.user_id,
            title=f"Leave {status.capitalize()}",
            message=f"Your leave request for {leave.leave_type} has been {status} by HR.",
            ntype=NotificationType.leave,
        )
        return {
            **state,
            "reply": f"✅ Leave request #{leave_id} has been **{status}**.",
            "action_taken": f"leave_{status}:id={leave_id}",
        }
    except Exception as e:
        return {**state, "reply": f"❌ Error updating leave: {str(e)}", "action_taken": "error"}


# ── Routing logic ─────────────────────────────────────────────────────────────

def _route_after_collect(state: HRAgentState) -> str:
    """After collecting, decide: ask more, or submit."""
    if state.get("reply"):          # still asking questions / error
        return END
    return "submit_leave"


def _entry_route(state: HRAgentState) -> str:
    intent = state.get("intent", "")
    if intent == "approve_leave":
        return "approve_leave"
    if store.has_active_flow(state["user_id"]):
        return "collect_leave_info"
    return "start_leave_flow"


# ── Build & compile ───────────────────────────────────────────────────────────

def build_leave_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("start_leave_flow",   start_leave_flow_node)
    builder.add_node("collect_leave_info", collect_leave_info_node)
    builder.add_node("submit_leave",       submit_leave_node)
    builder.add_node("approve_leave",      approve_leave_node)

    builder.set_conditional_entry_point(
        _entry_route,
        {
            "start_leave_flow":   "start_leave_flow",
            "collect_leave_info": "collect_leave_info",
            "approve_leave":      "approve_leave",
        },
    )
    builder.add_edge("start_leave_flow", END)
    builder.add_conditional_edges("collect_leave_info", _route_after_collect, {"submit_leave": "submit_leave", END: END})
    builder.add_edge("submit_leave",  END)
    builder.add_edge("approve_leave", END)

    return builder.compile()


leave_graph = build_leave_graph()
