"""
WhatsApp Channel Handler — Production (via Twilio)

Handles incoming WhatsApp messages from Twilio webhooks,
validates signatures, and sends replies via the Twilio API.

PDF Reference: Exercise 2.2 (pages 27-29)

Requires env vars:
  - TWILIO_ACCOUNT_SID
  - TWILIO_AUTH_TOKEN
  - TWILIO_WHATSAPP_NUMBER (e.g. 'whatsapp:+14155238886')
"""

import os
import logging
from datetime import datetime, timezone

from twilio.rest import Client
from twilio.request_validator import RequestValidator

logger = logging.getLogger(__name__)


class WhatsAppHandler:
    """WhatsApp intake and reply handler via Twilio."""

    def __init__(self):
        self.account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
        self.auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
        self.whatsapp_number = os.getenv("TWILIO_WHATSAPP_NUMBER", "")
        self._client = None
        self._validator = None

    @property
    def client(self) -> Client:
        if self._client is None:
            if not self.account_sid or not self.auth_token:
                raise RuntimeError(
                    "TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN must be set"
                )
            self._client = Client(self.account_sid, self.auth_token)
        return self._client

    @property
    def validator(self) -> RequestValidator:
        if self._validator is None:
            if not self.auth_token:
                raise RuntimeError("TWILIO_AUTH_TOKEN must be set")
            self._validator = RequestValidator(self.auth_token)
        return self._validator

    async def validate_webhook(self, request) -> bool:
        """Validate incoming Twilio webhook signature.

        Args:
            request: FastAPI Request object
        """
        signature = request.headers.get("X-Twilio-Signature", "")
        url = str(request.url)
        form_data = await request.form()
        params = dict(form_data)

        return self.validator.validate(url, params, signature)

    async def process_webhook(self, form_data: dict) -> dict:
        """Parse incoming WhatsApp message from Twilio webhook into normalized dict."""
        phone = form_data.get("From", "").replace("whatsapp:", "")

        return {
            "channel": "whatsapp",
            "channel_message_id": form_data.get("MessageSid", ""),
            "customer_phone": phone,
            "customer_name": form_data.get("ProfileName"),
            "content": form_data.get("Body", ""),
            "received_at": datetime.now(timezone.utc).isoformat(),
            "metadata": {
                "num_media": form_data.get("NumMedia", "0"),
                "profile_name": form_data.get("ProfileName"),
                "wa_id": form_data.get("WaId"),
                "status": form_data.get("SmsStatus"),
            },
        }

    async def send_message(self, to_phone: str, body: str) -> dict:
        """Send WhatsApp message via Twilio."""
        if not to_phone.startswith("whatsapp:"):
            to_phone = f"whatsapp:{to_phone}"

        message = self.client.messages.create(
            body=body,
            from_=self.whatsapp_number,
            to=to_phone,
        )

        logger.info(
            "WhatsApp sent to %s (sid=%s, status=%s)",
            to_phone, message.sid, message.status,
        )
        return {
            "channel_message_id": message.sid,
            "delivery_status": message.status,  # 'queued', 'sent', 'delivered', 'failed'
        }

    def format_response(self, response: str, max_length: int = 1600) -> list[str]:
        """Format and split response for WhatsApp (max 1600 chars per message)."""
        if len(response) <= max_length:
            return [response]

        messages = []
        while response:
            if len(response) <= max_length:
                messages.append(response)
                break

            # Find a good break point
            break_point = response.rfind(". ", 0, max_length)
            if break_point == -1:
                break_point = response.rfind(" ", 0, max_length)
            if break_point == -1:
                break_point = max_length

            messages.append(response[: break_point + 1].strip())
            response = response[break_point + 1 :].strip()

        return messages
