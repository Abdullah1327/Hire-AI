"""
routes/cv.py
CV upload, AI ranking vs job description, status updates.
Supports up to 50 PDFs per upload.
"""
import os
import io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Optional

from backend.database.db import get_db
from backend.models.models import CV, User
from backend.schemas.schemas import CVOut, CVRankRequest
from backend.services.auth_service import get_current_user, require_hr

router = APIRouter(prefix="/cv", tags=["CV"])

CV_DIR = os.getenv("CV_UPLOAD_PATH", "./uploaded_cvs")
os.makedirs(CV_DIR, exist_ok=True)


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract plain text from a PDF byte stream using pdfplumber."""
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as e:
        return f"[Text extraction failed: {e}]"


@router.post("/upload", response_model=List[CVOut])
async def upload_cvs(
    job_role: str = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """HR uploads up to 50 PDF CVs for a given job role."""
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 CVs per upload")

    results = []
    for file in files:
        content = await file.read()
        raw_text = extract_text_from_pdf(content)

        # Save file to disk
        save_path = os.path.join(CV_DIR, file.filename)
        with open(save_path, "wb") as f:
            f.write(content)

        cv = CV(
            file_name=file.filename,
            job_role=job_role,
            raw_text=raw_text,
            status="new",
        )
        db.add(cv)
        db.commit()
        db.refresh(cv)
        results.append(cv)

    return results


@router.post("/rank", response_model=List[CVOut])
def rank_cvs(
    payload: CVRankRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    """
    AI ranks CVs against a job description using Groq LLM.
    If cv_ids is None, all CVs in DB are ranked.
    Updates match_score and summary in the database.
    """
    from backend.services.cv_ranking_service import rank_cv_list
    query = db.query(CV)
    if payload.cv_ids:
        query = query.filter(CV.id.in_(payload.cv_ids))
    cvs = query.all()

    if not cvs:
        raise HTTPException(status_code=404, detail="No CVs found")

    updated = rank_cv_list(cvs, payload.job_description, db)
    return updated


@router.get("/all", response_model=List[CVOut])
def list_cvs(
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    return db.query(CV).order_by(CV.created_at.desc()).all()


@router.put("/{cv_id}/status")
def update_cv_status(
    cv_id: int,
    status: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_hr),
):
    cv = db.query(CV).filter(CV.id == cv_id).first()
    if not cv:
        raise HTTPException(status_code=404, detail="CV not found")
    cv.status = status
    db.commit()
    return {"message": f"CV {cv_id} status updated to {status}"}
