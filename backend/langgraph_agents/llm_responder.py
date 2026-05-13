"""
backend/langgraph_agents/llm_responder.py

Centralised Groq LLM helper for generating all chatbot responses.
Used by every sub-graph to replace hardcoded strings with
context-aware, conversational, system-prompt-driven messages.

Public API:
    ask_question(flow, field, context, user_name)  -> str
    generate_reply(system_prompt, user_msg, context) -> str
    smart_cancel_reply(flow, user_name)             -> str
    smart_greeting(user_name, user_role, mode)      -> str
    smart_fallback(user_msg, user_name)             -> str
"""
from __future__ import annotations

import os
from typing import Optional
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(), override=True)

# ── HR Assistant persona (system prompt used in every call) ───────────────────
_BASE_SYSTEM_PROMPT = """You are HireAI Assistant — a smart, warm, and professional HR chatbot
for HireAI Corp. You assist employees and HR managers with leave applications,
complaints, interview scheduling, reminders, policy queries, and more.

Tone: Friendly, concise, empathetic. Use markdown bold for key terms.
Never be robotic or give generic template replies. Personalise every response.
Always stay on topic and never hallucinate information.
Keep responses under 4 sentences unless listing items."""


# ── Internal Groq caller ──────────────────────────────────────────────────────

def _call_groq(system: str, user: str, max_tokens: int = 200, temperature: float = 0.7) -> str:
    """Call Groq and return the assistant's reply. Falls back to `user` on failure."""
    try:
        import httpx
        from groq import Groq
        load_dotenv(find_dotenv(), override=True)
        client = Groq(api_key=os.getenv("GROQ_API_KEY"), http_client=httpx.Client())
        model  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        resp   = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"[LLMResponder] Groq call failed: {e}")
        return ""   # caller supplies fallback


# ── Public helpers ────────────────────────────────────────────────────────────

def ask_question(
    flow:      str,
    field:     str,
    context:   dict,
    user_name: str,
    extra_hint: str = "",
) -> str:
    """
    Generate a smart, context-aware question asking for `field`
    within the given `flow` (leave / interview / complaint / reminder).

    `context` = whatever has been collected so far (flow_data dict).
    """
    collected = {k: v for k, v in context.items() if v and v != "__skipped__"}
    collected_str = ", ".join(f"{k}={v}" for k, v in collected.items()) or "nothing yet"

    FIELD_HINTS = {
        # Leave
        "leave_type":  "Ask which type of leave they need: sick, casual, or annual.",
        "start_date":  "Ask for the leave start date. Hint: YYYY-MM-DD format.",
        "end_date":    "Ask for the leave end date. Hint: YYYY-MM-DD format.",
        "reason":      "Ask for the reason for leave (medical, vacation, personal, etc.).",
        # Interview
        "candidate_choice": "Ask which candidate they want to interview. They should pick from the list above or type a name.",
        "job_role":    "Ask what job role / position the interview is for.",
        "interviewer": "Ask who will conduct the interview. They can type 'me' to use their own name.",
        "datetime_text": "Ask for the preferred interview date and time. Natural language like 'tomorrow at 2 PM' is fine.",
        "candidate_email": "Ask for the candidate's email address so a confirmation email can be sent.",
        "notes":       "Ask if there are any notes or agenda items for the interview. They can type 'none' to skip.",
        # Reminder
        "task":        "Ask for the task or reminder title.",
        "remind_at_text": "Ask when they want to be reminded. Natural language like 'tomorrow at 9 AM' is fine.",
    }

    hint = extra_hint or FIELD_HINTS.get(field, f"Ask for their {field.replace('_', ' ')}.")

    system = _BASE_SYSTEM_PROMPT + f"\n\nYou are currently helping {user_name} with a **{flow}** request."
    user_msg = (
        f"The user ({user_name}) is filling out a {flow} form.\n"
        f"So far collected: {collected_str}.\n"
        f"Next field needed: **{field}**.\n"
        f"Instruction: {hint}\n\n"
        "Generate ONE short, natural, friendly question to ask for this field. "
        "Use markdown bold for the key term. Do NOT include any preamble — respond with ONLY the question."
    )

    result = _call_groq(system, user_msg, max_tokens=120, temperature=0.75)
    if result:
        return result

    # Fallback map
    fallbacks = {
        "leave_type":       f"What **type of leave** do you need, {user_name}? (sick, casual, or annual)",
        "start_date":       "When does your leave **start**? _(YYYY-MM-DD)_",
        "end_date":         "And when does it **end**? _(YYYY-MM-DD)_",
        "reason":           "What's the **reason** for your leave?",
        "job_role":         "What **job role** is this interview for?",
        "interviewer":      "Who will **conduct the interview**? _(Type 'me' to use your name)_",
        "datetime_text":    "📅 When should the interview be scheduled? _(e.g. tomorrow at 10 AM)_",
        "candidate_email":  "📧 What is the **candidate's email address**?",
        "notes":            "Any **notes** for the interviewer? _(Type 'none' to skip)_",
        "task":             "What is the **title** of the task you'd like a reminder for?",
        "remind_at_text":   "⏰ When would you like to be **reminded**? _(e.g. tomorrow at 9 AM)_",
    }
    return fallbacks.get(field, f"Please provide your **{field.replace('_', ' ')}**.")


