"""
agents/conversation_manager.py

Multi-turn conversation state machine for guided chatbot flows.

Flows:
  COMPLAINT:  asks name -> department -> email -> complaint description
              Then generates ticket, saves to DB, notifies HR.

  LEAVE:      asks name -> department
              -> CHECKS 2-leave/month policy immediately
              -> if exceeded: rejects and ends
              -> if ok: asks leave_type -> start_date -> end_date -> reason
              -> submits, notifies HR

  TASK:       (HR Only) asks task description -> deadline
              -> uses LLM to extract exact ISO datetime
              -> stores as proactive reminder

  INTERVIEW:  (HR Only) shows candidate list from CV DB
              -> HR picks candidate by number or name
              -> asks job_role -> interviewer -> datetime_text -> notes
              -> shows confirmation card
              -> on 'confirm': saves Interview + creates 30-min Reminder

State is stored in-memory per user_id.
"""

from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session

from backend.models.models import (
    User, Leave, Complaint, Task, UserRole, Reminder, Interview,
    LeaveStatus, ComplaintStatus, NotificationType, InterviewStatus,
)
from backend.services.notification_service import create_notification, generate_ticket_id


# --------------------------------------------------------------------------- #
# In-memory per-user state store                                               #
# --------------------------------------------------------------------------- #

_STATES: dict = {}   # { user_id: {"flow": str, "step": int, "data": dict} }


# --------------------------------------------------------------------------- #
# Trigger keywords                                                              #
# --------------------------------------------------------------------------- #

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

_REMINDER_TRIGGERS = [
    "remind me to", "remind me", "set reminder", "set a reminder",
    "create reminder", "add reminder", "don't forget",
    "set a task", "create task", "new task", "add task",
    "i have a deadline", "deadline", "notify me to",
]

_INTERVIEW_TRIGGERS = [
    "schedule interview", "book interview", "schedule an interview",
    "arrange interview", "set up interview", "interview candidate",
    "plan interview", "fix interview", "setup interview",
    "i want to schedule an interview", "schedule a meeting with candidate",
    "want to interview", "conduct interview", "have an interview",
]


# --------------------------------------------------------------------------- #
# Step definitions – kept in order                                              #
# --------------------------------------------------------------------------- #

_COMPLAINT_STEPS = ["name", "department", "email", "description"]

# Leave steps split into two phases:
#   Phase 1 (before limit check): name, department
#   Phase 2 (after limit check):  leave_type, start_date, end_date, reason
_LEAVE_PHASE1 = ["name", "department"]
_LEAVE_PHASE2 = ["leave_type", "start_date", "end_date", "reason"]
_LEAVE_STEPS  = _LEAVE_PHASE1 + _LEAVE_PHASE2

# (Removed redundant _TASK_STEPS - now handled by _REMINDER_STEPS)

_REMINDER_STEPS = ["task", "remind_at_text"]

# Interview steps (HR only):
#   candidate_choice -> job_role -> interviewer -> datetime_text -> notes -> confirm
_INTERVIEW_STEPS = ["candidate_choice", "job_role", "interviewer", "datetime_text", "notes", "confirm"]

_COMPLAINT_QUESTIONS = {
    "name":        (
        "Sure, I can help you raise a complaint with HR!\n\n"
        "Let me collect a few details first.\n\n"
        "What is your **full name**?"
    ),
    "department":  "Thank you! Which **department** do you belong to?",
    "email":       "What is your **email address**?",
    "description": (
        "Please describe your **complaint or issue** in detail.\n"
        "_The more context you provide, the faster HR can resolve it._"
    ),
}

_LEAVE_QUESTIONS = {
    "name":       (
        "Sure, I can help you apply for leave!\n\n"
        "What is your **full name**?"
    ),
    "department": "Which **department** do you belong to?",
    "leave_type": (
        "What **type of leave** do you need?\n"
        "_Please reply with: **sick**, **casual**, or **annual**_"
    ),
    "start_date": (
        "What is your leave **start date**?\n"
        "_Format: YYYY-MM-DD — e.g. 2026-04-22_"
    ),
    "end_date": (
        "What is your leave **end date**?\n"
        "_Format: YYYY-MM-DD — e.g. 2026-04-24_"
    ),
    "reason": (
        "What is the **reason** for your leave?\n"
        "_e.g. medical appointment, family event, vacation_"
    ),
}

