"""
backend/langgraph_agents/supervisor.py

Master LangGraph supervisor graph for the HR multi-agent system.

Replaces:
  - backend/agents/orchestrator.py   (intent classification + dispatch)
  - backend/agents/conversation_manager.py  (trigger detection + flow routing)

Priority order (mirrors the original chat.py logic):
  1. check_active_flow  → if a multi-turn flow is active, route directly to its graph
  2. detect_trigger     → keyword-based flow detection (leave / complaint / interview / reminder)
  3. classify_intent    → Groq LLM classification for agent-mode single-shot actions
  4. route_by_mode      → chatbot mode → RAG retrieval | unknown → fallback

Routing map (conditional_edge from classify_intent):
  apply_leave        → leave_graph
  approve_leave      → leave_graph
  raise_complaint    → complaint_graph
  schedule_interview → interview_graph
  mark_attendance    → attendance_graph
  query_personal_info→ hr_info_graph
  rank_cvs           → cv_analysis_graph
  list_candidates    → candidate_graph
  send_notification  → notification_graph
  generate_offer     → offer_letter_graph
  chatbot_rag        → retrieval_graph   (chatbot mode, no matching action)
  unknown            → fallback_node
"""

import os
import json

from dotenv import load_dotenv, find_dotenv
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents import conversation_store as store

load_dotenv(find_dotenv(), override=True)

# ── Trigger keywords (mirrors conversation_manager.py) ────────────────────────

_COMPLAINT_TRIGGERS = [
    "complaint", "complain", "raise a complaint", "lodge a complaint",
    "report an issue", "report issue", "grievance", "i have an issue",
    "facing an issue", "want to complain", "file a complaint",
    "i want to complain", "need to complain", "have a problem",
]

_LEAVE_TRIGGERS = [
    "apply for leave", "apply leave", "leave application", "leave request",
    "want to take leave", "going on leave", "i need leave", "request leave",
    "want leave", "submit leave", "take a leave", "take leave",
    "i want leave", "i want to apply", "need a leave",
]

_INTERVIEW_TRIGGERS = [
    "schedule interview", "book interview", "schedule an interview",
    "arrange interview", "set up interview", "interview candidate",
    "plan interview", "fix interview", "setup interview",
    "i want to schedule an interview", "schedule a meeting with candidate",
    "want to interview", "conduct interview",
]

_REMINDER_TRIGGERS = [
    "remind me to", "remind me", "set reminder", "set a reminder",
    "create reminder", "add reminder", "set a task", "create task",
    "new task", "add task", "i have a deadline", "deadline",
]

_PERSONAL_KEYWORDS = [
    "my leave balance", "leave balance", "leaves remaining", "how many leave",
    "leaves do i have", "leave left", "my attendance", "attendance this month",
    "how many days present", "my employee id", "employee id", "emp id",
    "what is my id", "my profile", "my department", "who am i",
]


# ── Groq helper ───────────────────────────────────────────────────────────────

def _get_groq_client():
    load_dotenv(find_dotenv(), override=True)
    import httpx
    from groq import Groq
    api_key = os.getenv("GROQ_API_KEY")
    model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    if not api_key:
        raise ValueError("GROQ_API_KEY is not set in .env")
    return Groq(api_key=api_key, http_client=httpx.Client()), model


# ── Node 1: Check for active multi-turn flow ──────────────────────────────────

def check_active_flow_node(state: HRAgentState) -> HRAgentState:
    """
    If the user is mid-way through a flow (leave / complaint / interview),
    tag the state so the router sends them back to the correct sub-graph.
    """
    uid = state["user_id"]
    if store.has_active_flow(uid):
        flow_name = store.get_flow_name(uid)
        return {**state, "intent": f"resume_{flow_name}"}
    return {**state, "intent": None}


# ── Node 2: Detect keyword triggers ──────────────────────────────────────────

