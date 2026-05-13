"""
agents/complaint_agent.py
Classifies, creates complaint ticket, and notifies HR via agent chat.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/complaint_graph.py
    All active chat traffic now flows through the LangGraph complaint_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
import os
import json
from groq import Groq
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from backend.models.models import Complaint, User, ComplaintStatus, NotificationType
from backend.services.notification_service import create_notification, generate_ticket_id

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL  = os.getenv("GROQ_MODEL", "llama3-8b-8192")


def _classify_complaint(text: str) -> dict:
    """Use Groq to classify the complaint category and extract a title."""
    prompt = f"""Classify the following employee complaint. 
Respond ONLY in valid JSON:
{{"category": "<salary|harassment|workload|technical|other>", "title": "<short title>"}}

Complaint: {text}"""
    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=100,
        )
        raw = resp.choices[0].message.content.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        return json.loads(raw)
    except Exception:
        return {"category": "other", "title": text[:80]}


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data keys:
      description : str  (the complaint text)
    """
    description = intent_data.get("description", intent_data.get("message", ""))
    classification = _classify_complaint(description)

    ticket = generate_ticket_id("CMP")
    complaint = Complaint(
        user_id=user.id,
        title=classification["title"],
        description=description,
        category=classification["category"],
        ticket_id=ticket,
        status=ComplaintStatus.open,
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)

    # Notify HR
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title=f"New Complaint [{classification['category'].upper()}]",
            message=f"Ticket {ticket}: {classification['title']} — raised by {user.name}",
            ntype=NotificationType.complaint,
        )

    # Notify employee
    create_notification(
        db, user.id,
        title="Complaint Received",
        message=f"Your complaint has been logged. Ticket: {ticket}. "
                f"Category: {classification['category']}.",
        ntype=NotificationType.complaint,
    )

    return {
        "reply": f"✅ Your complaint has been logged.\n"
                 f"**Ticket:** {ticket}\n"
                 f"**Category:** {classification['category']}\n"
                 f"**Title:** {classification['title']}\n"
                 f"HR has been notified and will follow up.",
        "action_taken": f"complaint_created:ticket={ticket}",
    }
