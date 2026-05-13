"""
agents/leave_agent.py
Handles leave-related actions triggered via the agent chat mode.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/leave_graph.py
    All active chat traffic now flows through the LangGraph leave_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from datetime import datetime
from sqlalchemy.orm import Session
from backend.models.models import Leave, User, LeaveStatus, NotificationType
from backend.services.notification_service import create_notification


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data keys:
      action     : "apply_leave"
      leave_type : str  (sick / casual / annual)
      start_date : str  (YYYY-MM-DD)
      end_date   : str  (YYYY-MM-DD)
      reason     : str  (optional)
    """
    action = intent_data.get("action", "apply_leave")

    if action == "apply_leave":
        leave_type = intent_data.get("leave_type", "casual")
        start_date = intent_data.get("start_date", datetime.today().strftime("%Y-%m-%d"))
        end_date   = intent_data.get("end_date",   start_date)
        reason     = intent_data.get("reason", "Applied via AI agent")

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

        # Notify HR
        hr_users = db.query(User).filter(User.role == "hr").all()
        for hr in hr_users:
            create_notification(
                db, hr.id,
                title="New Leave Application (Agent)",
                message=f"{user.name} applied for {leave_type} leave "
                        f"from {start_date} to {end_date} via AI Agent.",
                ntype=NotificationType.leave,
            )

        return {
            "reply": f"✅ Your {leave_type} leave from {start_date} to {end_date} "
                     f"has been submitted. Ticket: Leave #{leave.id}",
            "action_taken": f"leave_applied:id={leave.id}",
        }

    if action == "approve_leave":
        leave_id = intent_data.get("leave_id")
        status   = intent_data.get("status", "approved")  # approved or rejected

        if not leave_id:
            return {"reply": "❌ Please specify the Leave ID to approve or reject.", "action_taken": None}

        leave = db.query(Leave).filter(Leave.id == leave_id).first()
        if not leave:
            return {"reply": f"❌ Leave request #{leave_id} not found.", "action_taken": None}

        # Update status
        try:
            leave.status = LeaveStatus(status)
            db.commit()

            # Notify the employee
            create_notification(
                db, leave.user_id,
                title=f"Leave {status.capitalize()}",
                message=f"Your leave request for {leave.leave_type} has been {status} by HR via AI Agent.",
                ntype=NotificationType.leave,
            )

            return {
                "reply": f"✅ Leave request #{leave_id} for {leave.user.name} has been **{status}**.",
                "action_taken": f"leave_{status}:id={leave_id}",
            }
        except Exception as e:
            return {"reply": f"❌ Error updating leave: {str(e)}", "action_taken": "error"}

    return {"reply": "I could not process that leave request. Please try again.", "action_taken": None}
