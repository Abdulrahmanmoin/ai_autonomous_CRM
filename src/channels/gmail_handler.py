"""
Gmail Channel Handler — Production

Handles Gmail push notifications via Pub/Sub, parses inbound emails
into normalized message dicts, and sends reply emails via the Gmail API.

PDF Reference: Exercise 2.2 (pages 24-27)

Requires:
  - Google Cloud project with Gmail API + Pub/Sub enabled
  - OAuth2 credentials JSON file path in GMAIL_CREDENTIALS_PATH env var
  - Service account or user credentials with gmail.modify scope
"""

import base64
import json
import os
import re
import logging
from datetime import datetime, timezone
from email.mime.text import MIMEText

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleAuthRequest

logger = logging.getLogger(__name__)



# Gmail category labels to skip
SKIP_LABELS = {
    "CATEGORY_PROMOTIONS",
    "CATEGORY_SOCIAL",
    "CATEGORY_UPDATES",
    "CATEGORY_FORUMS",
    "SPAM",
    "TRASH",
    "DRAFT",
    "SENT",
}

# Common marketing/noreply sender patterns
SKIP_SENDER_PATTERNS = [
    r"noreply@",
    r"no-reply@",
    r"no_reply@",
    r"donotreply@",
    r"notifications?@",
    r"newsletter@",
    r"marketing@",
    r"promo(tions)?@",
    r"updates?@",
    r"info@",
    r"support@.*\.(shopify|zendesk|freshdesk)",
    r"@mail\.google\.com$",
    r"@notifications\.google\.com$",
    r"@youtube\.com$",
    r"@facebookmail\.com$",
    r"@linkedin\.com$",
    r"@twitter\.com$",
    r"@pinterest\.com$",
    r"@medium\.com$",
    r"@quora\.com$",
    r"@github\.com$",
    r"@amazonses\.com$",
    r"@mailchimp\.com$",
    r"@sendgrid\.(net|com)$",
    r"mailer-daemon@",
]

# Subject line keywords that signal marketing/automated emails
SKIP_SUBJECT_KEYWORDS = [
    "unsubscribe",
    "confirm your email",
    "verify your email",
    "activate your account",
    "welcome to",
    "your weekly digest",
    "your daily digest",
    "newsletter",
    "special offer",
    "limited time",
    "% off",
    "deal of the day",
    "flash sale",
]


