"""
backend/langgraph_agents/graphs/complaint_graph.py

LangGraph sub-graph for the Complaint domain.
Handles multi-turn complaint collection, Groq classification, DB persistence,
and notifications for both HR and the employee.

Migrates:
  - conversation_manager.py  (complaint flow)
  - complaint_agent.py

Graph: start_complaint_flow → collect_complaint_info → classify_complaint
                                                               │
                                                         submit_complaint → END
"""
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents import conversation_store as store
from backend.langgraph_agents.llm_responder import (
    smart_complaint_opener,
    smart_complaint_followup,
    smart_cancel_reply,
)

# ── Field definitions ─────────────────────────────────────────────────────────
# name, department, email are auto-filled from the logged-in session
_STEPS = ["description"]


def _next_missing(flow_data: dict) -> str | None:
    for key in _STEPS:
        if not str(flow_data.get(key, "")).strip():
            return key
    return None


# ── Nodes ─────────────────────────────────────────────────────────────────────

def start_complaint_flow_node(state: HRAgentState) -> HRAgentState:
    """Auto-fill known fields from session and ask for the complaint description."""
    uid = state["user_id"]
    # Pre-populate from the logged-in user's session
    initial_data = {
        "name":       state["user_name"],
        "department": state.get("user_dept") or "N/A",
        "email":      state["user_email"],
    }
    store.set_flow_state(uid, {"flow": "complaint", "flow_data": initial_data, "flow_flags": {}})

    reply = smart_complaint_opener(state["user_name"])
    return {
        **state,
        "flow":         "complaint",
        "flow_data":    initial_data,
        "reply":        reply,
        "action_taken": "complaint_collecting:description",
    }


def collect_complaint_info_node(state: HRAgentState) -> HRAgentState:
    """Collect the complaint description. Ask a smart follow-up if it's too brief."""
    uid     = state["user_id"]
    message = state["message"].strip()

    # Handle cancellation
    if message.lower() in ("cancel", "stop", "abort", "quit", "exit"):
        store.clear_flow_state(uid)
        return {
            **state,
            "flow":  None,
            "reply": smart_cancel_reply("complaint", state["user_name"]),
            "action_taken": "flow_cancelled",
        }

    flow_data = store.get_flow_data(uid)

    # Store the description
    if not str(flow_data.get("description", "")).strip():
        # First time — check if the description is detailed enough
        if len(message) < 15:
            return {
                **state,
                "flow":         "complaint",
                "flow_data":    flow_data,
                "reply":        smart_complaint_followup(state["user_name"]),
                "action_taken": "complaint_collecting:description",
            }
        store.update_flow_data(uid, "description", message)
        flow_data = store.get_flow_data(uid)

    # All collected — proceed to classification
    return {**state, "flow": "complaint", "flow_data": flow_data, "reply": None}


def classify_complaint_node(state: HRAgentState) -> HRAgentState:
    """Classify complaint category/title using Groq."""
    import os, json
    from groq import Groq
    from dotenv import load_dotenv, find_dotenv
    import httpx
    load_dotenv(find_dotenv(), override=True)

    uid       = state["user_id"]
    flow_data = store.get_flow_data(uid)
    desc      = flow_data.get("description", "")

    classification = {"category": "other", "title": desc[:80] or "Employee Complaint"}
    try:
        client = Groq(api_key=os.getenv("GROQ_API_KEY"), http_client=httpx.Client())
        model  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        prompt = (
            "Classify this employee complaint. "
            "Respond ONLY in valid JSON with no extra text:\n"
            '{"category": "<salary|workload|technical|other>", '
            '"title": "<short descriptive title under 80 chars>"}\n\n'
            f"Complaint: {desc}"
        )
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=150,
        )
        raw = resp.choices[0].message.content.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        classification = json.loads(raw)
    except Exception:
        pass

    # Store classification in flags so submit can access it
    store.set_flow_flag(uid, "classification", classification)
    return {**state, "flow_data": flow_data}


def submit_complaint_node(state: HRAgentState) -> HRAgentState:
    """Persist complaint to DB and notify HR + employee."""
    from backend.models.models import Complaint, User, ComplaintStatus, NotificationType
    from backend.services.notification_service import create_notification, generate_ticket_id

    uid            = state["user_id"]
    db             = state["db_session"]
    flow_data      = store.get_flow_data(uid)
    flags          = store.get_flow_flags(uid)
    classification = flags.get("classification", {"category": "other", "title": "Employee Complaint"})
    store.clear_flow_state(uid)

    name        = flow_data.get("name",        state["user_name"])
    department  = flow_data.get("department",  "N/A")
    email       = flow_data.get("email",       state["user_email"])
    description = flow_data.get("description", "")
    ticket      = generate_ticket_id("CMP")

    complaint = Complaint(
        user_id=uid,
        employee_name=name,
        department=department,
        title=classification["title"],
        description=description,
        category=classification["category"],
        ticket_id=ticket,
        status=ComplaintStatus.open,
        assigned_to=None,
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)

    # Notify HR
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title=f"New Complaint [{classification['category'].upper()}] — Ticket {ticket}",
            message=(
                f"A new complaint has been raised.\n"
                f"Ticket:     {ticket}\n"
                f"Issue:      {classification['title']}\n"
                f"Details:    {description[:200]}\n"
                f"Raised by:  {name} | Dept: {department} | Email: {email}"
            ),
            ntype=NotificationType.complaint,
        )

    # Notify employee
    create_notification(
        db, uid,
        title="Complaint Submitted",
        message=f"Your complaint (Ticket: {ticket}) has been received. HR will follow up shortly.",
        ntype=NotificationType.complaint,
    )

    return {
        **state,
        "flow": None,
        "reply": (
            f"Your complaint has been submitted successfully!\n\n"
            f"**Ticket Number:** `{ticket}`\n"
            f"**Category:** {classification['category'].title()}\n"
            f"**Summary:** {classification['title']}\n\n"
            f"HR has been notified and will review your complaint shortly.\n"
            f"Please keep your ticket number **{ticket}** for reference."
        ),
        "action_taken": f"complaint_created:ticket={ticket}",
    }


# ── Routing ───────────────────────────────────────────────────────────────────

def _route_after_collect(state: HRAgentState) -> str:
    if state.get("reply"):   # still mid-flow or cancelled
        return END
    return "classify_complaint"


def _entry_route(state: HRAgentState) -> str:
    if store.has_active_flow(state["user_id"]):
        return "collect_complaint_info"
    return "start_complaint_flow"


# ── Build & compile ───────────────────────────────────────────────────────────

def build_complaint_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("start_complaint_flow",   start_complaint_flow_node)
    builder.add_node("collect_complaint_info", collect_complaint_info_node)
    builder.add_node("classify_complaint",     classify_complaint_node)
    builder.add_node("submit_complaint",       submit_complaint_node)

    builder.set_conditional_entry_point(
        _entry_route,
        {
            "start_complaint_flow":   "start_complaint_flow",
            "collect_complaint_info": "collect_complaint_info",
        },
    )
    builder.add_edge("start_complaint_flow", END)
    builder.add_conditional_edges(
        "collect_complaint_info",
        _route_after_collect,
        {"classify_complaint": "classify_complaint", END: END},
    )
    builder.add_edge("classify_complaint", "submit_complaint")
    builder.add_edge("submit_complaint",   END)

    return builder.compile()


complaint_graph = build_complaint_graph()
