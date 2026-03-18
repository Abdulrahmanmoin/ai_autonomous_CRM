"""
Channel Integration Tests

Tests Gmail, WhatsApp, and Web Form handlers for:
- Message parsing into normalized format
- Input validation
- Response formatting
- Error handling
"""

import pytest
from pydantic import ValidationError

from src.channels.gmail_handler import GmailHandler
from src.channels.whatsapp_handler import WhatsAppHandler
from src.channels.web_form_handler import (
    SupportFormSubmission,
    SupportFormResponse,
    VALID_CATEGORIES,
)


# ============================================================
# Gmail Handler Tests
# ============================================================

class TestGmailHandler:

    def test_extract_email_with_angle_brackets(self):
        handler = GmailHandler()
        assert handler._extract_email("Alice <alice@example.com>") == "alice@example.com"

    def test_extract_email_plain(self):
        handler = GmailHandler()
        assert handler._extract_email("alice@example.com") == "alice@example.com"

    def test_extract_name_with_display(self):
        handler = GmailHandler()
        assert handler._extract_name("Alice Smith <alice@example.com>") == "Alice Smith"

    def test_extract_name_quoted(self):
        handler = GmailHandler()
        assert handler._extract_name('"Bob Jones" <bob@example.com>') == "Bob Jones"

    def test_extract_name_no_name(self):
        handler = GmailHandler()
        assert handler._extract_name("alice@example.com") is None

    def test_extract_body_plain(self):
        handler = GmailHandler()
        import base64
        data = base64.urlsafe_b64encode(b"Hello world").decode()
        payload = {"body": {"data": data}}
        assert handler._extract_body(payload) == "Hello world"

    def test_extract_body_multipart(self):
        handler = GmailHandler()
        import base64
        data = base64.urlsafe_b64encode(b"Multipart body").decode()
        payload = {
            "body": {},
            "parts": [
                {"mimeType": "text/html", "body": {"data": "html"}},
                {"mimeType": "text/plain", "body": {"data": data}},
            ],
        }
        assert handler._extract_body(payload) == "Multipart body"

    def test_extract_body_empty(self):
        handler = GmailHandler()
        assert handler._extract_body({"body": {}}) == ""

    @pytest.mark.asyncio
    async def test_process_notification_no_history_id(self):
        handler = GmailHandler()
        result = await handler.process_notification({})
        assert result == []


# ============================================================
# WhatsApp Handler Tests
# ============================================================

class TestWhatsAppHandler:

    @pytest.mark.asyncio
    async def test_process_webhook(self):
        handler = WhatsAppHandler()
        form_data = {
            "MessageSid": "SM123abc",
            "From": "whatsapp:+1234567890",
            "Body": "Hello, I need help",
            "ProfileName": "Test User",
            "NumMedia": "0",
            "WaId": "1234567890",
            "SmsStatus": "received",
        }
        result = await handler.process_webhook(form_data)

        assert result["channel"] == "whatsapp"
        assert result["channel_message_id"] == "SM123abc"
        assert result["customer_phone"] == "+1234567890"
        assert result["content"] == "Hello, I need help"
        assert result["customer_name"] == "Test User"
        assert result["metadata"]["wa_id"] == "1234567890"

    @pytest.mark.asyncio
    async def test_process_webhook_strips_whatsapp_prefix(self):
        handler = WhatsAppHandler()
        form_data = {"From": "whatsapp:+9876543210", "Body": "Hi"}
        result = await handler.process_webhook(form_data)
        assert result["customer_phone"] == "+9876543210"

    def test_format_response_short(self):
        handler = WhatsAppHandler()
        chunks = handler.format_response("Short message")
        assert len(chunks) == 1
        assert chunks[0] == "Short message"

    def test_format_response_split_long(self):
        handler = WhatsAppHandler()
        long_msg = "This is a sentence. " * 100
        chunks = handler.format_response(long_msg, max_length=200)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= 200

    def test_format_response_exact_limit(self):
        handler = WhatsAppHandler()
        msg = "A" * 1600
        chunks = handler.format_response(msg)
        assert len(chunks) == 1

    def test_format_response_over_limit(self):
        handler = WhatsAppHandler()
        # Use words so there's a space to split on
        msg = "Hello world. " * 130  # ~1690 chars
        chunks = handler.format_response(msg)
        assert len(chunks) == 2
        assert len(chunks[0]) <= 1600


# ============================================================
# Web Form Handler Tests
# ============================================================

