"""
backend/langgraph_agents/graphs/offer_letter_graph.py

LangGraph sub-graph for generating offer letters via Groq.
Migrates: offer_letter_agent.py

Graph: generate_offer_node → save_and_notify_node → END
"""
from langgraph.graph import StateGraph, END
from backend.langgraph_agents.state import HRAgentState


def generate_offer_node(state: HRAgentState) -> HRAgentState:
    """Call Groq to generate a professional plain-text offer letter."""
    import os
    from groq import Groq
    from dotenv import load_dotenv, find_dotenv
    import httpx
    load_dotenv(find_dotenv(), override=True)

    data           = state.get("intent_data") or {}
    candidate_name = data.get("candidate_name", "Valued Candidate")
    job_role       = data.get("job_role",       "Associate")
    salary         = data.get("salary",         "Competitive Salary")
    start_date     = data.get("start_date",     "TBD")

    prompt = f"""Write a formal, professional job offer letter on behalf of 'HireAI Pvt. Ltd.'.
The letter must be ready to print — use plain text only, NO markdown symbols like ** or # or -.
Use proper letter formatting: date, address block, salutation, body paragraphs, closing.

Details:
  Candidate Name : {candidate_name}
  Job Role       : {job_role}
  Annual Salary  : {salary}
  Start Date     : {start_date}
  Company        : HireAI Pvt. Ltd.
  Company Address: street xyz Susan road fsd
  HR Manager     : HireAI HR Department

Include:
1. Official offer of employment
2. Job title and reporting structure
3. Compensation and benefits overview
4. Start date
5. Conditions of employment (background check, at-will employment)
6. Acceptance instructions
7. Warm closing with signature block

Output ONLY the letter text. No preamble, no explanation, no markdown."""

    try:
        api_key = os.getenv("GROQ_API_KEY")
        model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        client  = Groq(api_key=api_key, http_client=httpx.Client())
        resp    = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=1200,
        )
        offer_text = resp.choices[0].message.content.strip()
        return {
            **state,
            "flow_data": {
                "offer_text":     offer_text,
                "candidate_name": candidate_name,
                "job_role":       job_role,
                "salary":         salary,
            },
            "reply": None,   # proceed to save
        }
    except Exception as e:
        return {
            **state,
            "reply":        f"Failed to generate offer letter: {str(e)}",
            "action_taken": "error",
        }


def save_and_notify_node(state: HRAgentState) -> HRAgentState:
    """Save offer letter to DB and notify the HR user."""
    from backend.models.models import OfferLetter, NotificationType
    from backend.services.notification_service import create_notification

    db        = state["db_session"]
    flow_data = state.get("flow_data") or {}
    offer_text     = flow_data.get("offer_text", "")
    candidate_name = flow_data.get("candidate_name", "Unknown")
    job_role       = flow_data.get("job_role",       "Unknown")
    salary         = flow_data.get("salary",         "N/A")

    offer_record = OfferLetter(
        candidate_name=candidate_name,
        job_role=job_role,
        salary=salary,
        content=offer_text,
        created_by=state["user_email"],
    )
    db.add(offer_record)
    db.commit()
    db.refresh(offer_record)

    create_notification(
        db, state["user_id"],
        title="Offer Letter Generated",
        message=f"Offer letter for {candidate_name} ({job_role}) has been generated. ID: #{offer_record.id}",
        ntype=NotificationType.offer,
    )

    return {
        **state,
        "reply": (
            f"Offer letter for **{candidate_name}** ({job_role}) has been generated "
            f"and saved. Offer ID: #{offer_record.id}\n\n"
            "The HR team can download it as a PDF from the Offer Letters page."
        ),
        "action_taken": f"offer_generated:id={offer_record.id}:candidate={candidate_name}",
    }


def _route_after_generate(state: HRAgentState) -> str:
    return END if state.get("reply") else "save_and_notify"


def build_offer_letter_graph():
    builder = StateGraph(HRAgentState)
    builder.add_node("generate_offer",  generate_offer_node)
    builder.add_node("save_and_notify", save_and_notify_node)

    builder.set_entry_point("generate_offer")
    builder.add_conditional_edges(
        "generate_offer", _route_after_generate,
        {"save_and_notify": "save_and_notify", END: END},
    )
    builder.add_edge("save_and_notify", END)
    return builder.compile()


offer_letter_graph = build_offer_letter_graph()