_TASK_QUESTIONS = {
    "description": (
        "I can set that reminder for you! 📝\n\n"
        "What specifically should I **remind you about**?"
    ),
    "deadline_text": (
        "And **when** is the deadline for this task?\n"
        "_Please specify the date and time (e.g., 'at 5 PM today', 'tomorrow at 10 AM')_"
    ),
}

_REMINDER_QUESTIONS = {
    "task": (
        "I'd be happy to set a reminder for you! 🔔\n\n"
        "What is the **title of your task**?"
    ),
    "remind_at_text": (
        "At what **time** should I remind you?\n"
        "_e.g. 'at 5 PM today', 'tomorrow at 10 AM', 'next Monday at 3 PM'_\n\n"
        "_I'll start alerting you **1 hour before** and repeat every **15 minutes** until you're done._"
    ),
}

# Interview questions are partly dynamic (candidate list generated at runtime)
_INTERVIEW_QUESTIONS = {
    "candidate_choice": None,   # Built dynamically with live candidate list
    "job_role": (
        "What **job role** is this interview for?\n"
        "_e.g. Frontend Developer, Data Engineer, Product Manager_"
    ),
    "interviewer": (
        "Who will **conduct the interview**?\n"
        "_Type a name, or press Enter / type 'me' to use your own name._"
    ),
    "datetime_text": (
        "📅 When should the interview be scheduled?\n\n"
        "_You can use natural language, e.g.:_\n"
        "• `tomorrow at 10 AM`\n"
        "• `next Monday at 2:30 PM`\n"
        "• `April 25th at 11:00`"
    ),
    "notes": (
        "Any **notes or agenda** for the interviewer?\n"
        "_Type 'none' or 'skip' to leave blank._"
    ),
    "confirm": None,   # Confirmation card built dynamically
}


# --------------------------------------------------------------------------- #
# Public API                                                                    #
# --------------------------------------------------------------------------- #

def detect_trigger(message: str) -> Optional[str]:
    """Return flow name if message starts a flow, else None."""
    msg = message.lower().strip()
    # Interview takes priority before reminder (more specific)
    for kw in _INTERVIEW_TRIGGERS:
        if kw in msg:
            return "interview"
    # Reminder / task keywords
    for kw in _REMINDER_TRIGGERS:
        if kw in msg:
            return "reminder"
    for kw in _COMPLAINT_TRIGGERS:
        if kw in msg:
            return "complaint"
    for kw in _LEAVE_TRIGGERS:
        if kw in msg:
            return "leave"
    return None


def has_active_flow(user_id: int) -> bool:
    return user_id in _STATES


def process(message: str, user: User, db: Session) -> Optional[dict]:
    """
    Main entry point called from chat.py before any other handler.
    """
    uid = user.id

    # Continue an existing active flow
    if uid in _STATES:
        return _continue_flow(uid, message.strip(), user, db)

    # Start a new flow if the message matches a trigger
    trigger = detect_trigger(message)

    if trigger:
        # Consolidation: all 'task' and 'reminder' intents map to 'reminder' flow
        if trigger in ("reminder", "interview") and user.role != UserRole.hr:
            return {
                "reply": (
                    "Only **HR administrators** can schedule interviews or set task reminders through the chatbot."
                ),
                "action_taken": "restriction_applied"
            }

        if trigger in ("complaint", "leave") and user.role == UserRole.hr:
            return {
                "reply": (
                    "The **HR Assistant** handles administrative tasks only like scheduling interviews and setting reminders."
                ),
                "action_taken": "restriction_applied"
            }

        # For interview flow, we need db to fetch candidate list at start
        if trigger == "interview":
            return _start_interview_flow(uid, user, db)

        return _start_flow(uid, trigger)

    return None  # not our message – pass to next handler


# --------------------------------------------------------------------------- #
# Flow start                                                                    #
# --------------------------------------------------------------------------- #

def _start_flow(user_id: int, flow: str) -> dict:
    """Initialise an EMPTY state (always collect fresh from the employee)."""
    _STATES[user_id] = {
        "flow": flow,
        "step": 0,      # tracks next step index
        "data": {},     # NO pre-filling – always ask everything
        "limit_checked": False,
    }
    return _ask_next(user_id)


# --------------------------------------------------------------------------- #
# Flow continuation                                                             #
# --------------------------------------------------------------------------- #

