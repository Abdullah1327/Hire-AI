"""
backend/langgraph_agents/graphs/reminder_graph.py

LangGraph sub-graph for the Reminder / Task flow (HR only).

Migrates:
  - conversation_manager.py  (reminder flow: task → remind_at_text → submit)
  - The _submit_reminder() logic that creates a Reminder DB record

Graph:
  start_reminder_flow  →  collect_reminder_info  →  [all collected?]
                                                          │
                                                    submit_reminder  →  END

Logic is identical to conversation_manager._submit_reminder().
No business logic changes — only rewired as a LangGraph StateGraph.
"""
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents import conversation_store as store

# ── Field definitions ─────────────────────────────────────────────────────────
_STEPS = ["task", "remind_at_text"]


def _next_missing(flow_data: dict) -> str | None:
    for key in _STEPS:
        if not str(flow_data.get(key, "")).strip():
            return key
    return None


# ── Nodes ─────────────────────────────────────────────────────────────────────

def start_reminder_flow_node(state: HRAgentState) -> HRAgentState:
    """Initialise the reminder flow and ask for the task title."""
    uid = state["user_id"]
    store.set_flow_state(uid, {
        "flow":       "reminder",
        "flow_data":  {},
        "flow_flags": {},
    })

    reply = (
        "I'd be happy to set a reminder for you! 🔔\n\n"
        "What is the **title of your task**?"
    )
    return {
        **state,
        "flow":         "reminder",
        "flow_data":    {},
        "reply":        reply,
        "action_taken": "reminder_collecting:task",
    }


def collect_reminder_info_node(state: HRAgentState) -> HRAgentState:
    """Store the user's answer and ask the next question (LLM-generated)."""
    uid     = state["user_id"]
    message = state["message"].strip()

    # Handle cancellation
    if message.lower() in ("cancel", "stop", "abort", "quit", "exit"):
        store.clear_flow_state(uid)
        return {
            **state,
            "flow":  None,
            "reply": "No problem! Your reminder has been cancelled. Feel free to set one anytime.",
            "action_taken": "flow_cancelled",
        }

    flow_data = store.get_flow_data(uid)

    # Store current answer into the next missing field
    missing = _next_missing(flow_data)
    if missing:
        store.update_flow_data(uid, missing, message)
        flow_data = store.get_flow_data(uid)

    # Check next missing field
    next_field = _next_missing(flow_data)

    if next_field == "remind_at_text":
        question = _generate_time_question(state["user_name"], flow_data.get("task", ""))
        return {
            **state,
            "flow":         "reminder",
            "flow_data":    flow_data,
            "reply":        question,
            "action_taken": "reminder_collecting:remind_at_text",
        }

    if next_field:
        return {
            **state,
            "flow":         "reminder",
            "flow_data":    flow_data,
            "reply":        f"Please provide your **{next_field.replace('_', ' ')}**.",
            "action_taken": f"reminder_collecting:{next_field}",
        }

    # All fields collected — ready to submit
    return {**state, "flow": "reminder", "flow_data": flow_data, "reply": None}


def _generate_time_question(user_name: str, task: str) -> str:
    """
    Use Groq to generate a natural follow-up question asking for the reminder time.
    Falls back to a fixed string if the LLM call fails.
    """
    import os, httpx
    from groq import Groq
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(), override=True)

    prompt = (
        f"You are a friendly HR assistant helping {user_name} set a reminder for: '{task}'.\n"
        "Ask them in one short, warm sentence when they'd like to be reminded — \n"
        "give examples like 'at 5 PM today', 'tomorrow at 10 AM', 'next Monday at 3 PM'.\n"
        "Also mention that you'll start alerting them 1 hour before and repeat every 15 minutes.\n"
        "Respond with ONLY the question, no extra text."
    )
    try:
        client = Groq(api_key=os.getenv("GROQ_API_KEY"), http_client=httpx.Client())
        model  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        resp   = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=100,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[ReminderGraph] LLM question generation failed: {e}")
        return (
            "At what **time** should I remind you?\n"
            "_e.g. 'at 5 PM today', 'tomorrow at 10 AM', 'next Monday at 3 PM'_\n\n"
            "_I'll start alerting you **1 hour before** and repeat every **15 minutes** until you're done._"
        )


def submit_reminder_node(state: HRAgentState) -> HRAgentState:
    """
    Parse the natural-language datetime and create a Reminder DB record.
    Logic mirrors conversation_manager._submit_reminder() exactly.
    """
    from datetime import datetime, timedelta
    from backend.models.models import Reminder
    from backend.utils.datetime_parser import parse_natural_datetime

    uid       = state["user_id"]
    db        = state["db_session"]
    flow_data = store.get_flow_data(uid)
    store.clear_flow_state(uid)

    task_desc      = flow_data.get("task", "")
    remind_at_text = flow_data.get("remind_at_text", "")

    # Parse natural-language datetime (shared utility — no logic change)
    deadline_dt = parse_natural_datetime(remind_at_text)

    if not deadline_dt:
        return {
            **state,
            "flow": None,
            "reply": (
                "I'm sorry, I couldn't understand that time. "
                "Could you please try again? Examples: **'at 5 PM today'**, **'tomorrow at 10 AM'**"
            ),
            "action_taken": "error_extraction",
        }

    # remind_at = 1 hour before the deadline (first trigger)
    remind_at_dt = deadline_dt - timedelta(hours=1)

    # Guard: if deadline is within the next 60 min, start reminding immediately
    now = datetime.now()
    if remind_at_dt <= now:
        remind_at_dt = now

    # Save Reminder to DB
    reminder = Reminder(
        user_id=uid,
        task=task_desc,
        deadline=deadline_dt,
        remind_at=remind_at_dt,
        status="pending",
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    deadline_display  = deadline_dt.strftime("%B %d, %Y at %I:%M %p")
    remind_at_display = remind_at_dt.strftime("%I:%M %p")

    return {
        **state,
        "flow": None,
        "reply": (
            f"✅ **Your reminder has been scheduled successfully**\n\n"
            f"**Task:** {task_desc}\n"
            f"**Deadline:** {deadline_display}\n\n"
            f"⏰ I'll start alerting you at **{remind_at_display}** (1 hour before) "
            f"and remind you every **15 minutes** until you mark it as **Done**."
        ),
        "action_taken": f"reminder_created:id={reminder.id}",
    }


# ── Routing ───────────────────────────────────────────────────────────────────

def _route_after_collect(state: HRAgentState) -> str:
    """After collecting, decide: ask more questions or submit."""
    if state.get("reply"):   # still mid-flow or cancelled
        return END
    return "submit_reminder"


def _entry_route(state: HRAgentState) -> str:
    return "collect_reminder_info" if store.has_active_flow(state["user_id"]) else "start_reminder_flow"


# ── Build & compile ───────────────────────────────────────────────────────────

def build_reminder_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("start_reminder_flow",   start_reminder_flow_node)
    builder.add_node("collect_reminder_info", collect_reminder_info_node)
    builder.add_node("submit_reminder",       submit_reminder_node)

    builder.set_conditional_entry_point(
        _entry_route,
        {
            "start_reminder_flow":   "start_reminder_flow",
            "collect_reminder_info": "collect_reminder_info",
        },
    )
    builder.add_edge("start_reminder_flow", END)
    builder.add_conditional_edges(
        "collect_reminder_info",
        _route_after_collect,
        {"submit_reminder": "submit_reminder", END: END},
    )
    builder.add_edge("submit_reminder", END)

    return builder.compile()


reminder_graph = build_reminder_graph()
