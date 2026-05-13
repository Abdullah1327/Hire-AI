"""
routes/task.py
Task management for HR productivity and reminders.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from backend.database.db import get_db
from backend.models.models import Task, User
from backend.schemas.schemas import TaskOut, TaskResponse
from backend.services.auth_service import get_current_user, require_hr

router = APIRouter(prefix="/tasks", tags=["Tasks"])

@router.get("/active", response_model=List[TaskOut])
def list_active_tasks(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """List all active (uncompleted) tasks for the HR user."""
    return db.query(Task).filter(
        Task.user_id == current_user.id,
        Task.is_completed == False
    ).order_by(Task.deadline.asc()).all()

@router.put("/{task_id}/respond")
def respond_to_task(
    task_id: int,
    payload: TaskResponse,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """Update task status based on user action (OK/Done or Snooze)."""
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if payload.action == "complete":
        task.is_completed = True
        db.commit()
        return {"message": "Task marked as completed"}
    
    elif payload.action == "snooze":
        # Snooze doesn't change the deadline, it just forces the worker to wait 
        # another 5 minutes before the next notification.
        # This is handled naturally by the worker updating last_notified_at.
        return {"message": "Task snoozed. You will be reminded again in 5 minutes."}
    
    raise HTTPException(status_code=400, detail="Invalid action")
