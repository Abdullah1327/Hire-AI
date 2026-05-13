"""
agents/orchestrator.py
Intent classification + agent dispatch — WITHOUT LangGraph graph overhead.
Uses direct Groq calls for classification then routes to specialist agents.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/supervisor.py
    All active chat traffic now flows through the LangGraph master graph.
    This file is kept for reference only and is no longer called at runtime.
"""
import os
import json
from dotenv import load_dotenv, find_dotenv
from groq import Groq
from sqlalchemy.orm import Session
from backend.models.models import User

# Load environment fresh from root .env
load_dotenv(find_dotenv(), override=True)


def _get_groq_client():
    """Always read the API key fresh from .env to avoid stale cached keys."""
    load_dotenv(find_dotenv(), override=True)
    api_key = os.getenv("GROQ_API_KEY")
    model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    import httpx
    if not api_key:
        raise ValueError("GROQ_API_KEY is not set in .env")
    return Groq(api_key=api_key, http_client=httpx.Client()), model


# ── Intent Classification ─────────────────────────────────────────

def classify_intent(message: str, user_role: str) -> dict:
    """Ask Groq to classify the user's intent and extract structured data."""

    system_prompt = f"""You are an HR AI assistant intent classifier.
The user is a '{user_role}'. Classify their message into one of these intents:
- apply_leave
- mark_attendance
- raise_complaint
- schedule_interview  (HR only - extract candidate_name, scheduled_at, interviewer, notes)
- list_candidates      (HR only - when user wants to see applicants/CVs)
- rank_cvs            (HR only)
- send_notification   (HR only)
- approve_leave       (HR only - requires leave_id)
- generate_offer      (HR only - requires candidate details)
- query_personal_info (employee asking about their own leave balance, attendance, employee ID, profile)
- unknown

Also extract any relevant parameters. Respond ONLY in valid JSON:
{{
  "intent": "<intent>",
  "data": {{
    "leave_type": "",
    "start_date": "",
    "end_date": "",
    "reason": "",
    "description": "",
    "candidate_name": "",
    "candidate_email": "",
    "job_role": "",
    "scheduled_at": "",
    "interviewer": "",
    "leave_id": "",
    "salary": "",
    "status": "approved or rejected"
  }}
}}"""

    try:
        client, model = _get_groq_client()
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": message},
            ],
            temperature=0.1,
            max_tokens=400,
        )
        raw = resp.choices[0].message.content.strip()
        # Strip markdown code fences if present
        if "```" in raw:
            raw = raw.split("```")[1]
            raw = raw.replace("json", "").strip()
        parsed = json.loads(raw)
        return {
            "intent":      parsed.get("intent", "unknown"),
            "intent_data": parsed.get("data", {})
        }
    except json.JSONDecodeError:
        return {"intent": "unknown", "intent_data": {}}
    except Exception as e:
        print(f"[Orchestrator] classify_intent error: {e}")
        return {"intent": "unknown", "intent_data": {}}


# ── Public Entry Point ────────────────────────────────────────────

def run_agent(message: str, user: User, db: Session) -> dict:
    """
    Classify intent then dispatch to the appropriate specialist agent.
    Returns a dict with 'reply' and 'action_taken'.
    """
    classification = classify_intent(message, user.role.value)
    intent      = classification["intent"]
    intent_data = classification["intent_data"]
    intent_data["message"] = message  # pass raw message for agents that need it

    agent_map = {
        "apply_leave":        ("backend.agents.leave_agent",        {"action": "apply_leave", **intent_data}),
        "mark_attendance":    ("backend.agents.attendance_agent",    {"action": "mark_attendance", **intent_data}),
        "raise_complaint":    ("backend.agents.complaint_agent",     intent_data),
        "schedule_interview": ("backend.agents.interview_agent",     intent_data),
        "rank_cvs":           ("backend.agents.cv_analysis_agent",   intent_data),
        "send_notification":  ("backend.agents.notification_agent",  intent_data),
        "generate_offer":     ("backend.agents.offer_letter_agent",  intent_data),
        "approve_leave":      ("backend.agents.leave_agent",        {"action": "approve_leave", **intent_data}),
        "list_candidates":    ("backend.agents.candidate_agent",    intent_data),
        "query_personal_info": ("backend.agents.hr_info_agent",     intent_data),
    }

    if intent in agent_map:
        try:
            import importlib
            module_path, agent_data = agent_map[intent]
            mod = importlib.import_module(module_path)
            return mod.run(agent_data, user, db)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {
                "reply": f"⚠️ I understood you want to **{intent.replace('_', ' ')}**, "
                         f"but encountered an error: {str(e)}",
                "action_taken": "error"
            }

    return {
        "reply": (
            "I understand you need help! Here's what I can do:\n\n"
            "**As HR:**\n"
            "• Schedule an interview\n"
            "• Rank CVs\n"
            "• Send a notification\n"
            "• Generate an offer letter\n"
            "• Approve/Reject leave requests"
        ),
        "action_taken": "fallback",
    }
