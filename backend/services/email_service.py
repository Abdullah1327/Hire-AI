"""
backend/services/email_service.py
Sends transactional emails using SMTP (stdlib smtplib).
No external pip dependencies required.

Configure via .env:
    SMTP_HOST     = smtp.gmail.com
    SMTP_PORT     = 587
    SMTP_USER     = your_email@gmail.com
    SMTP_PASSWORD = your_app_password
    SMTP_FROM     = HireAI HR <your_email@gmail.com>
"""
import os
import smtplib
import traceback
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(), override=True)


def _get_smtp_config() -> dict:
    return {
        "host":     os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "port":     int(os.getenv("SMTP_PORT", "587")),
        "user":     os.getenv("SMTP_USER", ""),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from":     os.getenv("SMTP_FROM", os.getenv("SMTP_USER", "noreply@hireai.com")),
    }


def send_interview_email(
    to_email: str,
    candidate_name: str,
    job_role: str,
    scheduled_at: str,
    interviewer: str,
    instructions: str = "",
    company_name: str = "HireAI Corp",
) -> bool:
    """
    Sends a professional HTML interview confirmation email to the candidate.

    Returns True on success, False on failure (errors are logged, not raised).
    """
    cfg = _get_smtp_config()

    if not cfg["user"] or not cfg["password"]:
        print("[EmailService] SMTP credentials not configured. Skipping email.")
        return False

    if not to_email or "@" not in to_email:
        print(f"[EmailService] Invalid candidate email: '{to_email}'. Skipping.")
        return False

    instructions_html = (
        f"<p><strong>📋 Instructions / Notes:</strong><br>{instructions}</p>"
        if instructions and instructions.lower() not in ("none", "skip", "n/a", "—", "-", "")
        else ""
    )

    html_body = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>Interview Confirmation</title>
      <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6fb; margin: 0; padding: 0; }}
        .wrapper {{ max-width: 620px; margin: 40px auto; background: #ffffff;
                   border-radius: 16px; overflow: hidden;
                   box-shadow: 0 8px 32px rgba(78,115,223,0.12); }}
        .header {{ background: linear-gradient(135deg, #4e73df 0%, #224add 100%);
                  padding: 36px 40px; text-align: center; color: white; }}
        .header h1 {{ margin: 0; font-size: 26px; font-weight: 700; letter-spacing: 0.5px; }}
        .header p  {{ margin: 8px 0 0; opacity: 0.9; font-size: 14px; }}
        .body      {{ padding: 36px 40px; color: #3a3b45; }}
        .greeting  {{ font-size: 18px; font-weight: 600; margin-bottom: 16px; }}
        .intro     {{ font-size: 15px; line-height: 1.7; color: #5a5c69; margin-bottom: 28px; }}
        .detail-box {{ background: #f8f9fc; border-radius: 12px;
                      border-left: 5px solid #4e73df; padding: 24px 28px;
                      margin-bottom: 28px; }}
        .detail-row {{ display: flex; align-items: flex-start;
                      margin-bottom: 14px; font-size: 15px; }}
        .detail-row:last-child {{ margin-bottom: 0; }}
        .label {{ font-weight: 700; min-width: 140px; color: #4e73df; }}
        .value  {{ color: #3a3b45; }}
        .note   {{ background: #fff8e1; border-radius: 10px; padding: 18px 22px;
                  border-left: 4px solid #f6c23e; font-size: 14px;
                  color: #5a5c69; margin-bottom: 28px; }}
        .footer {{ background: #f8f9fc; padding: 24px 40px; text-align: center;
                  font-size: 13px; color: #858796; }}
        .footer a {{ color: #4e73df; text-decoration: none; }}
      </style>
    </head>
    <body>
      <div class="wrapper">
        <div class="header">
          <h1>🎉 Interview Confirmation</h1>
          <p>{company_name} — Talent Acquisition Team</p>
        </div>
        <div class="body">
          <div class="greeting">Dear {candidate_name},</div>
          <p class="intro">
            We are pleased to inform you that your interview has been scheduled.
            Please review the details below and make sure to be available at the specified time.
          </p>

          <div class="detail-box">
            <div class="detail-row">
              <span class="label">📌 Position</span>
              <span class="value">{job_role}</span>
            </div>
            <div class="detail-row">
              <span class="label">📅 Date &amp; Time</span>
              <span class="value">{scheduled_at}</span>
            </div>
            <div class="detail-row">
              <span class="label">🧑‍💼 Interviewer</span>
              <span class="value">{interviewer}</span>
            </div>
          </div>

          {instructions_html}

          <div class="note">
            ⚠️ Please join the interview on time. If you need to reschedule or have
            any questions, reply to this email or contact our HR team directly.
          </div>

          <p style="font-size: 15px; color: #5a5c69; line-height: 1.7;">
            We look forward to speaking with you.<br>
            Best of luck! 🍀
          </p>
          <p style="font-size: 15px; font-weight: 600; color: #3a3b45;">
            Warm regards,<br>
            <span style="color: #4e73df;">HR Team — {company_name}</span>
          </p>
        </div>
        <div class="footer">
          This is an automated message from <a href="#">{company_name}</a>.
          Please do not reply directly to this email.
        </div>
      </div>
    </body>
    </html>
    """

    plain_text = (
        f"Dear {candidate_name},\n\n"
        f"Your interview has been scheduled.\n\n"
        f"Position:   {job_role}\n"
        f"Date/Time:  {scheduled_at}\n"
        f"Interviewer:{interviewer}\n"
        f"{('Instructions: ' + instructions) if instructions else ''}\n\n"
        f"Best regards,\nHR Team — {company_name}"
    )

    from email.header import Header
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(f"🎉 Interview Confirmation — {job_role} at {company_name}", "utf-8")
    msg["From"]    = cfg["from"]
    msg["To"]      = to_email

    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(cfg["host"], cfg["port"]) as server:
            server.ehlo()
            server.starttls()
            server.login(cfg["user"], cfg["password"])
            server.sendmail(cfg["from"], [to_email], msg.as_string())
        print(f"[EmailService] [SUCCESS] Interview email sent to {to_email}")
        return True
    except Exception as e:
        print(f"[EmailService] [FAILED] Failed to send email to {to_email}: {e}")
        import traceback
        traceback.print_exc()
        return False
