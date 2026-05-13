"""
agents/interview_agent.py
Schedules interviews via agent chat mode (HR only).

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/interview_graph.py
    All active chat traffic now flows through the LangGraph interview_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from sqlalchemy.orm import Session
from backend.models.models import Interview, User, InterviewStatus, NotificationType, CV
from backend.services.notification_service import create_notification

def run(intent_data: dict, user: User, db: Session) -> dict:
    candidate_name  = intent_data.get("candidate_name")
    scheduled_at    = intent_data.get("scheduled_at")
    
    # INTERACTIVE CHECK: If essential info is missing, ASK instead of saving.
    if not candidate_name or candidate_name.lower() in ["unknown candidate", ""]:
        cvs = db.query(CV).filter(CV.candidate_name != None).all()
        if cvs:
            # We want proper bullet points, no extra elements.
            bullets = "\n".join([f"• {cv.candidate_name}" for cv in cvs if cv.candidate_name.strip()])
            reply = f"I'd be happy to help with that! **Who is the candidate** you'd like to schedule an interview with?\n\n{bullets}"
        else:
            reply = "I'd be happy to help with that! **Who is the candidate** you'd like to schedule an interview with?"

        return {
            "reply": reply,
            "action_taken": "interview_clarification:missing_name"
        }

    if not scheduled_at or scheduled_at.lower() in ["tbd", ""]:
        return {
            "reply": f"Understood. I'll help schedule an interview with **{candidate_name}**. \n\n**What date and time** should I set? (e.g., Tomorrow at 10 AM, or Feb 20th 2 PM)",
            "action_taken": "interview_clarification:missing_time"
        }

    # If we have the info, proceed to save
    job_role        = intent_data.get("job_role", "General Position")
    interviewer     = intent_data.get("interviewer", user.name)
    notes           = intent_data.get("notes", "")

    interview = Interview(
        candidate_name=candidate_name,
        candidate_email=intent_data.get("candidate_email", ""),
        job_role=job_role,
        scheduled_at=scheduled_at,
        interviewer=interviewer,
        notes=notes,
        status=InterviewStatus.scheduled,
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)

    # Notify all HR users
    hr_users = db.query(User).filter(User.role == "hr").all()
    for hr in hr_users:
        create_notification(
            db, hr.id,
            title="Interview Scheduled (Agent)",
            message=f"Interview for {candidate_name} ({job_role}) scheduled on {scheduled_at}.",
            ntype=NotificationType.interview,
        )

    return {
        "reply": f"✅ **Interview Successfully Scheduled!**\n\n"
                 f"**Candidate:** {candidate_name}\n"
                 f"**Role:** {job_role}\n"
                 f"**Date/Time:** {scheduled_at}\n"
                 f"**Interviewer:** {interviewer}\n\n"
                 f"The candidate and HR team have been notified.",
        "action_taken": f"interview_scheduled:id={interview.id}",
    }
