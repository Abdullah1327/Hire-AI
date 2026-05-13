"""
backend/langgraph_agents/graphs/cv_analysis_graph.py

LangGraph sub-graph for CV ranking via agent chat.
Migrates: cv_analysis_agent.py

Graph: validate_input → rank_cvs → END
"""
from langgraph.graph import StateGraph, END
from backend.langgraph_agents.state import HRAgentState


def validate_input_node(state: HRAgentState) -> HRAgentState:
    data = state.get("intent_data") or {}
    job_description = data.get("job_description", "").strip()
    if not job_description:
        return {
            **state,
            "reply": "Please provide a job description so I can rank the CVs.",
            "action_taken": None,
        }
    return {**state, "reply": None}


def rank_cvs_node(state: HRAgentState) -> HRAgentState:
    from backend.models.models import CV
    from backend.services.cv_ranking_service import rank_cv_list

    db   = state["db_session"]
    data = state.get("intent_data") or {}
    job_description = data.get("job_description", "")
    top_n = int(data.get("top_n", 5))

    cvs = db.query(CV).all()
    if not cvs:
        return {
            **state,
            "reply": "No CVs found in the database. Please upload CVs first.",
            "action_taken": None,
        }

    ranked = rank_cv_list(cvs, job_description, db)
    top    = ranked[:top_n]

    lines = [f"📊 **Top {min(top_n, len(top))} Candidates:**\n"]
    for i, cv in enumerate(top, 1):
        lines.append(
            f"{i}. **{cv.candidate_name or cv.file_name}** — "
            f"Score: {cv.match_score:.0f}/100 | Status: {cv.status}\n"
            f"   {cv.summary or ''}\n"
        )

    return {
        **state,
        "reply": "\n".join(lines),
        "action_taken": f"cvs_ranked:count={len(ranked)}",
    }


def _route_after_validate(state: HRAgentState) -> str:
    return END if state.get("reply") else "rank_cvs"


def build_cv_analysis_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("validate_input", validate_input_node)
    builder.add_node("rank_cvs",       rank_cvs_node)

    builder.set_entry_point("validate_input")
    builder.add_conditional_edges(
        "validate_input", _route_after_validate,
        {"rank_cvs": "rank_cvs", END: END},
    )
    builder.add_edge("rank_cvs", END)
    return builder.compile()


cv_analysis_graph = build_cv_analysis_graph()
