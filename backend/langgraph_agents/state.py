"""
backend/langgraph_agents/state.py

Shared state TypedDicts for the HR LangGraph multi-agent system.

HRAgentState flows through the master supervisor graph and all domain
sub-graphs.  db_session is typed as Any because SQLAlchemy Session is
not JSON-serialisable — we never enable LangGraph checkpointing so this
is safe.
"""
from typing import Any, Optional
from typing_extensions import TypedDict


class HRAgentState(TypedDict):
    # ── Input ────────────────────────────────────────────────────────
    message:      str          # raw user message
    mode:         str          # "chatbot" | "agent"
    user_id:      int
    user_role:    str          # "hr" | "employee"
    user_name:    str
    user_email:   str
    user_dept:    Optional[str]
    user_emp_id:  Optional[str]
    db_session:   Any          # SQLAlchemy Session (non-serialisable, no checkpointing)

    # ── Routing ──────────────────────────────────────────────────────
    intent:       Optional[str]    # classified intent key
    intent_data:  Optional[dict]   # structured params extracted by Groq

    # ── Multi-turn conversation flow ──────────────────────────────────
    flow:         Optional[str]    # "leave" | "complaint" | "interview" | "reminder"
    flow_step:    Optional[str]    # current field name being collected
    flow_data:    Optional[dict]   # accumulated answers
    flow_flags:   Optional[dict]   # misc per-flow flags (e.g. limit_checked)

    # ── Output ───────────────────────────────────────────────────────
    reply:        Optional[str]
    action_taken: Optional[str]
    sources:      Optional[list]


# ── RAG pipeline states ───────────────────────────────────────────────

class IngestionState(TypedDict):
    text:       str
    metadata:   dict
    doc_id:     str
    chunks:     list          # list[str]
    embeddings: list          # list[list[float]]
    num_chunks: int


class RetrievalState(TypedDict):
    query:           str
    query_embedding: list          # list[float]
    contexts:        list          # list[str]
    metadatas:       list          # list[dict]
    answer:          str
    sources:         list          # list[str]