def detect_trigger_node(state: HRAgentState) -> HRAgentState:
    """
    Keyword-based trigger detection for chatbot-mode multi-turn flows.
    Only runs when no active flow exists.
    """
    msg  = state["message"].lower().strip()
    role = state["user_role"]

    # Interview (HR only)
    for kw in _INTERVIEW_TRIGGERS:
        if kw in msg:
            if role != "hr":
                return {
                    **state,
                    "intent": "restricted",
                    "reply":  "Only **HR administrators** can schedule interviews through the chatbot.",
                    "action_taken": "restriction_applied",
                }
            return {**state, "intent": "trigger_interview"}

    # Reminder (HR only)
    for kw in _REMINDER_TRIGGERS:
        if kw in msg:
            if role != "hr":
                return {
                    **state,
                    "intent": "restricted",
                    "reply":  "Only **HR administrators** can set task reminders through the chatbot.",
                    "action_taken": "restriction_applied",
                }
            return {**state, "intent": "trigger_reminder"}

    # Complaint (employee only in chatbot mode)
    for kw in _COMPLAINT_TRIGGERS:
        if kw in msg:
            return {**state, "intent": "trigger_complaint"}

    # Leave
    for kw in _LEAVE_TRIGGERS:
        if kw in msg:
            return {**state, "intent": "trigger_leave"}

    # Personal HR queries
    if any(kw in msg for kw in _PERSONAL_KEYWORDS):
        return {**state, "intent": "query_personal_info"}

    # Greetings
    _GREETINGS = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]
    if any(msg == g or msg.startswith(g + " ") for g in _GREETINGS):
        from backend.langgraph_agents.llm_responder import smart_greeting
        reply = smart_greeting(state["user_name"], role, state.get("mode", "chatbot"))
        return {**state, "intent": "greeting", "reply": reply}

    return {**state, "intent": None}   # no keyword match → classify with Groq


# ── Node 3: LLM intent classification ────────────────────────────────────────

