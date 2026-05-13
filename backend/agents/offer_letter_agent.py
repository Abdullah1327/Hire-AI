"""
agents/offer_letter_agent.py
Generates a professional HR offer letter using Groq LLM.
Returns clean plain-text content suitable for PDF rendering.

⚠️  DEPRECATED — superseded by backend/langgraph_agents/graphs/offer_letter_graph.py
    All active traffic (chat + REST /offer/generate) now flows through the
    LangGraph offer_letter_graph. This file is kept for reference only.
"""
import os
from groq import Groq
from dotenv import load_dotenv, find_dotenv
from sqlalchemy.orm import Session
from backend.models.models import User, OfferLetter, NotificationType
from backend.services.notification_service import create_notification

load_dotenv(find_dotenv(), override=True)


def _get_groq_client():
    load_dotenv(find_dotenv(), override=True)
    import httpx
    api_key = os.getenv("GROQ_API_KEY")
    model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    return Groq(api_key=api_key, http_client=httpx.Client()), model


def run(intent_data: dict, user: User, db: Session) -> dict:
    """
    Expected intent_data:
      candidate_name : str
      job_role       : str
      salary         : str
      start_date     : str
    """
    candidate_name = intent_data.get("candidate_name", "Valued Candidate")
    job_role       = intent_data.get("job_role", "Associate")
    salary         = intent_data.get("salary", "Competitive Salary")
    start_date     = intent_data.get("start_date", "TBD")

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
        client, model = _get_groq_client()
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=1200,
        )
        offer_text = resp.choices[0].message.content.strip()

        # Save to OfferLetter table
        offer_record = OfferLetter(
            candidate_name=candidate_name,
            job_role=job_role,
            salary=salary,
            content=offer_text,
            created_by=user.email,
        )
        db.add(offer_record)
        db.commit()
        db.refresh(offer_record)

        # Notify the HR user
        create_notification(
            db, user.id,
            title="Offer Letter Generated",
            message=f"Offer letter for {candidate_name} ({job_role}) has been generated. ID: #{offer_record.id}",
            ntype=NotificationType.offer,
        )

        return {
            "reply": (
                f"Offer letter for **{candidate_name}** ({job_role}) has been generated "
                f"and saved. Offer ID: #{offer_record.id}\n\n"
                f"The HR team can download it as a PDF from the Offer Letters page."
            ),
            "action_taken": f"offer_generated:id={offer_record.id}:candidate={candidate_name}",
            "offer_content": offer_text,
            "offer_id": offer_record.id,
        }

    except Exception as e:
        return {
            "reply": f"Failed to generate offer letter: {str(e)}",
            "action_taken": "error",
        }