def _continue_flow(user_id: int, message: str, user: User, db: Session) -> dict:
    """Store the employee's answer and advance the flow."""
    state = _STATES.get(user_id)
    if not state:
        return None

    # Handle cancellation
    if message.lower() in ("cancel", "stop", "abort", "quit", "exit"):
        _STATES.pop(user_id, None)
        return {
            "reply": (
                "No problem! I have cancelled your request.\n"
                "Feel free to start again whenever you're ready."
            ),
            "action_taken": "flow_cancelled",
        }

    flow  = state["flow"]
    data  = state["data"]

    if flow == "complaint":
        steps = _COMPLAINT_STEPS
    elif flow == "leave":
        steps = _LEAVE_STEPS
    elif flow == "reminder":
        steps = _REMINDER_STEPS
    elif flow == "interview":
        steps = _INTERVIEW_STEPS
    else:  # Task
        steps = _TASK_STEPS

    # Find the next unanswered step and store this answer
    answered_key = None
    for key in steps:
        if key not in data or not str(data.get(key, "")).strip():
            # For interview flow, run special pre-processing before storing
            if flow == "interview":
                # If the confirm step receives cancel, allow _submit to handle it
                _process_interview_answer(user_id, key, message.strip(), state)
                # Note: _process_interview_answer mutates data in-place for most keys
                # For the confirm step we just store the raw answer so _submit can test it
                if key == "confirm":
                    data["confirm"] = message.strip()
            else:
                data[key] = message.strip()
            answered_key = key
            break

    # ── Leave: check monthly limit after collecting name + department ─────────
    if (
        flow == "leave"
        and not state.get("limit_checked")
        and all(k in data and data[k].strip() for k in _LEAVE_PHASE1)
    ):
        state["limit_checked"] = True
        limit_result = _check_monthly_leave_limit(user, db)
        if limit_result["exceeded"]:
            _STATES.pop(user_id, None)
            return {
                "reply": (
                    f"I checked your leave balance and unfortunately "
                    f"you have already used **{limit_result['used']} leave(s)** "
                    f"this month.\n\n"
                    f"Our policy allows a maximum of **2 leaves per month**.\n"
                    f"You cannot apply for additional leave this month.\n\n"
                    f"If you have an emergency, please contact HR directly."
                ),
                "action_taken": "leave_limit_exceeded",
            }

    # ── Interview: if confirm step was just answered, submit immediately ───────
    if flow == "interview" and answered_key == "confirm":
        collected = dict(data)
        _STATES.pop(user_id, None)
        return _submit_interview(collected, user, db)

    # Check if all steps are now complete
    if _is_complete(flow, data):
        collected = dict(data)
        _STATES.pop(user_id, None)
        return _submit(flow, collected, user, db)

    return _ask_next(user_id)



# --------------------------------------------------------------------------- #
# Question builder                                                              #
# --------------------------------------------------------------------------- #

def _is_complete(flow: str, data: dict) -> bool:
    if flow == "complaint":
        steps = _COMPLAINT_STEPS
    elif flow == "leave":
        steps = _LEAVE_STEPS
    elif flow == "reminder":
        steps = _REMINDER_STEPS
    elif flow == "interview":
        steps = _INTERVIEW_STEPS
    else:
        steps = _TASK_STEPS
    return all(k in data and str(data.get(k, "")).strip() for k in steps)


def _ask_next(user_id: int) -> dict:
    """Return the question for the next unanswered field."""
    state = _STATES.get(user_id)
    if not state:
        return {"reply": "Something went wrong. Please try again.", "action_taken": "error"}

    flow      = state["flow"]
    data      = state["data"]

    if flow == "complaint":
        steps = _COMPLAINT_STEPS
        questions = _COMPLAINT_QUESTIONS
    elif flow == "leave":
        steps = _LEAVE_STEPS
        questions = _LEAVE_QUESTIONS
    elif flow == "reminder":
        steps = _REMINDER_STEPS
        questions = _REMINDER_QUESTIONS
    elif flow == "interview":
        steps = _INTERVIEW_STEPS
        questions = _INTERVIEW_QUESTIONS
    else:
        steps = _REMINDER_STEPS
        questions = _REMINDER_QUESTIONS

    for key in steps:
        if key not in data or not str(data.get(key, "")).strip():
            # Dynamic questions for interview flow
            if flow == "interview":
                if key == "candidate_choice":
                    # Re-build candidate list from state cache
                    candidates = state.get("candidates", [])
                    return {
                        "reply": _build_candidate_list_message(candidates),
                        "action_taken": "interview_collecting:candidate_choice",
                    }
                elif key == "interviewer":
                    # Show HR's own name as default hint
                    hr_name = state.get("hr_name", "you")
                    return {
                        "reply": (
                            f"Who will **conduct the interview**?\n"
                            f"_Type a name, or type **'me'** to use **{hr_name}**._"
                        ),
                        "action_taken": "interview_collecting:interviewer",
                    }
                elif key == "confirm":
                    # Build and show the confirmation card
                    return _build_interview_confirmation(state)
                else:
                    return {
                        "reply": questions[key],
                        "action_taken": f"interview_collecting:{key}",
                    }
            return {
                "reply":        questions[key],
                "action_taken": f"{flow}_collecting:{key}",
            }

    # All steps answered — shouldn't reach here normally
    return {"reply": "Processing your request...", "action_taken": "processing"}


