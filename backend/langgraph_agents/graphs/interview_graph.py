"""
backend/langgraph_agents/graphs/interview_graph.py

LangGraph sub-graph for scheduling interviews (HR only).
Migrates: interview_agent.py + interview flow from conversation_manager.py

Graph:
  check_active_flow
    ├── active  → collect_interview_info → [complete?] → confirm → submit → END
    └── new     → fetch_candidates → collect_interview_info → ...
"""
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents import conversation_store as store
from backend.langgraph_agents.llm_responder import (
    ask_question,
    smart_cancel_reply,
    smart_interview_opener,
    smart_interview_summary,
)

# NOTE: "notes" is optional — stored as "__skipped__" when user types skip/none
_STEPS = ["candidate_choice", "job_role", "interviewer", "datetime_text", "candidate_email", "notes", "confirm"]
_SKIP_SENTINEL = "__skipped__"


def _next_missing(flow_data: dict) -> str | None:
    for key in _STEPS:
        val = str(flow_data.get(key, "")).strip()
        # A field is considered answered if it has a non-empty value OR is the skip sentinel
        if not val:
            return key
    return None


def _build_candidate_list(candidates: list) -> str:
    if not candidates:
        return (
            "No candidates found in the CV database yet.\n\n"
            "You can still **type the candidate name manually** to proceed."
        )
    lines = ["**Please select a candidate** by typing their number or name:\n"]
    for i, cv in enumerate(candidates, 1):
        name  = cv.get("name", "Unknown")
        role  = cv.get("job_role") or "N/A"
        score = cv.get("match_score")
        score_str = f"{score:.0f}/100" if score is not None else "N/A"
        lines.append(f"{i}. **{name}** — {role} (Score: {score_str})")
    return "\n".join(lines)


# ── Nodes ─────────────────────────────────────────────────────────────────────

def fetch_candidates_node(state: HRAgentState) -> HRAgentState:
    """Fetch candidate list and start interview flow."""
    from backend.models.models import CV
    db  = state["db_session"]
    uid = state["user_id"]

    cvs = db.query(CV).filter(CV.candidate_name.isnot(None)).all()
    candidates = [
        {"name": cv.candidate_name, "job_role": cv.job_role, "match_score": cv.match_score, "email": cv.email or ""}
        for cv in cvs if cv.candidate_name and cv.candidate_name.strip()
    ]

    store.set_flow_state(uid, {
        "flow":       "interview",
        "flow_data":  {},
        "flow_flags": {"candidates": candidates, "hr_name": state["user_name"]},
    })

    # LLM-generated opener + candidate list
    opener   = smart_interview_opener(state["user_name"], candidates)
    cand_list = _build_candidate_list(candidates)
    reply    = f"{opener}\n\n{cand_list}"

    return {
        **state,
        "flow":         "interview",
        "reply":        reply,
        "action_taken": "interview_collecting:candidate_choice",
    }


def collect_interview_info_node(state: HRAgentState) -> HRAgentState:
    uid     = state["user_id"]
    message = state["message"].strip()

    if message.lower() in ("cancel", "stop", "abort", "quit", "exit"):
        store.clear_flow_state(uid)
        return {**state, "flow": None,
                "reply": smart_cancel_reply("interview", state["user_name"]),
                "action_taken": "flow_cancelled"}

    flow_data  = store.get_flow_data(uid)
    flags      = store.get_flow_flags(uid)
    candidates = flags.get("candidates", [])
    hr_name    = flags.get("hr_name", state["user_name"])

    missing = _next_missing(flow_data)

    if missing == "candidate_choice":
        chosen = None
        if message.isdigit():
            idx = int(message) - 1
            if 0 <= idx < len(candidates):
                chosen = candidates[idx]["name"]
                # Pre-fill email from CV data if available
                cv_email = candidates[idx].get("email", "")
                if cv_email:
                    store.update_flow_data(uid, "candidate_email", cv_email)
        else:
            for c in candidates:
                if message.lower() in c["name"].lower():
                    chosen = c["name"]
                    cv_email = c.get("email", "")
                    if cv_email:
                        store.update_flow_data(uid, "candidate_email", cv_email)
                    break
            if not chosen:
                chosen = message  # accept free text
        store.update_flow_data(uid, "candidate_choice", chosen or message)
        flow_data = store.get_flow_data(uid)

    elif missing == "interviewer":
        interviewer = hr_name if message.lower() in ("me", "myself", "") else message
        store.update_flow_data(uid, "interviewer", interviewer)
        flow_data = store.get_flow_data(uid)

    elif missing == "notes":
        # Use sentinel instead of a space so .strip() doesn't cause infinite loop
        if message.lower() in ("none", "skip", "n/a", "-"):
            store.update_flow_data(uid, "notes", _SKIP_SENTINEL)
        else:
            store.update_flow_data(uid, "notes", message)
        flow_data = store.get_flow_data(uid)

    elif missing == "confirm":
        store.update_flow_data(uid, "confirm", message)
        flow_data = store.get_flow_data(uid)

    elif missing:
        store.update_flow_data(uid, missing, message)
        flow_data = store.get_flow_data(uid)

    # Check next step
    next_field = _next_missing(flow_data)

    if next_field == "confirm":
        card = smart_interview_summary(flow_data, hr_name)
        return {**state, "flow": "interview", "flow_data": flow_data,
                "reply": card, "action_taken": "interview_collecting:confirm"}

    if next_field == "interviewer":
        q = ask_question("interview", "interviewer", flow_data, state["user_name"],
                         extra_hint=f"Ask who will conduct the interview. They can type 'me' to use {hr_name}.")
        return {
            **state, "flow": "interview", "flow_data": flow_data,
            "reply": q, "action_taken": "interview_collecting:interviewer",
        }

    if next_field:
        q = ask_question("interview", next_field, flow_data, state["user_name"])
        return {
            **state, "flow": "interview", "flow_data": flow_data,
            "reply": q, "action_taken": f"interview_collecting:{next_field}",
        }

    # All done — ready to submit
    return {**state, "flow": "interview", "flow_data": flow_data, "reply": None}


