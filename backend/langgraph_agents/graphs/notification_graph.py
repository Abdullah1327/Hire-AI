"""
backend/langgraph_agents/graphs/notification_graph.py

LangGraph sub-graph for sending bulk HR notifications.
Migrates: notification_agent.py

Graph: send_notification_node → END
"""
from langgraph.graph import StateGraph, END
from backend.langgraph_agents.state import HRAgentState


def send_notification_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import User, NotificationType
    from backend.services.notification_service import create_notification

    db          = state["db_session"]
    data        = state.get("intent_data") or {}
    target_role = data.get("target_role", "all")
    title       = data.get("title",   "HR Announcement")
    message     = data.get("message", state["message"])
    ntype_str   = data.get("ntype",   "general")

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
        **state,
        "reply": f"✅ Notification sent to {count} user(s).\n**Title:** {title}\n**Message:** {message}",
        "action_taken": f"notification_sent:count={count}",
    }


def build_notification_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("send_notification", send_notification_node)
    builder.set_entry_point("send_notification")
    builder.add_edge("send_notification", END)
    return builder.compile()


notification_graph = build_notification_graph()
