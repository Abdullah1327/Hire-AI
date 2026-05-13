"""
routes/chat.py
Unified chat endpoint — routes to the LangGraph HR multi-agent system.

The LangGraph supervisor graph handles ALL routing internally:
  1. check_active_flow  → resumes an in-progress multi-turn flow
  2. detect_trigger     → keyword-based flow start (leave / complaint / interview)
  3. classify_intent    → Groq LLM classification (agent mode)
  4. rag_retrieval      → ChromaDB + Groq Q&A (chatbot mode)
"""
import traceback

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.models.models import User
from backend.schemas.schemas import ChatMessage, ChatResponse
from backend.services.auth_service import get_current_user
from backend.langgraph_agents.state import HRAgentState
from backend.langgraph_agents.supervisor import hr_graph

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/", response_model=ChatResponse)
def chat(
    payload: ChatMessage,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Unified chat endpoint.

    Builds an HRAgentState and invokes the LangGraph supervisor graph.
    The graph internally manages conversation flow priority, intent
    classification, and sub-graph dispatch — the route just marshals
    the result back into a ChatResponse.
    """
    message = payload.message.strip()
    mode    = payload.mode

    if mode not in ("chatbot", "agent"):
        raise HTTPException(status_code=400, detail="mode must be 'chatbot' or 'agent'")

    initial_state: HRAgentState = {
        # Input
        "message":     message,
        "mode":        mode,
        "user_id":     current_user.id,
        "user_role":   current_user.role.value,
        "user_name":   current_user.name,
        "user_email":  current_user.email,
        "user_dept":   getattr(current_user, "department", None),
        "user_emp_id": getattr(current_user, "employee_id", None),
        "db_session":  db,
        # Routing (populated by graph)
        "intent":      None,
        "intent_data": None,
        # Flow state (populated by graph)
        "flow":        None,
        "flow_step":   None,
        "flow_data":   None,
        "flow_flags":  None,
        # Output (populated by graph)
        "reply":        None,
        "action_taken": None,
        "sources":      None,
    }

    try:
        final_state = hr_graph.invoke(initial_state)
        return ChatResponse(
            reply=final_state.get("reply") or "I'm not sure how to help with that.",
            mode=mode,
            sources=final_state.get("sources"),
            action_taken=final_state.get("action_taken"),
        )

    except Exception as exc:
        traceback.print_exc()
        return ChatResponse(
            reply=(
                "I encountered an error while processing your request. "
                "Please try again or contact support if the issue persists.\n\n"
                f"_Error: {str(exc)}_"
            ),
            mode=mode,
            sources=None,
            action_taken="error",
        )
