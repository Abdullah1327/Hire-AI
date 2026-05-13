"""
backend/main.py
FastAPI entry point. Initializes DB, mounts routes, and seeds RAG.
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv, find_dotenv

from contextlib import asynccontextmanager
from backend.database.db import engine, Base
from backend.routes import (
    auth, leave, attendance, complaint,
    interview, cv, notification, policy, chat, offer, task, reminder
)
from backend.langgraph_agents.rag.ingestion_graph import ingest_default_policies

load_dotenv()

from apscheduler.schedulers.asyncio import AsyncIOScheduler

# Initialize schedule so lifespan can start it
scheduler = AsyncIOScheduler()

# ── Lifespan ───────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handles startup and shutdown events."""
    # Startup logic
    print("[Startup] Initializing Database...")
    Base.metadata.create_all(bind=engine)
    
    try:
        print("[Startup] Seeding default HR policies...")
        ingest_default_policies()
    except Exception as e:
        print(f"[Error during startup] {e}")
        
    # Start scheduler correctly so it doesn't get ignored in lifespan
    print("[Startup] Starting APScheduler...")
    scheduler.start()
        
    yield
    # Shutdown logic (if any)
    print("[Shutdown] Cleaning up...")
    scheduler.shutdown()


from backend.database.db import SessionLocal
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from backend.models.models import Reminder, Interview, User, NotificationType
from backend.services.notification_service import create_notification

async def reminder_job():
    """
    APScheduler job — runs every minute.

    Reminder timing (per spec):
      • First alert fires 1 hour before the deadline (when now >= remind_at).
      • Repeats every 15 minutes while status is 'triggered'.
      • If HR clicks Snooze, status becomes 'snoozed' and snooze_until is set
        to now + 15 min; we re-trigger once snooze_until has passed.
      • Stops entirely once is_done=True or the deadline has passed.
    """
    db: Session = SessionLocal()
    try:
        now = datetime.now()

        active = db.query(Reminder).filter(Reminder.is_done == False).all()

        for r in active:
            # Auto-complete expired reminders to clean up the UI
            if r.deadline and now > r.deadline:
                r.is_done = True
                r.status  = "completed"
                db.commit()
                continue

            should_trigger = False

            # First trigger: when now >= remind_at (= deadline - 1h)
            if r.status == "pending" and now >= r.remind_at:
                should_trigger = True

            # Repeat every 15 minutes once triggered
            elif r.status == "triggered":
                if r.last_notified:
                    elapsed = (now - r.last_notified).total_seconds()
                    if elapsed >= 900:   # 15 minutes
                        should_trigger = True
                else:
                    should_trigger = True   # safety fallback

            # Re-trigger after snooze expires
            elif r.status == "snoozed":
                if r.snooze_until and now >= r.snooze_until:
                    should_trigger = True

            if should_trigger:
                print(f"[Scheduler] Triggering reminder #{r.id}: {r.task}")
                r.status        = "triggered"
                r.last_notified = now
                r.snooze_until  = None
                db.commit()

    finally:
        db.close()

scheduler.add_job(reminder_job, 'interval', minutes=1)


async def interview_reminder_job():
    """
    APScheduler job that runs every minute.
    Checks for interviews starting within the next 30 minutes
    and sends a DB notification to the HR user who scheduled it
    if they haven't been notified yet (uses the linked Reminder record).
    """
    db: Session = SessionLocal()
    try:
        now  = datetime.now()
        soon = now + timedelta(minutes=31)  # look 31 mins ahead

        # Find all scheduled (not yet started) interviews
        upcoming = (
            db.query(Interview)
            .filter(Interview.status == "scheduled")
            .all()
        )

        for iv in upcoming:
            try:
                iv_dt = datetime.strptime(iv.scheduled_at, "%Y-%m-%d %H:%M")
            except ValueError:
                try:
                    iv_dt = datetime.fromisoformat(iv.scheduled_at)
                except Exception:
                    continue

            # Is it within the 30-min window and in the future?
            if now <= iv_dt <= soon:
                # Check if there is already a triggered Reminder for this interview
                reminder_task_prefix = f"Interview with {iv.candidate_name}"
                existing_reminder = (
                    db.query(Reminder)
                    .filter(
                        Reminder.task.like(f"%{reminder_task_prefix}%"),
                        Reminder.status == "triggered",
                        Reminder.is_done == False,
                    )
                    .first()
                )
                # Only send a direct notification if reminder hasn't fired yet
                if not existing_reminder:
                    # Notify all HR users
                    hr_users = db.query(User).filter(User.role == "hr").all()
                    for hr in hr_users:
                        # Avoid duplicate notifications
                        already_notified = (
                            db.query(Reminder)
                            .filter(
                                Reminder.user_id == hr.id,
                                Reminder.task.like(f"%{reminder_task_prefix}%"),
                                Reminder.status == "triggered",
                            )
                            .first()
                        )
                        if not already_notified:
                            create_notification(
                                db, hr.id,
                                title=f"⏰ Interview Reminder — {iv.candidate_name}",
                                message=(
                                    f"Upcoming interview in ~30 minutes!\n"
                                    f"Candidate:   {iv.candidate_name}\n"
                                    f"Role:        {iv.job_role}\n"
                                    f"Interviewer: {iv.interviewer or 'TBD'}\n"
                                    f"Time:        {iv_dt.strftime('%I:%M %p')}\n"
                                    f"Notes:       {iv.notes or 'None'}"
                                ),
                                ntype=NotificationType.interview,
                            )
                    print(f"[Scheduler] Interview reminder sent for: {iv.candidate_name} at {iv.scheduled_at}")
    finally:
        db.close()


scheduler.add_job(interview_reminder_job, 'interval', minutes=1)

# ── FastAPI App ──────────────────────────────────────────────────
app = FastAPI(
    title="AI-Powered HR Automation API",
    description="Backend API for Agentic RAG HR System",
    version="1.0.0",
    lifespan=lifespan
)

# ── CORS ─────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routes ───────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(leave.router)
app.include_router(attendance.router)
app.include_router(complaint.router)
app.include_router(interview.router)
app.include_router(cv.router)
app.include_router(notification.router)
app.include_router(policy.router)
app.include_router(chat.router)
app.include_router(offer.router)
app.include_router(task.router)
app.include_router(reminder.router)

@app.get("/")
def read_root():
    return {"status": "online", "message": "HR Automation API is running"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.1.0.1", port=5000)
