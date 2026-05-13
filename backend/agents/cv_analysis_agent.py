"""
agents/cv_analysis_agent.py
Ranks a batch of CVs against a job description on demand via agent chat.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/cv_analysis_graph.py
    All active chat traffic now flows through the LangGraph cv_analysis_graph.
    This file is kept for reference only and is no longer called at runtime.
"""
import os
from sqlalchemy.orm import Session
from backend.models.models import CV, User


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data keys:
      job_description : str
      top_n           : int  (how many top candidates to show, default 5)
    """
    job_description = intent_data.get("job_description", "")
    top_n = int(intent_data.get("top_n", 5))

    if not job_description:
        return {
            "reply": "Please provide a job description so I can rank the CVs.",
            "action_taken": None,
        }

    cvs = db.query(CV).all()
    if not cvs:
        return {
            "reply": "No CVs found in the database. Please upload CVs first.",
            "action_taken": None,
        }

    from backend.services.cv_ranking_service import rank_cv_list
    ranked = rank_cv_list(cvs, job_description, db)
    top   = ranked[:top_n]

    lines = [f"📊 **Top {min(top_n, len(top))} Candidates:**\n"]
    for i, cv in enumerate(top, 1):
        lines.append(
            f"{i}. **{cv.candidate_name or cv.file_name}** — "
            f"Score: {cv.match_score:.0f}/100 | Status: {cv.status}\n"
            f"   {cv.summary or ''}\n"
        )

    return {
        "reply": "\n".join(lines),
        "action_taken": f"cvs_ranked:count={len(ranked)}",
    }