def classify_intent_node(state: HRAgentState) -> HRAgentState:
    """
    Call Groq to classify the user's intent and extract structured data.
    Mirrors orchestrator.classify_intent() exactly.
    """
    message   = state["message"]
    user_role = state["user_role"]

    system_prompt = f"""You are an HR AI assistant intent classifier.
The user is a '{user_role}'. Classify their message into one of these intents:
- apply_leave
- mark_attendance
- raise_complaint
- schedule_interview  (HR only)
- list_candidates     (HR only)
- rank_cvs            (HR only)
- send_notification   (HR only)
- approve_leave       (HR only)
- generate_offer      (HR only)
- query_personal_info
- unknown

Extract relevant parameters. Respond ONLY in valid JSON:
{{
  "intent": "<intent>",
  "data": {{
    "leave_type": "", "start_date": "", "end_date": "", "reason": "",
    "description": "", "candidate_name": "", "candidate_email": "",
    "job_role": "", "scheduled_at": "", "interviewer": "",
    "leave_id": "", "salary": "", "status": "approved or rejected"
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
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        parsed = json.loads(raw)
        intent_data = parsed.get("data", {})
        intent_data["message"] = message
        return {
            **state,
            "intent":      parsed.get("intent", "unknown"),
            "intent_data": intent_data,
        }
    except json.JSONDecodeError:
        return {**state, "intent": "unknown", "intent_data": {"message": message}}
    except Exception as e:
        print(f"[Supervisor] classify_intent error: {e}")
        return {**state, "intent": "unknown", "intent_data": {"message": message}}


# ── Node 4: Fallback ──────────────────────────────────────────────────────────

def fallback_node(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.llm_responder import smart_fallback
    reply = smart_fallback(state["message"], state["user_name"])
    return {**state, "reply": reply, "action_taken": "fallback"}


# ── Sub-graph invoker nodes ───────────────────────────────────────────────────
# Each wraps the compiled sub-graph so it becomes a node in the master graph.

def _invoke_leave(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.leave_graph import leave_graph
    return leave_graph.invoke(state)

def _invoke_complaint(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.complaint_graph import complaint_graph
    return complaint_graph.invoke(state)

def _invoke_interview(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.interview_graph import interview_graph
    return interview_graph.invoke(state)

def _invoke_attendance(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.attendance_graph import attendance_graph
    return attendance_graph.invoke(state)

def _invoke_hr_info(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.hr_info_graph import hr_info_graph
    return hr_info_graph.invoke(state)

def _invoke_cv_analysis(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.cv_analysis_graph import cv_analysis_graph
    return cv_analysis_graph.invoke(state)

def _invoke_candidate(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.candidate_graph import candidate_graph
    return candidate_graph.invoke(state)

def _invoke_notification(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.notification_graph import notification_graph
    return notification_graph.invoke(state)

def _invoke_offer_letter(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.offer_letter_graph import offer_letter_graph
    return offer_letter_graph.invoke(state)

def _invoke_reminder(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.graphs.reminder_graph import reminder_graph
    return reminder_graph.invoke(state)

def _invoke_rag_retrieval(state: HRAgentState) -> HRAgentState:
    from backend.langgraph_agents.rag.retrieval_graph import retrieve_and_answer
    result = retrieve_and_answer(state["message"])
    return {**state, "reply": result["answer"], "sources": result["sources"], "action_taken": None}


# ── Master routing logic ──────────────────────────────────────────────────────

def _route_after_active_flow_check(state: HRAgentState) -> str:
    intent = state.get("intent") or ""
    if intent == "resume_leave":       return "leave_agent"
    if intent == "resume_complaint":   return "complaint_agent"
    if intent == "resume_interview":   return "interview_agent"
    if intent == "resume_reminder":    return "reminder_agent"
    return "detect_trigger"   # no active flow → continue to trigger detection


def _route_after_trigger(state: HRAgentState) -> str:
    intent = state.get("intent") or ""
    mode   = state.get("mode", "chatbot")

    if intent == "greeting":          return END
    if intent == "restricted":        return "fallback"
    if intent == "trigger_leave":     return "leave_agent"
    if intent == "trigger_complaint": return "complaint_agent"
    if intent == "trigger_interview": return "interview_agent"
    if intent == "trigger_reminder":  return "reminder_agent"
    if intent == "query_personal_info": return "hr_info_agent"
    # No keyword match
    if mode == "agent":               return "classify_intent"
    # Chatbot mode with no keyword → RAG
    return "rag_retrieval"


def _route_after_classify(state: HRAgentState) -> str:
    intent = state.get("intent", "unknown")
    return {
        "apply_leave":         "leave_agent",
        "approve_leave":       "leave_agent",
        "raise_complaint":     "complaint_agent",
        "schedule_interview":  "interview_agent",
        "mark_attendance":     "attendance_agent",
        "query_personal_info": "hr_info_agent",
        "rank_cvs":            "cv_analysis_agent",
        "list_candidates":     "candidate_agent",
        "send_notification":   "notification_agent",
        "generate_offer":      "offer_letter_agent",
    }.get(intent, "fallback")


# ── Build & compile master graph ──────────────────────────────────────────────

def build_hr_graph():
    builder = StateGraph(HRAgentState)

    # ── Control nodes
    builder.add_node("check_active_flow", check_active_flow_node)
    builder.add_node("detect_trigger",    detect_trigger_node)
    builder.add_node("classify_intent",   classify_intent_node)
    builder.add_node("fallback",          fallback_node)

    # ── Sub-graph nodes
    builder.add_node("leave_agent",        _invoke_leave)
    builder.add_node("complaint_agent",    _invoke_complaint)
    builder.add_node("interview_agent",    _invoke_interview)
    builder.add_node("attendance_agent",   _invoke_attendance)
    builder.add_node("hr_info_agent",      _invoke_hr_info)
    builder.add_node("cv_analysis_agent",  _invoke_cv_analysis)
    builder.add_node("candidate_agent",    _invoke_candidate)
    builder.add_node("notification_agent", _invoke_notification)
    builder.add_node("offer_letter_agent", _invoke_offer_letter)
    builder.add_node("reminder_agent",     _invoke_reminder)
    builder.add_node("rag_retrieval",      _invoke_rag_retrieval)

    # ── Entry
    builder.set_entry_point("check_active_flow")

    # ── Edges
    builder.add_conditional_edges(
        "check_active_flow", _route_after_active_flow_check,
        {
            "leave_agent":     "leave_agent",
            "complaint_agent": "complaint_agent",
            "interview_agent": "interview_agent",
            "reminder_agent":  "reminder_agent",
            "detect_trigger":  "detect_trigger",
        },
    )

    builder.add_conditional_edges(
        "detect_trigger", _route_after_trigger,
        {
            "leave_agent":       "leave_agent",
            "complaint_agent":   "complaint_agent",
            "interview_agent":   "interview_agent",
            "reminder_agent":    "reminder_agent",
            "hr_info_agent":     "hr_info_agent",
            "classify_intent":   "classify_intent",
            "rag_retrieval":     "rag_retrieval",
            "fallback":          "fallback",
            END:                 END,
        },
    )

    builder.add_conditional_edges(
        "classify_intent", _route_after_classify,
        {
            "leave_agent":        "leave_agent",
            "complaint_agent":    "complaint_agent",
            "interview_agent":    "interview_agent",
            "attendance_agent":   "attendance_agent",
            "hr_info_agent":      "hr_info_agent",
            "cv_analysis_agent":  "cv_analysis_agent",
            "candidate_agent":    "candidate_agent",
            "notification_agent": "notification_agent",
            "offer_letter_agent": "offer_letter_agent",
            "fallback":           "fallback",
        },
    )

    # All sub-graphs and fallback terminate
    for node in [
        "leave_agent", "complaint_agent", "interview_agent", "attendance_agent",
        "hr_info_agent", "cv_analysis_agent", "candidate_agent",
        "notification_agent", "offer_letter_agent", "reminder_agent",
        "rag_retrieval", "fallback",
    ]:
        builder.add_edge(node, END)

    return builder.compile()


# Compiled master graph — imported by chat.py
hr_graph = build_hr_graph()
