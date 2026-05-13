"""
backend/agents/candidate_agent.py
Lists candidates from the CV database for HR (Agent Mode).

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/candidate_graph.py
    All active chat traffic now flows through the LangGraph candidate_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
from sqlalchemy.orm import Session
from backend.models.models import CV, User

def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Query CVs and return a formatted list.
    """
    # Fetch top 10 candidates by match_score
    cvs = db.query(CV).order_by(CV.match_score.desc()).limit(10).all()

    if not cvs:
        return {
            "reply": "I couldn't find any candidates in the database yet. You can upload CVs in the Candidates page!",
            "action_taken": "list_candidates:empty"
        }

    reply = "### 👥 Top Candidates List\n\n"
    reply += "| Name | Role | Score | Status |\n"
    reply += "| :--- | :--- | :--- | :--- |\n"
    
    for cv in cvs:
        name = cv.candidate_name or cv.file_name
        role = cv.job_role or "N/A"
        score = f"{cv.match_score:.1f}%" if cv.match_score is not None else "N/A"
        status = (cv.status or "New").capitalize()
        reply += f"| **{name}** | {role} | {score} | {status} |\n"

    reply += "\n*You can ask me to schedule an interview with any of these candidates!*"

    return {
        "reply": reply,
        "action_taken": f"list_candidates:count={len(cvs)}"
    }
