"""
Simple async email sender using SMTP.

Sends AI-generated responses to customers after the worker processes their request.
Uses Gmail SMTP by default. Requires SMTP_USER and SMTP_PASSWORD in .env.
"""

import os
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import aiosmtplib

logger = logging.getLogger(__name__)

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "FlowCRM Support")


def is_configured() -> bool:
    """Check if SMTP credentials are set."""
    return bool(SMTP_USER and SMTP_PASSWORD)


async def send_response_email(
    to_email: str,
    customer_name: str | None,
    subject: str,
    response_body: str,
    ticket_number: str | None = None,
) -> bool:
    """Send the AI response to the customer via email.

    Returns True if sent successfully, False otherwise.
    """
    if not is_configured():
        logger.warning("SMTP not configured — skipping email to %s", to_email)
        return False

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
    msg["To"] = to_email
    msg["Subject"] = f"Re: {subject}" if not subject.startswith("Re:") else subject

    # Plain text version
    text_content = response_body
    if ticket_number:
        text_content += f"\n\n---\nTicket Reference: {ticket_number}"

    # HTML version
    greeting = f"Hi {customer_name}," if customer_name else "Hello,"
    html_body = response_body.replace("\n", "<br>")
    ticket_html = (
        f'<p style="color:#6b7280;font-size:12px;margin-top:24px;border-top:1px solid #e5e7eb;padding-top:12px;">'
        f"Ticket Reference: <strong>{ticket_number}</strong></p>"
        if ticket_number
        else ""
    )

    html_content = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px;">
        <div style="background:#4f46e5;color:white;padding:16px 24px;border-radius:8px 8px 0 0;">
            <h2 style="margin:0;font-size:18px;">FlowCRM Support</h2>
        </div>
        <div style="background:#ffffff;border:1px solid #e5e7eb;border-top:none;padding:24px;border-radius:0 0 8px 8px;">
            <p style="color:#374151;font-size:14px;line-height:1.6;">{html_body}</p>
            {ticket_html}
        </div>
        <p style="color:#9ca3af;font-size:11px;text-align:center;margin-top:16px;">
            This is an automated response from FlowCRM AI Support.
        </p>
    </div>
    """

    msg.attach(MIMEText(text_content, "plain"))
    msg.attach(MIMEText(html_content, "html"))

    try:
        await aiosmtplib.send(
            msg,
            hostname=SMTP_HOST,
            port=SMTP_PORT,
            username=SMTP_USER,
            password=SMTP_PASSWORD,
            start_tls=True,
        )
        logger.info("Response email sent to %s", to_email)
        return True
    except Exception as e:
        logger.error("Failed to send email to %s: %s", to_email, e)
        return False