# --------------------------------------------------------------------------- #
# Monthly leave limit check (2 per month policy)                               #
# --------------------------------------------------------------------------- #

def _check_monthly_leave_limit(user: User, db: Session) -> dict:
    """
    Counts approved + pending leaves for the current calendar month.
    Policy: max 2 leaves per month.
    """
    now   = datetime.utcnow()
    month = now.strftime("%Y-%m")

    leaves_this_month = (
        db.query(Leave)
        .filter(
            Leave.user_id == user.id,
            Leave.status.in_([LeaveStatus.approved, LeaveStatus.pending]),
        )
        .all()
    )

    used = sum(
        1 for lv in leaves_this_month
        if str(lv.start_date).startswith(month)
    )

    return {"used": used, "exceeded": used >= 2}


# --------------------------------------------------------------------------- #
# Submission                                                                    #
# --------------------------------------------------------------------------- #

def _submit(flow: str, data: dict, user: User, db: Session) -> dict:
    if flow == "complaint":
        return _submit_complaint(data, user, db)
    elif flow == "leave":
        return _submit_leave(data, user, db)
    elif flow == "reminder":
        return _submit_reminder(data, user, db)
    elif flow == "interview":
        return _submit_interview(data, user, db)
    return _submit_reminder(data, user, db)


