"""
E2E Tests for Milestone 7: Multi-Channel End-to-End Verification

Tests the full API pipeline for each channel (web form, email, WhatsApp),
cross-channel customer continuity, and metrics aggregation.

PDF Reference: Exercise 3.1 (pages 56-59)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from contextlib import asynccontextmanager
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────
# Shared Fixtures
# ─────────────────────────────────────────────

@pytest.fixture
def mock_kafka():
    producer = AsyncMock()
    producer.producer = MagicMock()
    producer.start = AsyncMock()
    producer.stop = AsyncMock()
    producer.publish = AsyncMock()
    return producer


class MockAsyncContextManager:
    """Helper for mocking async with pool.acquire() as conn."""
    def __init__(self, conn):
        self.conn = conn
    async def __aenter__(self):
        return self.conn
    async def __aexit__(self, *args):
        return False


@pytest.fixture
def mock_pool():
    """Mock asyncpg connection pool with configurable query results."""
    conn = AsyncMock()
    pool = MagicMock()
    pool.acquire.return_value = MockAsyncContextManager(conn)
    return pool, conn


@pytest.fixture
def app_client(mock_kafka, mock_pool):
    """Create a TestClient with full mocked backend (Kafka + DB)."""
    import src.api.main as api_module

    pool, conn = mock_pool

    @asynccontextmanager
    async def test_lifespan(app):
        api_module.kafka_producer = mock_kafka

        gmail = MagicMock()
        gmail.process_notification = AsyncMock(return_value=[])
        api_module.gmail_handler = gmail

        wa = MagicMock()
        wa.auth_token = ""
        wa.validate_webhook = AsyncMock(return_value=True)
        wa.process_webhook = AsyncMock(return_value={
            "channel": "whatsapp",
            "channel_message_id": "SM-e2e-test",
            "customer_phone": "+1555000111",
            "customer_name": "E2E WhatsApp User",
            "content": "E2E test message",
        })
        api_module.whatsapp_handler = wa

        from src.channels.web_form_handler import set_kafka_producer, set_db_queries
        set_kafka_producer(mock_kafka)
        mock_queries_mod = MagicMock()
        mock_queries_mod.get_pool = AsyncMock(return_value=pool)
        set_db_queries(mock_queries_mod)

        yield

    original = api_module.app.router.lifespan_context
    api_module.app.router.lifespan_context = test_lifespan

    with TestClient(app=api_module.app, raise_server_exceptions=False) as c:
        yield c, mock_kafka, api_module, pool, conn

    api_module.app.router.lifespan_context = original


# ─────────────────────────────────────────────
# TestWebFormChannel
# ─────────────────────────────────────────────

class TestWebFormChannel:
    """E2E tests for web form submission flow."""

    def test_form_submission_returns_ticket_id(self, app_client):
        """POST /support/submit with valid data returns ticket_id."""
        c, mock_kafka, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "Alice Johnson",
            "email": "alice@example.com",
            "subject": "Cannot login to dashboard",
            "category": "technical",
            "priority": "high",
            "message": "I have been unable to login since yesterday morning. I get a 500 error.",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "ticket_id" in data
        assert len(data["ticket_id"]) == 36  # UUID
        assert "Thank you" in data["message"]
        assert data["estimated_response_time"] is not None

    def test_form_submission_publishes_to_kafka(self, app_client):
        """Successful submission publishes normalized message to Kafka."""
        c, mock_kafka, *_ = app_client
        c.post("/support/submit", json={
            "name": "Bob Smith",
            "email": "bob@example.com",
            "subject": "Billing question about invoice",
            "category": "billing",
            "message": "I was charged twice for my subscription last month.",
        })
        mock_kafka.publish.assert_called_once()
        call_args = mock_kafka.publish.call_args
        assert call_args[0][0] == "fte.tickets.incoming"
        payload = call_args[0][1]
        assert payload["channel"] == "web_form"
        assert payload["customer_email"] == "bob@example.com"
        assert payload["customer_name"] == "Bob Smith"
        assert "charged twice" in payload["content"]

    def test_form_validation_missing_name(self, app_client):
        """Invalid input (name too short) returns 422."""
        c, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "A",
            "email": "a@b.com",
            "subject": "Valid subject",
            "category": "general",
            "message": "This is a valid message body.",
        })
        assert resp.status_code == 422

    def test_form_validation_invalid_email(self, app_client):
        c, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "Valid Name",
            "email": "not-an-email",
            "subject": "Valid subject",
            "category": "general",
            "message": "This is a valid message body.",
        })
        assert resp.status_code == 422

    def test_form_validation_short_subject(self, app_client):
        c, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "Valid Name",
            "email": "valid@email.com",
            "subject": "Hi",
            "category": "general",
            "message": "This is a valid message body.",
        })
        assert resp.status_code == 422

    def test_form_validation_short_message(self, app_client):
        c, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "Valid Name",
            "email": "valid@email.com",
            "subject": "Valid subject",
            "category": "general",
            "message": "Too short",
        })
        assert resp.status_code == 422

    def test_form_validation_invalid_category(self, app_client):
        c, *_ = app_client
        resp = c.post("/support/submit", json={
            "name": "Valid Name",
            "email": "valid@email.com",
            "subject": "Valid subject",
            "category": "nonexistent",
            "message": "This is a valid message body.",
        })
        assert resp.status_code == 422

    def test_form_validation_empty_body(self, app_client):
        c, *_ = app_client
        resp = c.post("/support/submit", json={})
        assert resp.status_code == 422

    def test_ticket_status_retrieval(self, app_client):
        """GET /support/ticket/{id} returns ticket data when found."""
        c, _, _, pool, conn = app_client
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)

        ticket_row = {
            "id": "ticket-uuid-001",
            "ticket_number": "TKT-20250301120000-0001",
            "conversation_id": "conv-uuid-001",
            "status": "open",
            "priority": "high",
            "created_at": now,
            "updated_at": now,
        }
        conn.fetchrow = AsyncMock(return_value=ticket_row)
        conn.fetch = AsyncMock(return_value=[
            {"role": "customer", "content": "Help me", "channel": "web_form", "created_at": now},
            {"role": "agent", "content": "Sure!", "channel": "web_form", "created_at": now},
        ])

        resp = c.get("/support/ticket/TKT-20250301120000-0001")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ticket_number"] == "TKT-20250301120000-0001"
        assert data["status"] == "open"
        assert data["priority"] == "high"
        assert len(data["messages"]) == 2

    def test_ticket_not_found(self, app_client):
        c, _, _, pool, conn = app_client
        conn.fetchrow = AsyncMock(return_value=None)
        resp = c.get("/support/ticket/nonexistent")
        assert resp.status_code == 404

    def test_form_all_categories_accepted(self, app_client):
        """All 5 valid categories are accepted."""
        c, mock_kafka, *_ = app_client
        for cat in ["general", "technical", "billing", "bug_report", "feedback"]:
            mock_kafka.publish.reset_mock()
            resp = c.post("/support/submit", json={
                "name": "Test User",
                "email": "test@test.com",
                "subject": f"Testing {cat} category",
                "category": cat,
                "message": "This is a test message for E2E validation.",
            })
            assert resp.status_code == 200, f"Category {cat} failed"

    def test_form_all_priorities_accepted(self, app_client):
        c, *_ = app_client
        for pri in ["low", "medium", "high"]:
            resp = c.post("/support/submit", json={
                "name": "Test User",
                "email": "test@test.com",
                "subject": f"Testing {pri} priority",
                "category": "general",
                "priority": pri,
                "message": "This is a test message for E2E validation.",
            })
            assert resp.status_code == 200, f"Priority {pri} failed"


# ─────────────────────────────────────────────
# TestEmailChannel
# ─────────────────────────────────────────────

class TestEmailChannel:
    """E2E tests for Gmail webhook processing."""

    def test_gmail_webhook_accepts_pubsub(self, app_client):
        """POST /webhooks/gmail with Pub/Sub format returns 200."""
        c, *_ = app_client
        resp = c.post("/webhooks/gmail", json={
            "message": {
                "data": "eyJoaXN0b3J5SWQiOiAiMTIzNDUifQ==",
                "messageId": "msg-001",
            },
            "subscription": "projects/flowcrm/subscriptions/gmail-push",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"

    def test_gmail_webhook_processes_notification(self, app_client):
        """Gmail handler is called and messages are published to Kafka."""
        c, mock_kafka, api_module, *_ = app_client
        api_module.gmail_handler.process_notification = AsyncMock(return_value=[{
            "channel": "email",
            "channel_message_id": "gmail-msg-001",
            "customer_email": "customer@company.com",
            "customer_name": "Customer Name",
            "subject": "Need help with API",
            "content": "I cannot authenticate with the API key provided.",
        }])

        resp = c.post("/webhooks/gmail", json={"historyId": "99999"})
        assert resp.status_code == 200

        mock_kafka.publish.assert_called_once()
        payload = mock_kafka.publish.call_args[0][1]
        assert payload["channel"] == "email"
        assert payload["customer_email"] == "customer@company.com"

    def test_gmail_webhook_empty_notification(self, app_client):
        """Empty notification (no new messages) still returns 200."""
        c, mock_kafka, api_module, *_ = app_client
        api_module.gmail_handler.process_notification = AsyncMock(return_value=[])

        resp = c.post("/webhooks/gmail", json={"historyId": "11111"})
        assert resp.status_code == 200
        mock_kafka.publish.assert_not_called()

    def test_gmail_webhook_invalid_json(self, app_client):
        c, *_ = app_client
        resp = c.post("/webhooks/gmail", content=b"not json",
                       headers={"content-type": "application/json"})
        assert resp.status_code == 400


# ─────────────────────────────────────────────
# TestWhatsAppChannel
# ─────────────────────────────────────────────

class TestWhatsAppChannel:
    """E2E tests for WhatsApp webhook processing."""

    def test_whatsapp_webhook_returns_twiml(self, app_client):
        """POST /webhooks/whatsapp returns TwiML XML response."""
        c, *_ = app_client
        resp = c.post("/webhooks/whatsapp", data={
            "From": "whatsapp:+1555000111",
            "Body": "I need help with my account",
            "MessageSid": "SM-e2e-001",
            "ProfileName": "John",
        })
        assert resp.status_code == 200
        assert "application/xml" in resp.headers["content-type"]
        assert "<Response>" in resp.text

    def test_whatsapp_webhook_publishes_to_kafka(self, app_client):
        """WhatsApp message is published to Kafka after parsing."""
        c, mock_kafka, *_ = app_client
        c.post("/webhooks/whatsapp", data={
            "From": "whatsapp:+1555000222",
            "Body": "Password reset please",
            "MessageSid": "SM-e2e-002",
        })
        mock_kafka.publish.assert_called_once()
        call_args = mock_kafka.publish.call_args
        assert call_args[0][0] == "fte.tickets.incoming"
        payload = call_args[0][1]
        assert payload["channel"] == "whatsapp"

    def test_whatsapp_webhook_rejects_invalid_signature(self, app_client):
        """When auth_token is set, invalid signature returns 403."""
        c, _, api_module, *_ = app_client
        old_token = api_module.whatsapp_handler.auth_token
        api_module.whatsapp_handler.auth_token = "real-secret"
        api_module.whatsapp_handler.validate_webhook = AsyncMock(return_value=False)

        resp = c.post("/webhooks/whatsapp", data={"Body": "test"})
        assert resp.status_code == 403

        api_module.whatsapp_handler.auth_token = old_token
        api_module.whatsapp_handler.validate_webhook = AsyncMock(return_value=True)

    def test_whatsapp_status_callback(self, app_client):
        """Delivery status callback updates message status."""
        c, _, api_module, *_ = app_client
        with patch("src.api.main.queries") as mock_queries:
            mock_queries.update_delivery_status = AsyncMock()
            resp = c.post("/webhooks/whatsapp/status", data={
                "MessageSid": "SM-e2e-003",
                "MessageStatus": "delivered",
            })
            assert resp.status_code == 200
            mock_queries.update_delivery_status.assert_called_once_with(
                "SM-e2e-003", "delivered"
            )


# ─────────────────────────────────────────────
# TestCrossChannelContinuity
# ─────────────────────────────────────────────

class TestCrossChannelContinuity:
    """E2E tests verifying customer identity persists across channels."""

    @patch("src.api.main.queries")
    def test_customer_found_after_webform_via_lookup(self, mock_queries, app_client):
        """A customer who submitted a web form can be found via /customers/lookup."""
        c, *_ = app_client

        # Step 1: Submit via web form
        resp = c.post("/support/submit", json={
            "name": "Cross-Channel User",
            "email": "cross@example.com",
            "subject": "Testing cross-channel",
            "category": "general",
            "message": "This submission should create a customer record.",
        })
        assert resp.status_code == 200

        # Step 2: Look up that customer by email
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-cross-001",
            "email": "cross@example.com",
            "name": "Cross-Channel User",
            "phone": None,
            "is_returning": True,
            "total_interactions": 1,
            "channels_used": ["email"],
        })
        resp = c.get("/customers/lookup?email=cross@example.com")
        assert resp.status_code == 200
        data = resp.json()
        assert data["email"] == "cross@example.com"
        assert data["customer_id"] == "cust-cross-001"

    @patch("src.api.main.queries")
    def test_customer_history_shows_multi_channel(self, mock_queries, app_client):
        """Customer history reflects interactions from multiple channels."""
        c, *_ = app_client
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-multi-001",
            "email": "multi@example.com",
            "name": "Multi Channel User",
            "phone": "+1555333444",
            "is_returning": True,
            "total_interactions": 5,
            "channels_used": ["email", "phone"],
        })
        resp = c.get("/customers/lookup?email=multi@example.com")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["channels_used"]) >= 2

    @patch("src.api.main.queries")
    def test_conversation_preserves_channel_context(self, mock_queries, app_client):
        """Conversation endpoint shows messages from different channels."""
        c, *_ = app_client
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-cross-001",
            "status": "in_progress",
            "channels_used": ["email", "whatsapp", "web_form"],
            "messages": [
                {"role": "customer", "content": "Help via email", "channel": "email",
                 "created_at": "2025-01-01T10:00:00"},
                {"role": "agent", "content": "Sure, how can I help?", "channel": "email",
                 "created_at": "2025-01-01T10:01:00"},
                {"role": "customer", "content": "Following up via WhatsApp", "channel": "whatsapp",
                 "created_at": "2025-01-01T12:00:00"},
            ],
            "message_count": 3,
        })
        resp = c.get("/conversations/conv-cross-001")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["channels_used"]) == 3
        assert data["messages"][0]["channel"] == "email"
        assert data["messages"][2]["channel"] == "whatsapp"


# ─────────────────────────────────────────────
# TestChannelMetrics
# ─────────────────────────────────────────────

class TestChannelMetrics:
    """E2E tests for the metrics aggregation endpoint."""

    @patch("src.api.main.queries")
    def test_metrics_returns_per_channel_data(self, mock_queries, app_client):
        """GET /metrics/channels returns aggregated data per channel."""
        c, *_ = app_client
        mock_queries.get_channel_metrics = AsyncMock(return_value=[
            {"channel": "email", "total_conversations": 120,
             "avg_sentiment": 0.72, "escalations": 8},
            {"channel": "whatsapp", "total_conversations": 85,
             "avg_sentiment": 0.81, "escalations": 3},
            {"channel": "web_form", "total_conversations": 45,
             "avg_sentiment": 0.65, "escalations": 5},
        ])
        resp = c.get("/metrics/channels")
        assert resp.status_code == 200
        data = resp.json()
        assert data["period_hours"] == 24
        assert len(data["channels"]) == 3
        channels = {ch["channel"] for ch in data["channels"]}
        assert channels == {"email", "whatsapp", "web_form"}

    @patch("src.api.main.queries")
    def test_metrics_custom_time_range(self, mock_queries, app_client):
        c, *_ = app_client
        mock_queries.get_channel_metrics = AsyncMock(return_value=[
            {"channel": "email", "total_conversations": 500,
             "avg_sentiment": 0.70, "escalations": 20},
        ])
        resp = c.get("/metrics/channels?hours=168")
        assert resp.status_code == 200
        data = resp.json()
        assert data["period_hours"] == 168
        mock_queries.get_channel_metrics.assert_called_once_with(hours=168)

    @patch("src.api.main.queries")
    def test_metrics_empty_period(self, mock_queries, app_client):
        c, *_ = app_client
        mock_queries.get_channel_metrics = AsyncMock(return_value=[])
        resp = c.get("/metrics/channels?hours=1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["channels"] == []

    def test_metrics_invalid_hours_rejected(self, app_client):
        c, *_ = app_client
        resp = c.get("/metrics/channels?hours=0")
        assert resp.status_code == 422
        resp = c.get("/metrics/channels?hours=999")
        assert resp.status_code == 422


# ─────────────────────────────────────────────
# TestHealthEndpoint
# ─────────────────────────────────────────────

class TestHealthEndpoint:
    """E2E tests for the health check endpoint."""

    @patch("src.api.main.queries")
    def test_health_check_structure(self, mock_queries, app_client):
        c, *_ = app_client
        mock_queries.get_pool = AsyncMock(side_effect=RuntimeError("no db"))
        resp = c.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "status" in data
        assert "version" in data
        assert "channels" in data
        assert "dependencies" in data
        assert set(data["channels"].keys()) == {"email", "whatsapp", "web_form"}
        assert set(data["dependencies"].keys()) == {"kafka", "database"}

    @patch("src.api.main.queries")
    def test_health_reports_kafka_up(self, mock_queries, app_client):
        c, *_ = app_client
        mock_queries.get_pool = AsyncMock(side_effect=RuntimeError("no db"))
        resp = c.get("/health")
        data = resp.json()
        assert data["dependencies"]["kafka"] is True