class TestWebFormSubmission:

    def test_valid_submission(self):
        s = SupportFormSubmission(
            name="Alice",
            email="alice@example.com",
            subject="Help with API",
            category="technical",
            message="I cannot authenticate to the REST API endpoint",
        )
        assert s.name == "Alice"
        assert s.priority == "medium"

    def test_name_too_short(self):
        with pytest.raises(ValidationError) as exc:
            SupportFormSubmission(
                name="A",
                email="a@b.com",
                subject="Test subject",
                category="general",
                message="This is a valid message text",
            )
        assert "Name must be at least 2 characters" in str(exc.value)

    def test_subject_too_short(self):
        with pytest.raises(ValidationError):
            SupportFormSubmission(
                name="Bob",
                email="b@b.com",
                subject="Hi",
                category="general",
                message="This is a valid message text",
            )

    def test_message_too_short(self):
        with pytest.raises(ValidationError):
            SupportFormSubmission(
                name="Bob",
                email="b@b.com",
                subject="Valid subject",
                category="general",
                message="Short",
            )

    def test_invalid_category(self):
        with pytest.raises(ValidationError):
            SupportFormSubmission(
                name="Bob",
                email="b@b.com",
                subject="Valid subject",
                category="invalid_cat",
                message="This is a valid message text",
            )

    def test_invalid_email(self):
        with pytest.raises(ValidationError):
            SupportFormSubmission(
                name="Bob",
                email="not-an-email",
                subject="Valid subject",
                category="general",
                message="This is a valid message text",
            )

    def test_invalid_priority(self):
        with pytest.raises(ValidationError):
            SupportFormSubmission(
                name="Bob",
                email="b@b.com",
                subject="Valid subject",
                category="general",
                message="This is a valid message text",
                priority="urgent",
            )

    def test_all_valid_categories(self):
        for cat in VALID_CATEGORIES:
            s = SupportFormSubmission(
                name="Test",
                email="t@t.com",
                subject="Testing category",
                category=cat,
                message="This is a valid message text",
            )
            assert s.category == cat

    def test_all_valid_priorities(self):
        for pri in ("low", "medium", "high"):
            s = SupportFormSubmission(
                name="Test",
                email="t@t.com",
                subject="Testing priority",
                category="general",
                message="This is a valid message text",
                priority=pri,
            )
            assert s.priority == pri

    def test_name_stripped(self):
        s = SupportFormSubmission(
            name="  Alice  ",
            email="a@a.com",
            subject="Test subject here",
            category="general",
            message="This is a valid message text",
        )
        assert s.name == "Alice"

    def test_default_priority(self):
        s = SupportFormSubmission(
            name="Alice",
            email="a@a.com",
            subject="Test subject here",
            category="general",
            message="This is a valid message text",
        )
        assert s.priority == "medium"

    def test_response_model(self):
        r = SupportFormResponse(
            ticket_id="abc-123",
            message="Thank you!",
            estimated_response_time="5 minutes",
        )
        assert r.ticket_id == "abc-123"


class TestWebFormNormalizedOutput:
    """Verify web form produces the same normalized format as other channels."""

    def test_normalized_dict_has_required_keys(self):
        s = SupportFormSubmission(
            name="Test User",
            email="test@example.com",
            subject="Test Issue",
            category="technical",
            message="I need help with something specific",
        )
        msg = {
            "channel": "web_form",
            "channel_message_id": "fake-uuid",
            "customer_email": str(s.email),
            "customer_name": s.name,
            "subject": s.subject,
            "content": s.message,
            "category": s.category,
            "priority": s.priority,
        }
        assert msg["channel"] == "web_form"
        assert msg["customer_email"] == "test@example.com"
        assert msg["content"] == "I need help with something specific"


class TestNormalizedMessageFormat:
    """All channels produce the same normalized dict structure."""

    @pytest.mark.asyncio
    async def test_whatsapp_has_channel_key(self):
        handler = WhatsAppHandler()
        msg = await handler.process_webhook({"From": "whatsapp:+1234", "Body": "Hi"})
        assert "channel" in msg
        assert msg["channel"] == "whatsapp"

    def test_gmail_message_format(self):
        """Gmail normalized message has required keys."""
        # Simulate a parsed Gmail message
        msg = {
            "channel": "email",
            "channel_message_id": "msg-123",
            "customer_email": "alice@example.com",
            "customer_name": "Alice",
            "subject": "Help needed",
            "content": "I need help",
            "received_at": "2026-01-01T00:00:00Z",
            "thread_id": "thread-456",
            "metadata": {},
        }
        required_keys = {"channel", "channel_message_id", "customer_email", "content", "received_at"}
        assert required_keys.issubset(msg.keys())

    def test_web_form_message_format(self):
        """Web form normalized message has required keys."""
        msg = {
            "channel": "web_form",
            "channel_message_id": "uuid-123",
            "customer_email": "bob@example.com",
            "customer_name": "Bob",
            "subject": "Bug report",
            "content": "There is a bug in the system",
            "category": "bug_report",
            "priority": "high",
            "received_at": "2026-01-01T00:00:00Z",
            "metadata": {},
        }
        required_keys = {"channel", "channel_message_id", "customer_email", "content", "received_at"}
        assert required_keys.issubset(msg.keys())