class GmailHandler:
    """Gmail intake and reply handler."""

    def __init__(self, credentials_path: str | None = None):
        self._credentials_path = credentials_path or os.getenv("GMAIL_CREDENTIALS_PATH")
        self._service = None
        self._processed_ids: set[str] = set()  # Track processed message IDs
        self._own_email = os.getenv("SMTP_USER", "").lower()
        self._skip_sender_re = re.compile(
            "|".join(SKIP_SENDER_PATTERNS), re.IGNORECASE
        )

    def _get_service(self):
        """Lazy-initialize the Gmail API service."""
        if self._service is not None:
            return self._service

        from googleapiclient.discovery import build

        if not self._credentials_path:
            raise RuntimeError(
                "GMAIL_CREDENTIALS_PATH not set. Provide path to OAuth2 credentials JSON."
            )

        credentials = Credentials.from_authorized_user_file(
            self._credentials_path,
            scopes=["https://www.googleapis.com/auth/gmail.modify"],
        )

        # Refresh token if expired
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(GoogleAuthRequest())

        self._service = build("gmail", "v1", credentials=credentials)
        return self._service

    async def setup_push_notifications(self, topic_name: str) -> dict:
        """Set up Gmail push notifications via Pub/Sub."""
        service = self._get_service()
        request_body = {
            "labelIds": ["INBOX"],
            "topicName": topic_name,
            "labelFilterAction": "include",
        }
        result = service.users().watch(userId="me", body=request_body).execute()
        logger.info("Gmail push notifications set up: %s", result)
        return result

    async def process_notification(self, pubsub_message: dict) -> list[dict]:
        """
        Process incoming Pub/Sub notification from Gmail.

        Instead of relying on the history API (which often returns 0 records),
        we list recent unread INBOX messages and process any we haven't seen.
        """
        # Decode the Pub/Sub data to confirm it's a valid Gmail notification
        msg_data = pubsub_message.get("message", {})
        if "data" in msg_data:
            decoded = base64.urlsafe_b64decode(msg_data["data"]).decode("utf-8")
            data = json.loads(decoded)
            logger.info("Gmail notification data: %s", data)

        service = self._get_service()

        # List recent unread messages in INBOX
        try:
            result = service.users().messages().list(
                userId="me",
                labelIds=["INBOX", "UNREAD"],
                maxResults=5,
            ).execute()
        except Exception as e:
            logger.error("Failed to list Gmail messages: %s", e)
            return []

        msg_list = result.get("messages", [])
        logger.info("Found %d unread INBOX messages", len(msg_list))

        if not msg_list:
            return []

        messages = []
        for msg_ref in msg_list:
            msg_id = msg_ref["id"]

            # Skip already-processed messages
            if msg_id in self._processed_ids:
                logger.info("Skipping already-processed message %s", msg_id)
                continue

            try:
                parsed = await self.get_message(msg_id)
                labels = set(parsed.get("metadata", {}).get("labels", []))

                # Skip non-primary categories (promotions, social, updates, forums, spam, etc.)
                blocked_labels = labels & SKIP_LABELS
                if blocked_labels:
                    logger.info("Skipping message %s — labels: %s", msg_id, blocked_labels)
                    self._processed_ids.add(msg_id)
                    continue

                # Skip emails from ourselves
                sender = (parsed.get("customer_email") or "").lower()
                if sender == self._own_email:
                    logger.info("Skipping self-sent email from %s", sender)
                    self._processed_ids.add(msg_id)
                    continue

                # Skip marketing/noreply senders
                if self._skip_sender_re.search(sender):
                    logger.info("Skipping marketing/noreply sender: %s", sender)
                    self._processed_ids.add(msg_id)
                    continue

                # Skip marketing-like subjects
                subject_lower = (parsed.get("subject") or "").lower()
                if any(kw in subject_lower for kw in SKIP_SUBJECT_KEYWORDS):
                    logger.info("Skipping marketing subject: %s", parsed.get("subject"))
                    self._processed_ids.add(msg_id)
                    continue

                # Check for List-Unsubscribe header (bulk/marketing emails have this)
                msg_headers = parsed.get("metadata", {}).get("headers", {})
                if msg_headers.get("List-Unsubscribe"):
                    logger.info("Skipping bulk email (has List-Unsubscribe): %s", sender)
                    self._processed_ids.add(msg_id)
                    continue

                messages.append(parsed)
                self._processed_ids.add(msg_id)

                # Mark as read so we don't process it again
                try:
                    service.users().messages().modify(
                        userId="me",
                        id=msg_id,
                        body={"removeLabelIds": ["UNREAD"]},
                    ).execute()
                    logger.info("Marked message %s as read", msg_id)
                except Exception as e:
                    logger.warning("Failed to mark message %s as read: %s", msg_id, e)

            except Exception as e:
                logger.error("Failed to parse message %s: %s", msg_id, e)
                self._processed_ids.add(msg_id)  # Don't retry broken messages

        return messages

    async def get_message(self, message_id: str) -> dict:
        """Fetch and parse a Gmail message into a normalized dict."""
        service = self._get_service()
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )

        headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
        body = self._extract_body(msg["payload"])

        return {
            "channel": "email",
            "channel_message_id": message_id,
            "customer_email": self._extract_email(headers.get("From", "")),
            "customer_name": self._extract_name(headers.get("From", "")),
            "subject": headers.get("Subject", ""),
            "content": body,
            "received_at": datetime.now(timezone.utc).isoformat(),
            "thread_id": msg.get("threadId"),
            "metadata": {
                "headers": {
                    "From": headers.get("From"),
                    "To": headers.get("To"),
                    "Date": headers.get("Date"),
                    "Message-ID": headers.get("Message-ID"),
                    "List-Unsubscribe": headers.get("List-Unsubscribe"),
                },
                "labels": msg.get("labelIds", []),
            },
        }

    def _extract_body(self, payload: dict) -> str:
        """Extract text body from email payload."""
        if "body" in payload and payload["body"].get("data"):
            return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8")

        if "parts" in payload:
            for part in payload["parts"]:
                if part["mimeType"] == "text/plain" and part.get("body", {}).get("data"):
                    return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8")

        return ""

    def _extract_email(self, from_header: str) -> str:
        """Extract email address from From header."""
        match = re.search(r"<(.+?)>", from_header)
        return match.group(1) if match else from_header.strip()

    def _extract_name(self, from_header: str) -> str | None:
        """Extract display name from From header."""
        match = re.match(r'^"?([^"<]+)"?\s*<', from_header)
        if match:
            return match.group(1).strip()
        return None

    async def send_reply(
        self,
        to_email: str,
        subject: str,
        body: str,
        thread_id: str | None = None,
    ) -> dict:
        """Send email reply via Gmail API."""
        service = self._get_service()

        message = MIMEText(body)
        message["to"] = to_email
        message["subject"] = f"Re: {subject}" if not subject.startswith("Re:") else subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        send_request = {"raw": raw}
        if thread_id:
            send_request["threadId"] = thread_id

        result = service.users().messages().send(userId="me", body=send_request).execute()

        logger.info("Email sent to %s (id=%s)", to_email, result["id"])
        return {
            "channel_message_id": result["id"],
            "delivery_status": "sent",
        }