def _submit_complaint(data: dict, user: User, db: Session) -> dict:
    name        = data.get("name", user.name)
    department  = data.get("department", user.department or "N/A")
    email       = data.get("email", user.email)
    description = data.get("description", "")

    # Classify complaint with Groq
    classification = {"category": "other", "title": description[:80] or "Employee Complaint"}
    try:
        import os
        import json
        from groq import Groq
        from dotenv import load_dotenv, find_dotenv
        import httpx
        load_dotenv(find_dotenv(), override=True)
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"), http_client=httpx.Client())
        _model  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        prompt = (
            'Classify this employee complaint. '
            'Respond ONLY in valid JSON with no extra text:\n'
            '{"category": "<salary|harassment|workload|technical|other>", '
            '"title": "<short descriptive title under 80 chars>"}\n\n'
            f'Complaint: {description}'
        )
        resp = _client.chat.completions.create(
            model=_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=150,
        )
        raw = resp.choices[0].message.content.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        classification = json.loads(raw)
    except Exception:
        pass  # keep fallback

    ticket = generate_ticket_id("CMP")

    complaint = Complaint(
        user_id=user.id,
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

    # Notify all HR users (real-time DB notification)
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

    # Acknowledge to the employee
    create_notification(
        db, user.id,
        title="Complaint Submitted",
        message=f"Your complaint (Ticket: {ticket}) has been received. HR will follow up shortly.",
        ntype=NotificationType.complaint,
    )

    return {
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


def _submit_leave(data: dict, user: User, db: Session) -> dict:
    name       = data.get("name", user.name)
    department = data.get("department", user.department or "N/A")
    leave_type = data.get("leave_type", "casual").lower().strip()
    start_date = data.get("start_date", "").strip()
    end_date   = data.get("end_date", "").strip()
    reason     = data.get("reason", "Not provided")

    # Double-check the monthly limit at submission time
    limit_result = _check_monthly_leave_limit(user, db)
    if limit_result["exceeded"]:
        return {
            "reply": (
                f"Sorry, I cannot submit this leave request.\n"
                f"You have already used **{limit_result['used']} leave(s)** this month.\n"
                f"Our policy allows a maximum of **2 leaves per month**.\n\n"
                f"Please contact HR directly if this is an emergency."
            ),
            "action_taken": "leave_limit_exceeded",
        }

    # Normalise leave type
    valid_types = ("sick", "casual", "annual")
    if leave_type not in valid_types:
        # Try to extract a valid type from the input
        for vt in valid_types:
            if vt in leave_type:
                leave_type = vt
                break
        else:
            leave_type = "casual"

    leave = Leave(
        user_id=user.id,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        reason=reason,
        status=LeaveStatus.pending,
    )
    db.add(leave)
    db.commit()
    db.refresh(leave)

    # Notify all HR users (real-time DB notification)
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title=f"New Leave Request from {name} — Leave #{leave.id}",
            message=(
                f"A new leave application has been submitted.\n"
                f"Employee:  {name} | Dept: {department}\n"
                f"Type:      {leave_type.title()} Leave\n"
                f"Period:    {start_date} to {end_date}\n"
                f"Reason:    {reason}\n"
                f"Leave ID:  #{leave.id}"
            ),
            ntype=NotificationType.leave,
        )

    # Acknowledge to the employee
    create_notification(
        db, user.id,
        title="Leave Application Submitted",
        message=(
            f"Your {leave_type} leave application (Leave #{leave.id}) "
            f"from {start_date} to {end_date} has been submitted. "
            f"Pending HR approval."
        ),
        ntype=NotificationType.leave,
    )

    return {
        "reply": (
            f"Your leave application has been submitted successfully!\n\n"
            f"**Leave ID:** `#{leave.id}`\n"
            f"**Type:** {leave_type.title()} Leave\n"
            f"**Duration:** {start_date} to {end_date}\n"
            f"**Reason:** {reason}\n"
            f"**Status:** Pending HR Approval\n\n"
            f"HR has been notified and will review your request soon. "
            f"You will receive a notification once a decision is made."
        ),
        "action_taken": f"leave_applied:id={leave.id}",
    }

def _submit_task(data: dict, user: User, db: Session) -> dict:
    description   = data.get("description", "")
    deadline_text = data.get("deadline_text", "")

    # Use LLM to extract exact ISO datetime
    import os
    import json
    from groq import Groq
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(), override=True)
    
    now = datetime.utcnow()
    # Providing context for relative time calculation
    current_time_context = (
        f"The current UTC time is {now.strftime('%A, %Y-%m-%d %H:%M:%S')}. "
        f"If the user says 'today at 5 PM', they mean {now.strftime('%Y-%m-%d')} 17:00:00 UTC. "
        "Calculate the absolute UTC datetime precisely."
    )
    
    extraction = {"deadline": None, "reasoning": "Could not parse"}
    try:
        import httpx
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"), http_client=httpx.Client())
        _model  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        
        prompt = (
            f"{current_time_context}\n\n"
            "Analyse the user's intent to set a deadline. "
            "Respond ONLY with a JSON object containing the 'deadline' in ISO 8601 format (YYYY-MM-DDTHH:MM:SS) "
            "and a short 'reasoning' field explaining the calculation.\n\n"
            f"User Input: '{deadline_text}'"
        )
        
        resp = _client.chat.completions.create(
            model=_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_format={"type": "json_object"}
        )
        extraction = json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"Extraction error: {e}")

    if not extraction.get("deadline"):
        return {
            "reply": (
                "I'm sorry, I couldn't quite understand the deadline you provided. "
                "Could you please try again with a specific date or time?\n\n"
                "(Example: 'today at 5 PM', 'next Monday at 9 AM')"
            ),
            "action_taken": "error_extraction"
        }

    try:
        deadline_dt = datetime.fromisoformat(extraction["deadline"])
    except:
        return {"reply": "Wait, the time format I received was invalid. Please try again.", "action_taken": "error"}

    # Save Task
    task = Task(
        user_id=user.id,
        description=description,
        deadline=deadline_dt,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    return {
        "reply": (
            f"✅ **Task Reminder Set!**\n\n"
            f"**Task:** {description}\n"
            f"**Deadline:** {deadline_dt.strftime('%B %d, %Y at %I:%M %p')} (UTC)\n\n"
            f"I will notify you via the dashboard **1 hour before**, **30 minutes before**, "
            f"and then **every 5 minutes** during the final half-hour until you mark it as done."
        ),
        "action_taken": f"task_created:id={task.id}"
    }

def _submit_reminder(data: dict, user: User, db: Session) -> dict:
    """
    Saves a Reminder with timezone-aware datetimes:
      - deadline   = the time HR specified (local tz-aware)
      - remind_at  = deadline - 1 hour  (first trigger point)
    The scheduler fires every 15 min between remind_at and deadline.
    """
    task_desc      = data.get("task", "")
    remind_at_text = data.get("remind_at_text", "")

    # Use the shared LLM datetime parser (returns naive local datetime)
    from backend.utils.datetime_parser import parse_natural_datetime
    from datetime import datetime, timedelta

    deadline_dt = parse_natural_datetime(remind_at_text)

    if not deadline_dt:
        return {
            "reply": (
                "I'm sorry, I couldn't understand that time. "
                "Could you please try again? Examples: **'at 5 PM today'**, **'tomorrow at 10 AM'**"
            ),
            "action_taken": "error_extraction"
        }

    # remind_at = 1 hour before the deadline (first trigger)
    remind_at_dt = deadline_dt - timedelta(hours=1)

    # Guard: if deadline is within the next 60 min, start reminding immediately
    now = datetime.now()
    if remind_at_dt <= now:
        remind_at_dt = now  # trigger right away

    # Save Reminder to DB
    reminder = Reminder(
        user_id=user.id,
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
        "reply": (
            f"✅ **Your reminder has been scheduled successfully**\n\n"
            f"**Task:** {task_desc}\n"
            f"**Deadline:** {deadline_display}\n\n"
            f"⏰ I'll start alerting you at **{remind_at_display}** (1 hour before) "
            f"and remind you every **15 minutes** until you mark it as **Done**."
        ),
        "action_taken": f"reminder_created:id={reminder.id}"
    }


# --------------------------------------------------------------------------- #
# INTERVIEW FLOW                                                                #
# --------------------------------------------------------------------------- #

def _start_interview_flow(user_id: int, user: User, db) -> dict:
    """
    Initialise the interview scheduling flow.
    Fetches available candidates from the CV table and caches them in state.
    Then presents the numbered list to HR.
    """
    from backend.models.models import CV

    # Fetch all candidates from CVs table
    candidates = db.query(CV).order_by(CV.match_score.desc().nullslast()).limit(20).all()

    # Build a serialisable list for caching in state
    candidate_list = [
        {
            "id":    cv.id,
            "name":  cv.candidate_name or cv.file_name,
            "role":  cv.job_role or "N/A",
            "score": f"{cv.match_score:.1f}%" if cv.match_score is not None else "N/A",
            "email": cv.email or "",
        }
        for cv in candidates
    ]

    _STATES[user_id] = {
        "flow":       "interview",
        "step":       0,
        "data":       {},
        "candidates": candidate_list,
        "hr_name":    user.name,
    }

    if not candidate_list:
        # No CVs uploaded yet — allow manual entry
        _STATES[user_id]["data"]["candidate_choice"] = "manual"
        return {
            "reply": (
                "No candidates found in the database yet. 📂\n\n"
                "**Please type the candidate's full name** to proceed manually:"
            ),
            "action_taken": "interview_collecting:candidate_name_manual",
        }

    return {
        "reply":        _build_candidate_list_message(candidate_list),
        "action_taken": "interview_collecting:candidate_choice",
    }


def _build_candidate_list_message(candidates: list) -> str:
    """Build a numbered candidate selection list."""
    if not candidates:
        return (
            "There are no candidates in the system yet.\n"
            "Please upload CVs first via the **Candidates** page."
        )

    lines = [
        "📋 **With which candidate would you like to schedule an interview?**\n",
        "Here are the available candidates:\n",
        "| # | Name | Role | Match Score |",
        "|---|------|------|-------------|",
    ]
    for i, c in enumerate(candidates, start=1):
        lines.append(f"| **{i}** | {c['name']} | {c['role']} | {c['score']} |")

    lines.append(
        "\n_Reply with the **number** (e.g. `1`) or type the candidate's name._"
    )
    return "\n".join(lines)


def _resolve_candidate_choice(answer: str, candidates: list) -> dict | None:
    """
    Try to resolve the HR's answer to a candidate entry.
    Accepts: a number (1-based index), or a partial name match.
    Returns a candidate dict or None.
    """
    answer = answer.strip()

    # Try numeric selection
    if answer.isdigit():
        idx = int(answer) - 1
        if 0 <= idx < len(candidates):
            return candidates[idx]

    # Try name match (case-insensitive substring)
    answer_lower = answer.lower()
    for c in candidates:
        if answer_lower in c["name"].lower():
            return c

    return None


def _build_interview_confirmation(state: dict) -> dict:
    """Build the rich confirmation card before saving."""
    data       = state["data"]
    candidates = state.get("candidates", [])

    # Resolve candidate info
    chosen = data.get("_resolved_candidate", {})
    c_name  = chosen.get("name",  data.get("candidate_choice", "Unknown"))
    c_email = chosen.get("email", "N/A")
    c_role  = chosen.get("role",  "N/A")

    job_role    = data.get("job_role",     "N/A")
    interviewer = data.get("interviewer",  "N/A")
    dt_text     = data.get("datetime_text","N/A")
    notes       = data.get("notes",        "None")
    if notes.lower() in ("none", "skip", "n/a", ""):
        notes = "—"

    card = (
        "📋 **Interview Summary — Please Confirm**\n\n"
        "| Field | Details |\n"
        "|---|---|\n"
        f"| 👤 **Candidate** | {c_name} |\n"
        f"| 📧 **Email** | {c_email} |\n"
        f"| 💼 **Job Role** | {job_role} |\n"
        f"| 🧑‍💼 **Interviewer** | {interviewer} |\n"
        f"| 🕐 **Date & Time** | {dt_text} |\n"
        f"| 📝 **Notes** | {notes} |\n\n"
        "Type **`confirm`** to schedule the interview, or **`cancel`** to abort."
    )

    return {
        "reply":        card,
        "action_taken": "interview_collecting:confirm",
    }


def _submit_interview(data: dict, user: User, db) -> dict:
    """
    Called when all steps (including 'confirm') are complete.
    - User must have typed 'confirm' (or 'yes') to proceed.
    - Parses the natural-language datetime with the LLM.
    - Saves the Interview record.
    - Creates a 30-min Reminder for the HR user.
    - Sends DB notifications to all HR users.
    """
    confirm_answer = data.get("confirm", "").lower().strip()

    # If user said cancel / no — abort gracefully
    if confirm_answer in ("cancel", "no", "abort", "stop", "quit"):
        return {
            "reply": (
                "No problem! The interview scheduling has been **cancelled**.\n"
                "Feel free to start again whenever you're ready."
            ),
            "action_taken": "interview_cancelled",
        }

    if confirm_answer not in ("confirm", "yes", "y", "ok", "done", "proceed", "schedule"):
        # Unrecognised answer — ask again
        return {
            "reply": (
                "Please type **`confirm`** to schedule the interview "
                "or **`cancel`** to abort."
            ),
            "action_taken": "interview_collecting:confirm",
        }

    # ── Resolve candidate details ───────────────────────────────────────────
    chosen     = data.get("_resolved_candidate", {})
    c_name     = chosen.get("name",  data.get("candidate_choice", "Unknown"))
    c_email    = chosen.get("email", "")
    cv_id      = chosen.get("id",    None)

    job_role    = data.get("job_role",    "General Position")
    interviewer = data.get("interviewer", user.name)
    if interviewer.lower() in ("me", "myself", ""):
        interviewer = user.name
    notes       = data.get("notes", "")
    if notes.lower() in ("none", "skip", "n/a"):
        notes = ""
    datetime_text = data.get("datetime_text", "")

    # ── Parse natural-language datetime with LLM ────────────────────────────
    from backend.utils.datetime_parser import parse_natural_datetime
    scheduled_dt = parse_natural_datetime(datetime_text)

    if not scheduled_dt:
        return {
            "reply": (
                "⚠️ I couldn't parse the interview date/time. "
                "Please try again with a clearer expression, "
                "e.g. **'tomorrow at 3 PM'** or **'April 25th at 10:00 AM'**."
            ),
            "action_taken": "error_datetime_parse",
        }

    scheduled_str = scheduled_dt.strftime("%Y-%m-%d %H:%M")
    display_str   = scheduled_dt.strftime("%B %d, %Y at %I:%M %p")

    # ── Save Interview record ────────────────────────────────────────────────
    interview = Interview(
        candidate_name=c_name,
        candidate_email=c_email,
        job_role=job_role,
        scheduled_at=scheduled_str,
        interviewer=interviewer,
        notes=notes,
        cv_id=cv_id,
        status=InterviewStatus.scheduled,
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)

    # ── Create 30-minute Reminder for the HR user ────────────────────────────
    from datetime import timedelta
    remind_at = scheduled_dt - timedelta(minutes=30)
    reminder = Reminder(
        user_id=user.id,
        task=(
            f"Interview with {c_name} ({job_role}) — "
            f"scheduled at {display_str}. "
            f"Interviewer: {interviewer}"
        ),
        remind_at=remind_at,
        status="pending",
    )
    db.add(reminder)
    db.commit()

    # ── Notify all HR users via DB notification ──────────────────────────────
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title=f"📅 Interview Scheduled — {c_name} ({job_role})",
            message=(
                f"A new interview has been scheduled.\n"
                f"Candidate:   {c_name} | {c_email}\n"
                f"Role:        {job_role}\n"
                f"Interviewer: {interviewer}\n"
                f"When:        {display_str}\n"
                f"Notes:       {notes or 'None'}\n"
                f"Interview ID: #{interview.id}"
            ),
            ntype=NotificationType.interview,
        )

    # ── Send confirmation email to candidate ────────────────────────────────
    email_sent = False
    if c_email:
        try:
            from backend.services.email_service import send_interview_email
            email_sent = send_interview_email(
                to_email=c_email,
                candidate_name=c_name,
                job_role=job_role,
                scheduled_at=display_str,
                interviewer=interviewer,
                instructions=notes or "",
            )
        except Exception as exc:
            print(f"[Interview] Email send error: {exc}")

    email_note = (
        f"\n📧 **Confirmation email sent** to `{c_email}`."
        if email_sent
        else (
            f"\n⚠️ Could not send email to `{c_email}` — check SMTP config in `.env`."
            if c_email
            else "\n_(No candidate email on file — email skipped.)_"
        )
    )

    remind_display = (scheduled_dt - timedelta(minutes=30)).strftime("%I:%M %p")
    return {
        "reply": (
            f"✅ Interview Successfully Scheduled!\n\n"
            f"| Field | Details |\n"
            f"|---|---|\n"
            f"| 📋 Interview ID | `#{interview.id}` |\n"
            f"| 👤 Candidate | {c_name} |\n"
            f"| 💼 Job Role | {job_role} |\n"
            f"| 🧑‍💼 Interviewer | {interviewer} |\n"
            f"| 🕐 Date & Time | {display_str} |\n"
            f"| 📝 Notes | {notes or '—'} |\n\n"
            f"⏰ Reminder set! You'll receive an alert 30 minutes before "
            f"the interview at {remind_display}.\n\n"
            f"All HR staff have been notified."
            f"{email_note}"
        ),
        "action_taken": f"interview_scheduled:id={interview.id}",
    }


