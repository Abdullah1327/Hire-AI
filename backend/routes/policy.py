"""
routes/policy.py
HR Policy CRUD + RAG ingestion trigger.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.database.db import get_db
from backend.models.models import Policy, User
from backend.schemas.schemas import PolicyCreate, PolicyOut
from backend.services.auth_service import get_current_user, require_hr

router = APIRouter(prefix="/policy", tags=["Policy"])


@router.post("/", response_model=PolicyOut)
def create_policy(
    payload: PolicyCreate,
    db: Session = Depends(get_db),
    hr_user: User = Depends(require_hr),
):
    """HR creates a new policy — also ingests it into the RAG vector store."""
    policy = Policy(
        title=payload.title,
        content=payload.content,
        category=payload.category,
        created_by=hr_user.email,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)

    # Ingest into ChromaDB for RAG retrieval (via LangGraph ingestion pipeline)
    try:
        from backend.langgraph_agents.rag.ingestion_graph import ingest_text
        ingest_text(
            text=f"Policy: {payload.title}\n\n{payload.content}",
            metadata={"source": "policy", "title": payload.title},
            doc_id=f"policy_{policy.id}",
        )
    except Exception as e:
        print(f"[RAG ingest warning] {e}")  # non-fatal

    return policy


@router.get("/", response_model=List[PolicyOut])
def list_policies(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(Policy).order_by(Policy.created_at.desc()).all()


@router.get("/{policy_id}", response_model=PolicyOut)
def get_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    return policy


@router.delete("/{policy_id}")
def delete_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    db.delete(policy)
    db.commit()
    return {"message": f"Policy {policy_id} deleted"}
