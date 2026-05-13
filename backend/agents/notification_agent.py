"""
agents/notification_agent.py
Sends targeted notifications to users via agent chat mode.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/notification_graph.py
    All active chat traffic now flows through the LangGraph notification_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from sqlalchemy.orm import Session
from backend.models.models import User, NotificationType
from backend.services.notification_service import create_notification


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data keys:
      target_role  : str   ("employee", "hr", "all")
      title        : str
      message      : str
      ntype        : str   (optional, default "general")
    """
    target_role = intent_data.get("target_role", "all")
    title       = intent_data.get("title", "HR Announcement")
    message     = intent_data.get("message", "")
    ntype_str   = intent_data.get("ntype", "general")

    try:
        ntype = NotificationType(ntype_str)
    except ValueError:
        ntype = NotificationType.general

    query = db.query(User)
    if target_role != "all":
        query = query.filter(User.role == target_role)
    targets = query.all()

    count = 0
    for target in targets:
        create_notification(db, target.id, title=title, message=message, ntype=ntype)
        count += 1

    return {
        "reply": f"✅ Notification sent to {count} user(s).\n**Title:** {title}\n**Message:** {message}",
        "action_taken": f"notification_sent:count={count}",
    }