def submit_interview_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import Interview, Reminder, User, InterviewStatus, NotificationType
    from backend.services.notification_service import create_notification
    from backend.services.email_service import send_interview_email
    from backend.utils.datetime_parser import parse_natural_datetime
    from datetime import timedelta

    uid       = state["user_id"]
    db        = state["db_session"]
    flow_data = store.get_flow_data(uid)
    confirm   = flow_data.get("confirm", "").lower()

    if confirm not in ("confirm", "yes", "ok", "y"):
        store.clear_flow_state(uid)
        return {**state, "flow": None, "reply": "Interview scheduling has been cancelled.", "action_taken": "flow_cancelled"}

    store.clear_flow_state(uid)

    candidate       = flow_data.get("candidate_choice", "Unknown")
    job_role        = flow_data.get("job_role",         "General Position")
    interviewer     = flow_data.get("interviewer",      state["user_name"])
    dt_text         = flow_data.get("datetime_text",    "")
    candidate_email = flow_data.get("candidate_email",  "").strip()

    raw_notes = flow_data.get("notes", "").strip()
    notes = "" if raw_notes in (_SKIP_SENTINEL, "none", "skip", "n/a", "-") else raw_notes

    # Parse datetime
    scheduled_dt = parse_natural_datetime(dt_text) if dt_text else None
    scheduled_at = scheduled_dt.strftime("%Y-%m-%d %H:%M") if scheduled_dt else dt_text

    interview = Interview(
        candidate_name=candidate,
        candidate_email=candidate_email,
        job_role=job_role,
        scheduled_at=scheduled_at,
        interviewer=interviewer,
        notes=notes,
        status=InterviewStatus.scheduled,
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)

    # Create 1-hour-before reminder
    if scheduled_dt:
        remind_at = scheduled_dt - timedelta(hours=1)
        reminder  = Reminder(
            user_id=uid,
            task=f"Interview with {candidate} ({job_role})",
            deadline=scheduled_dt,
            remind_at=remind_at,
            status="pending",
        )
        db.add(reminder)
        db.commit()

    # Notify all HR users in-app
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title="Interview Scheduled",
            message=f"Interview for {candidate} ({job_role}) on {scheduled_at} with {interviewer}.",
            ntype=NotificationType.interview,
        )

    # Send confirmation email to candidate
    email_status = ""
    if candidate_email:
        try:
            send_interview_email(
                to_email=candidate_email,
                candidate_name=candidate,
                job_role=job_role,
                scheduled_at=scheduled_at,
                interviewer=interviewer,
                instructions=notes,
            )
            email_status = f"\n📧 **Invitation email sent** to `{candidate_email}`."
        except Exception as e:
            email_status = f"\n⚠️ Could not send email to `{candidate_email}`: {e}"
    else:
        email_status = "\n⚠️ No candidate email provided — invitation email was not sent."

    return {
        **state,
        "flow": None,
        "reply": (
            f"✅ **Interview Successfully Scheduled!**\n\n"
            f"**Candidate:** {candidate}\n"
            f"**Email:** {candidate_email or 'N/A'}\n"
            f"**Role:** {job_role}\n"
            f"**Date/Time:** {scheduled_at}\n"
            f"**Interviewer:** {interviewer}\n"
            f"**Notes:** {notes or 'None'}\n"
            f"{email_status}\n\n"
            "HR team has been notified."
        ),
        "action_taken": f"interview_scheduled:id={interview.id}",
    }


def _route_after_collect(state: HRAgentState) -> str:
    if state.get("reply"):
        return END
    return "submit_interview"


def _entry_route(state: HRAgentState) -> str:
    return "collect_interview_info" if store.has_active_flow(state["user_id"]) else "fetch_candidates"


def build_interview_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("fetch_candidates",       fetch_candidates_node)
    builder.add_node("collect_interview_info", collect_interview_info_node)
    builder.add_node("submit_interview",        submit_interview_node)

    builder.set_conditional_entry_point(
        _entry_route,
        {"fetch_candidates": "fetch_candidates", "collect_interview_info": "collect_interview_info"},
    )
    # fetch_candidates shows the list and STOPS — waits for the user's pick on the next turn
    builder.add_edge("fetch_candidates", END)
    builder.add_conditional_edges(
        "collect_interview_info", _route_after_collect,
        {"submit_interview": "submit_interview", END: END},
    )
    builder.add_edge("submit_interview", END)
    return builder.compile()


interview_graph = build_interview_graph()