def smart_greeting(user_name: str, user_role: str, mode: str) -> str:
    """Generate a smart, personalised greeting based on user context."""
    system = _BASE_SYSTEM_PROMPT
    time_hint = _time_of_day_hint()
    user_msg = (
        f"A user just opened the chat. Their name is {user_name}, role is {user_role}, "
        f"and they're in {'Agent Mode (can take actions)' if mode == 'agent' else 'Chatbot Mode (policy Q&A)'}. "
        f"It is currently {time_hint}.\n\n"
        "Write a SHORT (1-2 sentence), warm, personalised greeting. "
        "Mention their name and what they can do in their current mode. "
        "Do NOT list all features — just one warm sentence + one helpful hint. "
        "Respond with ONLY the greeting text."
    )
    result = _call_groq(system, user_msg, max_tokens=100)
    return result or f"👋 Hi {user_name}! How can I help you today?"


def smart_fallback(user_msg: str, user_name: str) -> str:
    """Generate a smart response when intent is unrecognised."""
    system = _BASE_SYSTEM_PROMPT
    user_prompt = (
        f"The user ({user_name}) said: \"{user_msg}\"\n\n"
        "This message didn't match any known HR intent (leave, complaint, interview, etc.). "
        "Respond helpfully — acknowledge what they said, politely explain what you can help with, "
        "and suggest 2-3 things they can try. Keep it under 3 sentences. "
        "Respond with ONLY the reply text."
    )
    result = _call_groq(system, user_prompt, max_tokens=150)
    return result or (
        f"I'm not sure how to help with that, {user_name}. "
        "I can assist with **leave applications**, **complaints**, **interview scheduling**, "
        "**HR policy questions**, and more. Try switching to **Agent Mode** for actions!"
    )


def smart_cancel_reply(flow: str, user_name: str) -> str:
    """Generate a warm cancellation message."""
    system = _BASE_SYSTEM_PROMPT
    user_prompt = (
        f"The user ({user_name}) cancelled a {flow} request mid-way through the form. "
        "Write a short, friendly acknowledgement — no problem, cancelled, they can restart anytime. "
        "1 sentence max. Respond with ONLY the reply."
    )
    result = _call_groq(system, user_prompt, max_tokens=60)
    return result or f"No problem, {user_name}! Your {flow} request has been cancelled. Feel free to start again anytime."