# --------------------------------------------------------------------------- #
# INTERVIEW: special _continue_flow hook for candidate_choice step            #
# --------------------------------------------------------------------------- #
# We override _continue_flow for the interview flow to handle:
#   1. candidate_choice  — resolve numeric/name answer, store _resolved_candidate
#   2. confirm           — detect cancel before marking complete

_ORIGINAL_CONTINUE_FLOW = None   # not needed — we inject directly below


def _process_interview_answer(user_id: int, key: str, answer: str, state: dict) -> None:
    """
    Handle special processing for interview steps before advancing.
    Mutates state['data'] in place.
    """
    data       = state["data"]
    candidates = state.get("candidates", [])

    if key == "candidate_choice":
        resolved = _resolve_candidate_choice(answer, candidates)
        if resolved:
            data["candidate_choice"] = resolved["name"]
            data["_resolved_candidate"] = resolved
        else:
            # Keep raw answer; email will be blank
            data["candidate_choice"] = answer
            data["_resolved_candidate"] = {"name": answer, "email": "", "role": "N/A", "id": None}

    elif key == "interviewer":
        hr_name = state.get("hr_name", "")
        if answer.strip().lower() in ("me", "myself", ""):
            data["interviewer"] = hr_name
        else:
            data["interviewer"] = answer.strip()

    elif key == "notes":
        if answer.strip().lower() in ("none", "skip", "n/a", "-"):
            data["notes"] = "none"
        else:
            data["notes"] = answer.strip()

    else:
        data[key] = answer.strip()

