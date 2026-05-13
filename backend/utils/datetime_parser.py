"""
backend/utils/datetime_parser.py
Shared LLM-powered natural language datetime parser using Groq.
Used by the conversation manager (interview, reminder, task flows).
"""
import os
import json
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv, find_dotenv


def parse_natural_datetime(text: str) -> Optional[datetime]:
    """
    Uses Groq LLM to parse any natural language date/time string.
    Returns a datetime object or None if parsing fails.
    
    Examples:
        "tomorrow at 3 PM"     -> datetime(2026, 4, 18, 15, 0, 0)
        "next Monday at 10 AM" -> datetime(...)
        "April 25th at 11:00"  -> datetime(...)
    """
    load_dotenv(find_dotenv(), override=True)
    now_local = datetime.now()

    current_time_context = (
        f"Reference Time (Local): {now_local.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        "Important: Calculate the target datetime RELATIVE to this local reference time. "
        "Return the 'datetime' in ISO 8601 format (YYYY-MM-DDTHH:MM:SS) in local time."
    )

    try:
        from groq import Groq
        import httpx
        api_key = os.getenv("GROQ_API_KEY")
        model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        client  = Groq(api_key=api_key, http_client=httpx.Client())

        prompt = (
            f"{current_time_context}\n\n"
            "Parse the user's date/time description into an exact datetime.\n"
            "Respond ONLY with a JSON object with 'datetime' (ISO 8601: YYYY-MM-DDTHH:MM:SS) "
            "and a short 'reasoning' field.\n\n"
            f"User Input: '{text}'"
        )

        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_format={"type": "json_object"},
        )
        result = json.loads(resp.choices[0].message.content)
        raw_dt = result.get("datetime")
        if raw_dt:
            return datetime.fromisoformat(raw_dt)
    except Exception as e:
        print(f"[datetime_parser] Error: {e}")

    return None