def smart_interview_opener(user_name: str, candidates: list) -> str:
    """Generate the opening message for the interview scheduling flow."""
    system = _BASE_SYSTEM_PROMPT
    cand_count = len(candidates)
    user_prompt = (
        f"An HR manager named {user_name} wants to schedule an interview. "
        f"There {'are' if cand_count != 1 else 'is'} {cand_count} candidate(s) in the database. "
        "Write a warm 1-sentence opener telling them to pick a candidate from the list below, "
        "or type the name manually if not listed. "
        "Respond with ONLY that sentence."
    )
    result = _call_groq(system, user_prompt, max_tokens=80)
    return result or f"Great! Let's schedule an interview, {user_name}. Please select a candidate from the list or type their name:"


def smart_interview_summary(flow_data: dict, hr_name: str) -> str:
    """Generate a smart confirmation card for interview scheduling."""
    candidate = flow_data.get("candidate_choice", "Unknown")
    job_role  = flow_data.get("job_role", "N/A")
    dt_text   = flow_data.get("datetime_text", "TBD")
    interviewer = flow_data.get("interviewer", hr_name)
    email     = flow_data.get("candidate_email", "N/A")
    raw_notes = flow_data.get("notes", "")
    notes     = "None" if raw_notes in ("__skipped__", "none", "skip", "") else raw_notes

    system = _BASE_SYSTEM_PROMPT
    user_prompt = (
        f"HR manager {hr_name} has filled in all interview details:\n"
        f"Candidate: {candidate}, Email: {email}, Role: {job_role}, "
        f"Date/Time: {dt_text}, Interviewer: {interviewer}, Notes: {notes}\n\n"
        "Generate a concise confirmation card in markdown. "
        "Show all the details clearly using bullet points, then ask them to type **confirm** to proceed or **cancel** to abort. "
        "Start with a summary header emoji. Respond with ONLY the card."
    )
    result = _call_groq(system, user_prompt, max_tokens=250, temperature=0.5)
    if result:
        return result

    # Structured fallback
    return (
        f"📋 **Interview Summary — Please Confirm**\n\n"
        f"• **Candidate:** {candidate}\n"
        f"• **Email:** {email}\n"
        f"• **Job Role:** {job_role}\n"
        f"• **Date/Time:** {dt_text}\n"
        f"• **Interviewer:** {interviewer}\n"
        f"• **Notes:** {notes}\n\n"
        "Type **confirm** to schedule (invitation email will be sent), or **cancel** to abort."
    )


def smart_complaint_opener(user_name: str) -> str:
    """Generate the opening message for the complaint filing flow."""
    system = _BASE_SYSTEM_PROMPT
    user_prompt = (
        f"An employee named {user_name} wants to file a complaint. "
        "Write a short (2-3 sentence), empathetic opening that:\n"
        "1. Acknowledges their concern warmly.\n"
        "2. Assures them it's confidential.\n"
        "3. Asks them to describe what happened, when, and who was involved.\n"
        "Respond with ONLY the message."
    )
    result = _call_groq(system, user_prompt, max_tokens=150)
    return result or (
        f"I understand, {user_name}. I'm here to help. 🤝\n\n"
        "Please **describe your concern** in detail — what happened, when it occurred, and who was involved.\n\n"
        "_Everything you share is confidential and will be reviewed by HR promptly._"
    )


def smart_complaint_followup(user_name: str) -> str:
    """Ask for more detail when complaint description is too brief."""
    system = _BASE_SYSTEM_PROMPT
    user_prompt = (
        f"Employee {user_name} gave a very brief complaint description. "
        "Politely ask them to provide more detail — what happened, when, and who was involved. "
        "Be empathetic. 2 sentences max. Respond with ONLY the reply."
    )
    result = _call_groq(system, user_prompt, max_tokens=100)
    return result or (
        "Could you share a bit more detail? For example: **what** happened, **when**, and **who** was involved. "
        "This helps HR investigate and resolve your concern faster."
    )


# ── Private helpers ───────────────────────────────────────────────────────────

def _time_of_day_hint() -> str:
    from datetime import datetime
    hour = datetime.now().hour
    if hour < 12:  return "morning"
    if hour < 17:  return "afternoon"
    return "evening"
