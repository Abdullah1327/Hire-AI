"""
services/cv_ranking_service.py
Ranks a list of CV objects against a job description using Groq LLM.

Supports BATCH evaluation — multiple CVs are sent to the LLM in a single
prompt so it can compare candidates against each other, not just the JD.
Batches of up to 5 CVs per call to stay within token limits.
"""
import os
import json
from groq import Groq
from dotenv import load_dotenv, find_dotenv
from sqlalchemy.orm import Session

# Load environment fresh from root .env
load_dotenv(find_dotenv(), override=True)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

BATCH_SIZE = 5  # Max CVs per LLM call (balances speed vs token limits)


def _score_batch(cv_texts: list[dict], job_description: str) -> list[dict]:
    """
    Send a batch of CVs to Groq in a SINGLE prompt so the LLM can
    evaluate and compare them against each other and the JD.

    cv_texts: [{"id": int, "text": str}, ...]
    Returns:  [{"id": int, "score": float, "summary": str,
                "candidate_name": str, "email": str}, ...]
    """
    # Build the multi-CV section
    cv_sections = []
    for i, cv in enumerate(cv_texts):
        cv_sections.append(
            f"--- CV #{cv['id']} ---\n{cv['text'][:2500]}\n--- END CV #{cv['id']} ---"
        )
    all_cvs = "\n\n".join(cv_sections)

    prompt = f"""You are an expert HR recruiter. You are evaluating {len(cv_texts)} candidate CVs against the same job description.

JOB DESCRIPTION:
{job_description}

CANDIDATE CVs:
{all_cvs}

INSTRUCTIONS:
1. Evaluate EACH CV against the job description.
2. Compare candidates relative to each other — the best match should score highest.
3. Extract the candidate's name and email from each CV if available.

Respond ONLY with a valid JSON array. Each element must have these exact keys:
[
  {{
    "id": <CV id number>,
    "score": <0-100 float — how well this CV matches the JD>,
    "summary": "<2-3 sentence summary of strengths and weaknesses>",
    "candidate_name": "<extracted full name or 'Unknown'>",
    "email": "<extracted email or ''>"
  }}
]

Return one object per CV, in the same order they were given. Respond with ONLY the JSON array, no other text."""

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=300 * len(cv_texts),  # ~300 tokens per CV result
        )
        raw = response.choices[0].message.content.strip()
        # Extract JSON block if wrapped in markdown
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        results = json.loads(raw)
        # Ensure we got a list
        if isinstance(results, dict):
            results = [results]
        return results
    except Exception as e:
        print(f"[CV Ranking] Batch scoring failed: {e}")
        # Return fallback scores for each CV in the batch
        return [
            {"id": cv["id"], "score": 0.0, "summary": f"Batch scoring failed: {e}",
             "candidate_name": "Unknown", "email": ""}
            for cv in cv_texts
        ]


def _score_single_cv(cv_text: str, job_description: str) -> dict:
    """
    Fallback: score a single CV (used when batch has only 1 CV).
    """
    results = _score_batch(
        [{"id": 0, "text": cv_text}], job_description
    )
    return results[0] if results else {
        "score": 0.0, "summary": "Scoring failed",
        "candidate_name": "Unknown", "email": ""
    }


def rank_cv_list(cvs: list, job_description: str, db: Session) -> list:
    """
    Score all CVs in batches, update DB records, return sorted list.
    CVs are sent in groups of BATCH_SIZE for efficient LLM evaluation.
    """
    # Build batch payloads
    cv_map = {cv.id: cv for cv in cvs}
    batches = []
    current_batch = []

    for cv in cvs:
        current_batch.append({"id": cv.id, "text": cv.raw_text or ""})
        if len(current_batch) >= BATCH_SIZE:
            batches.append(current_batch)
            current_batch = []
    if current_batch:
        batches.append(current_batch)

    print(f"[CV Ranking] Scoring {len(cvs)} CVs in {len(batches)} batch(es) of up to {BATCH_SIZE}")

    # Process each batch
    for batch in batches:
        results = _score_batch(batch, job_description)

        # Map results back to CV objects
        results_by_id = {}
        for r in results:
            rid = r.get("id")
            if rid is not None:
                results_by_id[rid] = r

        for item in batch:
            cv = cv_map.get(item["id"])
            if not cv:
                continue
            result = results_by_id.get(item["id"], {})
            cv.match_score    = result.get("score", 0.0)
            cv.summary        = result.get("summary", "")
            cv.candidate_name = result.get("candidate_name", cv.candidate_name)
            cv.email          = result.get("email", cv.email)
            # Auto-classify status
            if cv.match_score >= 70:
                cv.status = "shortlisted"
            elif cv.match_score < 50:
                cv.status = "rejected"
            else:
                cv.status = "review"
            db.add(cv)

    db.commit()
    # Return sorted by score descending
    return sorted(cvs, key=lambda c: (c.match_score or 0), reverse=True)
