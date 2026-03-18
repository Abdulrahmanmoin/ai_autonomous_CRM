"""
Tests for Milestone 4: FastAPI Service Layer

Tests cover:
- Health check endpoint
- Gmail webhook endpoint
- WhatsApp webhook + status callback
- Conversation lookup endpoint
- Customer lookup endpoint
- Channel metrics endpoint
- Web form router inclusion
- CORS middleware
- Lifespan startup/shutdown
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────
# Patch globals before importing app
# ─────────────────────────────────────────────

@pytest.fixture
def mock_kafka():
    producer = AsyncMock()
    producer.producer = MagicMock()  # non-None means "connected"
    producer.start = AsyncMock()
    producer.stop = AsyncMock()
    producer.publish = AsyncMock()
    return producer


@pytest.fixture
def client(mock_kafka):
    """Create a test client with mocked dependencies."""
    import src.api.main as api_module
    from contextlib import asynccontextmanager

    # Replace the lifespan to avoid real Kafka/DB connections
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
            "channel": "whatsapp", "customer_phone": "+1", "content": "Hi",
        })
        api_module.whatsapp_handler = wa

        from src.channels.web_form_handler import set_kafka_producer, set_db_queries
        set_kafka_producer(mock_kafka)
        set_db_queries(None)

        yield

    original_lifespan = api_module.app.router.lifespan_context
    api_module.app.router.lifespan_context = test_lifespan

    with TestClient(app=api_module.app, raise_server_exceptions=False) as c:
        yield c, mock_kafka, api_module

    api_module.app.router.lifespan_context = original_lifespan


# ─────────────────────────────────────────────
# Health Check
# ─────────────────────────────────────────────

class TestHealthCheck:
    @patch("src.api.main.queries")
    def test_health_returns_200(self, mock_queries, client):
        c, mock_kafka, _ = client
        mock_queries.get_pool = AsyncMock()
        pool_mock = AsyncMock()
        conn_mock = AsyncMock()
        conn_mock.fetchval = AsyncMock(return_value=1)
        pool_mock.acquire.return_value.__aenter__ = AsyncMock(return_value=conn_mock)
        pool_mock.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_queries.get_pool.return_value = pool_mock

        resp = c.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["version"] == "1.0.0"
        assert "channels" in data
        assert data["channels"]["email"] is True
        assert data["channels"]["whatsapp"] is True
        assert data["channels"]["web_form"] is True

    @patch("src.api.main.queries")
    def test_health_shows_kafka_status(self, mock_queries, client):
        c, mock_kafka, _ = client
        mock_queries.get_pool = AsyncMock(side_effect=RuntimeError("no db"))
        resp = c.get("/health")
        data = resp.json()
        assert data["dependencies"]["kafka"] is True  # producer.producer is not None

    @patch("src.api.main.queries")
    def test_health_degraded_when_db_down(self, mock_queries, client):
        c, _, _ = client
        mock_queries.get_pool = AsyncMock(side_effect=RuntimeError("no db"))
        resp = c.get("/health")
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["dependencies"]["database"] is False


# ─────────────────────────────────────────────
# Gmail Webhook
# ─────────────────────────────────────────────

class TestGmailWebhook:
    def test_gmail_webhook_accepts_post(self, client):
        c, _, _ = client
        resp = c.post("/webhooks/gmail", json={"historyId": "12345"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"

    def test_gmail_webhook_invalid_json(self, client):
        c, _, _ = client
        resp = c.post(
            "/webhooks/gmail",
            content=b"not json",
            headers={"content-type": "application/json"},
        )
        assert resp.status_code == 400

    def test_gmail_webhook_empty_body(self, client):
        c, _, _ = client
        resp = c.post("/webhooks/gmail", json={})
        assert resp.status_code == 200  # accepted even with no historyId


# ─────────────────────────────────────────────
# WhatsApp Webhook
# ─────────────────────────────────────────────

class TestWhatsAppWebhook:
    def test_whatsapp_webhook_returns_twiml(self, client):
        c, _, api_module = client
        resp = c.post(
            "/webhooks/whatsapp",
            data={"From": "whatsapp:+1234567890", "Body": "Hello", "MessageSid": "SM123"},
        )
        assert resp.status_code == 200
        assert "application/xml" in resp.headers["content-type"]
        assert "<Response>" in resp.text

    def test_whatsapp_webhook_signature_validation_skipped_in_dev(self, client):
        c, _, api_module = client
        resp = c.post("/webhooks/whatsapp", data={"Body": "Hi"})
        assert resp.status_code == 200

    def test_whatsapp_webhook_rejects_invalid_signature(self, client):
        c, _, api_module = client
        old_token = api_module.whatsapp_handler.auth_token
        api_module.whatsapp_handler.auth_token = "real-token"
        api_module.whatsapp_handler.validate_webhook = AsyncMock(return_value=False)
        resp = c.post("/webhooks/whatsapp", data={"Body": "Hi"})
        assert resp.status_code == 403
        # Restore
        api_module.whatsapp_handler.auth_token = old_token
        api_module.whatsapp_handler.validate_webhook = AsyncMock(return_value=True)


class TestWhatsAppStatusCallback:
    @patch("src.api.main.queries")
    def test_status_callback_updates_delivery(self, mock_queries, client):
        c, _, _ = client
        mock_queries.update_delivery_status = AsyncMock()
        resp = c.post(
            "/webhooks/whatsapp/status",
            data={"MessageSid": "SM123", "MessageStatus": "delivered"},
        )
        assert resp.status_code == 200
        mock_queries.update_delivery_status.assert_called_once_with("SM123", "delivered")

    @patch("src.api.main.queries")
    def test_status_callback_empty_data(self, mock_queries, client):
        c, _, _ = client
        mock_queries.update_delivery_status = AsyncMock()
        resp = c.post("/webhooks/whatsapp/status", data={})
        assert resp.status_code == 200
        mock_queries.update_delivery_status.assert_not_called()


# ─────────────────────────────────────────────
# Conversation Endpoint
# ─────────────────────────────────────────────

class TestConversationEndpoint:
    @patch("src.api.main.queries")
    def test_get_conversation(self, mock_queries, client):
        c, _, _ = client
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-001",
            "status": "in_progress",
            "channels_used": ["email"],
            "messages": [
                {"role": "customer", "content": "Help", "created_at": "2025-01-01T00:00:00"},
                {"role": "agent", "content": "Sure!", "created_at": "2025-01-01T00:01:00"},
            ],
            "message_count": 2,
        })
        resp = c.get("/conversations/conv-001")
        assert resp.status_code == 200
        data = resp.json()
        assert data["conversation_id"] == "conv-001"
        assert len(data["messages"]) == 2

    @patch("src.api.main.queries")
    def test_get_conversation_not_found(self, mock_queries, client):
        c, _, _ = client
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "error": "Conversation not found: xyz",
        })
        resp = c.get("/conversations/xyz")
        assert resp.status_code == 404


# ─────────────────────────────────────────────
# Customer Lookup
# ─────────────────────────────────────────────

class TestCustomerLookup:
    @patch("src.api.main.queries")
    def test_lookup_by_email(self, mock_queries, client):
        c, _, _ = client
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-001",
            "email": "alice@example.com",
            "name": "Alice",
            "phone": None,
            "is_returning": True,
            "total_interactions": 10,
            "channels_used": ["email"],
        })
        resp = c.get("/customers/lookup?email=alice@example.com")
        assert resp.status_code == 200
        assert resp.json()["customer_id"] == "cust-001"

    def test_lookup_no_params(self, client):
        c, _, _ = client
        resp = c.get("/customers/lookup")
        assert resp.status_code == 400

    @patch("src.api.main.queries")
    def test_lookup_by_phone(self, mock_queries, client):
        c, _, _ = client
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-002",
            "email": "whatsapp:+1234",
            "name": "Bob",
            "phone": "+1234",
            "is_returning": False,
            "total_interactions": 0,
            "channels_used": ["phone"],
        })
        resp = c.get("/customers/lookup?phone=%2B1234")
        assert resp.status_code == 200
        assert resp.json()["customer_id"] == "cust-002"


# ─────────────────────────────────────────────
# Channel Metrics
# ─────────────────────────────────────────────

class TestChannelMetrics:
    @patch("src.api.main.queries")
    def test_metrics_default_24h(self, mock_queries, client):
        c, _, _ = client
        mock_queries.get_channel_metrics = AsyncMock(return_value=[
            {"channel": "email", "total_conversations": 50, "avg_sentiment": 0.7, "escalations": 3},
            {"channel": "whatsapp", "total_conversations": 30, "avg_sentiment": 0.8, "escalations": 1},
        ])
        resp = c.get("/metrics/channels")
        assert resp.status_code == 200
        data = resp.json()
        assert data["period_hours"] == 24
        assert len(data["channels"]) == 2

    @patch("src.api.main.queries")
    def test_metrics_custom_hours(self, mock_queries, client):
        c, _, _ = client
        mock_queries.get_channel_metrics = AsyncMock(return_value=[])
        resp = c.get("/metrics/channels?hours=48")
        assert resp.status_code == 200
        assert resp.json()["period_hours"] == 48

    def test_metrics_invalid_hours(self, client):
        c, _, _ = client
        resp = c.get("/metrics/channels?hours=0")
        assert resp.status_code == 422  # validation error


# ─────────────────────────────────────────────
# Web Form Router Inclusion
# ─────────────────────────────────────────────

class TestWebFormRouterInclusion:
    def test_support_submit_endpoint_exists(self, client):
        c, _, _ = client
        # POST without body should get 422 (validation) not 404
        resp = c.post("/support/submit", json={})
        assert resp.status_code == 422  # Pydantic validation, not 404

    def test_support_ticket_endpoint_exists(self, client):
        c, _, _ = client
        # Should get 503 (db not available) not 404
        resp = c.get("/support/ticket/some-id")
        assert resp.status_code == 503


# ─────────────────────────────────────────────
# CORS Middleware
# ─────────────────────────────────────────────

class TestCORSMiddleware:
    def test_cors_headers_present(self, client):
        c, _, _ = client
        resp = c.options(
            "/health",
            headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
        )
        assert "access-control-allow-origin" in resp.headers


# ─────────────────────────────────────────────
# App Configuration
# ─────────────────────────────────────────────

class TestAppConfiguration:
    def test_app_title(self):
        from src.api.main import app
        assert "FlowCRM" in app.title

    def test_app_version(self):
        from src.api.main import app
        assert app.version == "1.0.0"

    def test_routes_registered(self):
        from src.api.main import app
        paths = [r.path for r in app.routes]
        assert "/health" in paths
        assert "/webhooks/gmail" in paths
        assert "/webhooks/whatsapp" in paths
        assert "/webhooks/whatsapp/status" in paths
        assert "/conversations/{conversation_id}" in paths
        assert "/customers/lookup" in paths
        assert "/metrics/channels" in paths
        assert "/support/submit" in paths
        assert "/support/ticket/{ticket_id}" in paths
