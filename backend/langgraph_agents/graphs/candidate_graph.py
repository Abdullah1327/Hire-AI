from langgraph.graph import StateGraph, END
from backend.langgraph_agents.state import HRAgentState


def list_candidates_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import CV

    db  = state["db_session"]
    cvs = db.query(CV).order_by(CV.match_score.desc()).limit(10).all()

    if not cvs:
        return {
            **state,
            "reply": "I couldn't find any candidates in the database yet. You can upload CVs in the Candidates page!",
            "action_taken": "list_candidates:empty",
        }

    reply  = "### 👥 Top Candidates List\n\n"
    reply += "| Name | Role | Score | Status |\n"
    reply += "| :--- | :--- | :--- | :--- |\n"
    for cv in cvs:
        name   = cv.candidate_name or cv.file_name
        role   = cv.job_role or "N/A"
        score  = f"{cv.match_score:.1f}%" if cv.match_score is not None else "N/A"
        status = (cv.status or "New").capitalize()
        reply += f"| **{name}** | {role} | {score} | {status} |\n"
    reply += "\n*You can ask me to schedule an interview with any of these candidates!*"

    return {
        **state,
        "reply":        reply,
        "action_taken": f"list_candidates:count={len(cvs)}",
    }


def build_candidate_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("list_candidates", list_candidates_node)
    builder.set_entry_point("list_candidates")
    builder.add_edge("list_candidates", END)
    return builder.compile()


candidate_graph = build_candidate_graph()
