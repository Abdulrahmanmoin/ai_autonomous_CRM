"""
Tests for Milestone 3: Unified Message Processor & Metrics Collector

Tests cover:
- UnifiedMessageProcessor: message flow, customer resolution, conversation
  management, agent execution, error handling, metrics publishing
- MetricsCollector: event processing, DB writes, stats tracking
"""

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from collections import defaultdict

from src.workers.message_processor import (
    UnifiedMessageProcessor,
    VALID_CHANNELS,
    APOLOGY_MESSAGES,
    MAX_HISTORY_MESSAGES,
)
from src.workers.metrics_collector import MetricsCollector, SUMMARY_INTERVAL


# ─────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────

@pytest.fixture
def mock_producer():
    p = AsyncMock()
    p.publish = AsyncMock()
    p.start = AsyncMock()
    p.stop = AsyncMock()
    return p


@pytest.fixture
def mock_consumer():
    c = AsyncMock()
    c.start = AsyncMock()
    c.stop = AsyncMock()
    c.consume = AsyncMock()
    return c


@pytest.fixture
def processor(mock_producer, mock_consumer):
    return UnifiedMessageProcessor(producer=mock_producer, consumer=mock_consumer)


@pytest.fixture
def sample_email_message():
    return {
        "channel": "email",
        "content": "I need help with my subscription",
        "customer_email": "alice@example.com",
        "customer_name": "Alice Johnson",
        "subject": "Subscription Help",
        "message_id": "ext-msg-001",
    }


@pytest.fixture
def sample_whatsapp_message():
    return {
        "channel": "whatsapp",
        "content": "How do I reset my password?",
        "customer_phone": "+1234567890",
        "customer_name": "Bob",
    }


@pytest.fixture
def sample_webform_message():
    return {
        "channel": "web_form",
        "content": "My dashboard is loading slowly",
        "customer_email": "carol@example.com",
        "customer_name": "Carol Davis",
    }


# Mock agent result
class MockRunItem:
    def model_dump(self):
        return {
            "type": "tool_call_item",
            "raw_item": {"name": "search_knowledge_base", "call_id": "call_123"},
        }


class MockRunResult:
    def __init__(self, output="I can help with that!", items=None):
        self.final_output = output
        self.new_items = items or [MockRunItem()]


# ─────────────────────────────────────────────
# TestUnifiedMessageProcessor
# ─────────────────────────────────────────────

class TestUnifiedMessageProcessor:
    """Tests for the UnifiedMessageProcessor class."""

    def test_init_defaults(self):
        proc = UnifiedMessageProcessor()
        assert proc.producer is None
        assert proc.consumer is None
        assert proc._running is False

    def test_init_with_deps(self, mock_producer, mock_consumer):
        proc = UnifiedMessageProcessor(producer=mock_producer, consumer=mock_consumer)
        assert proc.producer is mock_producer
        assert proc.consumer is mock_consumer

    def test_valid_channels(self):
        assert VALID_CHANNELS == {"email", "whatsapp", "web_form"}

    def test_apology_messages_per_channel(self):
        for ch in VALID_CHANNELS:
            assert ch in APOLOGY_MESSAGES
            assert len(APOLOGY_MESSAGES[ch]) > 10

    # ── resolve_customer ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_resolve_customer_email(self, mock_queries, processor, sample_email_message):
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-001",
            "email": "alice@example.com",
            "name": "Alice Johnson",
            "phone": None,
            "is_returning": False,
            "total_interactions": 0,
            "channels_used": ["email"],
        })
        result = await processor.resolve_customer(sample_email_message, "email")
        assert result["customer_id"] == "cust-001"
        mock_queries.identify_customer.assert_called_once_with(
            email="alice@example.com", phone=None, name="Alice Johnson", channel="email"
        )

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_resolve_customer_whatsapp(self, mock_queries, processor, sample_whatsapp_message):
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-002",
            "email": "whatsapp:+1234567890",
            "name": "Bob",
            "phone": "+1234567890",
            "is_returning": True,
            "total_interactions": 5,
            "channels_used": ["phone"],
        })
        result = await processor.resolve_customer(sample_whatsapp_message, "whatsapp")
        assert result["customer_id"] == "cust-002"
        mock_queries.identify_customer.assert_called_once_with(
            email=None, phone="+1234567890", name="Bob", channel="whatsapp"
        )

    # ── get_or_create_conversation ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_get_or_create_conversation(self, mock_queries, processor):
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "conv-001", "status": "new", "is_new": True,
        })
        result = await processor.get_or_create_conversation("cust-001", "email", {})
        assert result["conversation_id"] == "conv-001"
        assert result["is_new"] is True

    # ── store_message ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_store_inbound_message(self, mock_queries, processor):
        mock_queries.add_message = AsyncMock(return_value="msg-001")
        msg_id = await processor.store_message(
            conversation_id="conv-001", channel="email",
            direction="inbound", role="customer", content="Help me",
            channel_message_id="ext-001",
        )
        assert msg_id == "msg-001"
        mock_queries.add_message.assert_called_once_with(
            conversation_id="conv-001", role="customer", content="Help me",
            channel="email", direction="inbound", latency_ms=None,
            tool_calls=None, channel_message_id="ext-001",
            delivery_status="received",
        )

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_store_outbound_message(self, mock_queries, processor):
        mock_queries.add_message = AsyncMock(return_value="msg-002")
        msg_id = await processor.store_message(
            conversation_id="conv-001", channel="email",
            direction="outbound", role="agent", content="I can help!",
            latency_ms=500, tool_calls=[{"name": "search_knowledge_base"}],
        )
        assert msg_id == "msg-002"
        call_kwargs = mock_queries.add_message.call_args[1]
        assert call_kwargs["delivery_status"] == "delivered"
        assert call_kwargs["latency_ms"] == 500

    # ── load_conversation_history ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_load_conversation_history(self, mock_queries, processor):
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-001",
            "messages": [
                {"role": "customer", "content": "Hello"},
                {"role": "agent", "content": "Hi there!"},
                {"role": "customer", "content": "I need help"},
            ],
        })
        history = await processor.load_conversation_history("conv-001")
        assert len(history) == 3
        assert history[0] == {"role": "user", "content": "Hello"}
        assert history[1] == {"role": "assistant", "content": "Hi there!"}
        assert history[2] == {"role": "user", "content": "I need help"}

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_load_conversation_history_error(self, mock_queries, processor):
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "error": "Conversation not found",
        })
        history = await processor.load_conversation_history("nonexistent")
        assert history == []

    # ── process_message full flow ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.Runner")
    @patch("src.workers.message_processor.create_agent")
    @patch("src.workers.message_processor.queries")
    async def test_process_message_full_flow(
        self, mock_queries, mock_create_agent, mock_runner,
        processor, sample_email_message
    ):
        # Setup mocks
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-001", "email": "alice@example.com",
            "name": "Alice Johnson", "phone": None,
            "is_returning": False, "total_interactions": 0, "channels_used": ["email"],
        })
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "conv-001", "status": "new", "is_new": True,
        })
        mock_queries.add_message = AsyncMock(return_value="msg-001")
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-001",
            "messages": [{"role": "customer", "content": "I need help with my subscription"}],
        })

        mock_agent = MagicMock()
        mock_create_agent.return_value = mock_agent
        mock_runner.run = AsyncMock(return_value=MockRunResult())

        # Execute
        await processor.process_message("fte.tickets.incoming", sample_email_message)

        # Verify customer resolution
        mock_queries.identify_customer.assert_called_once()

        # Verify conversation created
        mock_queries.get_or_create_conversation.assert_called_once_with("cust-001", "email")

        # Verify inbound + outbound messages stored (2 calls)
        assert mock_queries.add_message.call_count == 2

        # Verify agent was created with correct channel
        mock_create_agent.assert_called_once_with(channel="email")

        # Verify Runner.run() called
        mock_runner.run.assert_called_once()

        # Verify metrics published
        processor.producer.publish.assert_called_once()
        metrics_call = processor.producer.publish.call_args
        assert metrics_call[0][0] == "fte.metrics"
        assert metrics_call[0][1]["event_type"] == "message_processed"

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.Runner")
    @patch("src.workers.message_processor.create_agent")
    @patch("src.workers.message_processor.queries")
    async def test_process_message_whatsapp(
        self, mock_queries, mock_create_agent, mock_runner,
        processor, sample_whatsapp_message
    ):
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-002", "email": "whatsapp:+1234567890",
            "name": "Bob", "phone": "+1234567890",
            "is_returning": True, "total_interactions": 5, "channels_used": ["phone"],
        })
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "conv-002", "status": "in_progress", "is_new": False,
        })
        mock_queries.add_message = AsyncMock(return_value="msg-002")
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-002",
            "messages": [{"role": "customer", "content": "How do I reset my password?"}],
        })
        mock_create_agent.return_value = MagicMock()
        mock_runner.run = AsyncMock(return_value=MockRunResult("Go to Settings > Reset Password"))

        await processor.process_message("fte.tickets.incoming", sample_whatsapp_message)

        mock_create_agent.assert_called_once_with(channel="whatsapp")
        assert mock_queries.add_message.call_count == 2

    # ── Invalid / edge cases ──

    @pytest.mark.asyncio
    async def test_process_message_empty_content(self, processor):
        """Empty content should be skipped without error."""
        msg = {"channel": "email", "content": "", "customer_email": "x@x.com"}
        await processor.process_message("fte.tickets.incoming", msg)
        # No exception, no publish calls
        processor.producer.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_message_whitespace_content(self, processor):
        msg = {"channel": "email", "content": "   ", "customer_email": "x@x.com"}
        await processor.process_message("fte.tickets.incoming", msg)
        processor.producer.publish.assert_not_called()

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_process_message_invalid_channel_defaults_to_webform(
        self, mock_queries, processor
    ):
        """Invalid channel should default to web_form."""
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-003", "email": "x@x.com", "name": None,
            "phone": None, "is_returning": False, "total_interactions": 0,
            "channels_used": [],
        })
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "conv-003", "status": "new", "is_new": True,
        })
        mock_queries.add_message = AsyncMock(return_value="msg-003")
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-003", "messages": [],
        })

        with patch("src.workers.message_processor.Runner") as mock_runner, \
             patch("src.workers.message_processor.create_agent") as mock_create:
            mock_create.return_value = MagicMock()
            mock_runner.run = AsyncMock(return_value=MockRunResult())

            msg = {"channel": "sms", "content": "Help me", "customer_email": "x@x.com"}
            await processor.process_message("fte.tickets.incoming", msg)

            mock_create.assert_called_once_with(channel="web_form")

    # ── Error handling ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_handle_error_publishes_escalation_and_dlq(
        self, mock_queries, processor, sample_email_message
    ):
        mock_queries.add_message = AsyncMock(return_value="msg-err")
        customer = {"customer_id": "cust-001", "name": "Alice"}
        conversation = {"conversation_id": "conv-001"}
        error = ValueError("Agent failed")

        await processor.handle_error(
            sample_email_message, error, "email", customer, conversation
        )

        # Should publish to escalations + DLQ = 2 calls, plus apology stored
        assert processor.producer.publish.call_count == 2
        escalation_call = processor.producer.publish.call_args_list[0]
        assert escalation_call[0][0] == "fte.escalations"
        assert escalation_call[0][1]["error"] == "Agent failed"

        dlq_call = processor.producer.publish.call_args_list[1]
        assert dlq_call[0][0] == "fte.dlq"

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.queries")
    async def test_handle_error_stores_apology(
        self, mock_queries, processor, sample_email_message
    ):
        mock_queries.add_message = AsyncMock(return_value="msg-apology")
        customer = {"customer_id": "cust-001", "name": "Alice"}
        conversation = {"conversation_id": "conv-001"}

        await processor.handle_error(
            sample_email_message, RuntimeError("boom"), "email", customer, conversation
        )

        # Apology message stored
        mock_queries.add_message.assert_called_once()
        call_kwargs = mock_queries.add_message.call_args[1]
        assert call_kwargs["role"] == "agent"
        assert call_kwargs["direction"] == "outbound"

    @pytest.mark.asyncio
    async def test_handle_error_no_conversation(self, processor, sample_email_message):
        """Error handling without a conversation should not fail."""
        await processor.handle_error(
            sample_email_message, RuntimeError("boom"), "email", None, None
        )
        # Only escalation + DLQ, no apology store
        assert processor.producer.publish.call_count == 2

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.Runner")
    @patch("src.workers.message_processor.create_agent")
    @patch("src.workers.message_processor.queries")
    async def test_process_message_agent_error_triggers_handle_error(
        self, mock_queries, mock_create_agent, mock_runner, processor
    ):
        """When the agent raises, handle_error should be called."""
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "cust-001", "email": "x@x.com", "name": None,
            "phone": None, "is_returning": False, "total_interactions": 0,
            "channels_used": [],
        })
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "conv-001", "status": "new", "is_new": True,
        })
        mock_queries.add_message = AsyncMock(return_value="msg-001")
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "conv-001",
            "messages": [{"role": "customer", "content": "help"}],
        })
        mock_create_agent.return_value = MagicMock()
        mock_runner.run = AsyncMock(side_effect=RuntimeError("LLM unavailable"))

        msg = {"channel": "email", "content": "help", "customer_email": "x@x.com"}
        await processor.process_message("fte.tickets.incoming", msg)

        # Should have published escalation + DLQ
        assert processor.producer.publish.call_count >= 2

    # ── Tool call extraction ──

    @pytest.mark.asyncio
    @patch("src.workers.message_processor.Runner")
    @patch("src.workers.message_processor.create_agent")
    @patch("src.workers.message_processor.queries")
    async def test_tool_calls_extracted_from_result(
        self, mock_queries, mock_create_agent, mock_runner, processor
    ):
        mock_queries.identify_customer = AsyncMock(return_value={
            "customer_id": "c1", "email": "a@b.com", "name": None,
            "phone": None, "is_returning": False, "total_interactions": 0,
            "channels_used": [],
        })
        mock_queries.get_or_create_conversation = AsyncMock(return_value={
            "conversation_id": "cv1", "status": "new", "is_new": True,
        })
        mock_queries.add_message = AsyncMock(return_value="m1")
        mock_queries.get_conversation_context = AsyncMock(return_value={
            "conversation_id": "cv1",
            "messages": [{"role": "customer", "content": "help"}],
        })
        mock_create_agent.return_value = MagicMock()

        # Result with 2 tool calls
        item1 = MagicMock()
        item1.model_dump.return_value = {
            "type": "tool_call_item",
            "raw_item": {"name": "search_knowledge_base", "call_id": "c1"},
        }
        item2 = MagicMock()
        item2.model_dump.return_value = {
            "type": "tool_call_item",
            "raw_item": {"name": "create_ticket", "call_id": "c2"},
        }
        mock_runner.run = AsyncMock(return_value=MockRunResult("Done", [item1, item2]))

        msg = {"channel": "email", "content": "help", "customer_email": "a@b.com"}
        await processor.process_message("fte.tickets.incoming", msg)

        # Outbound message should have tool_calls
        outbound_call = mock_queries.add_message.call_args_list[1]  # second call = outbound
        assert outbound_call[1]["tool_calls"] is not None
        assert len(outbound_call[1]["tool_calls"]) == 2

        # Metrics should report 2 tool calls
        metrics_event = processor.producer.publish.call_args[0][1]
        assert metrics_event["tool_calls_count"] == 2


# ─────────────────────────────────────────────
# TestMetricsCollector
# ─────────────────────────────────────────────

class TestMetricsCollector:
    """Tests for the MetricsCollector class."""

    def test_init_defaults(self):
        collector = MetricsCollector()
        assert collector.consumer is None
        assert collector._running is False
        assert collector._event_count == 0

    def test_init_with_consumer(self, mock_consumer):
        collector = MetricsCollector(consumer=mock_consumer)
        assert collector.consumer is mock_consumer

    @pytest.mark.asyncio
    @patch("src.workers.metrics_collector.queries")
    async def test_process_metric_writes_latency(self, mock_queries):
        mock_queries.record_metric = AsyncMock(return_value="metric-001")
        collector = MetricsCollector()

        event = {
            "event_type": "message_processed",
            "channel": "email",
            "customer_id": "cust-001",
            "conversation_id": "conv-001",
            "latency_ms": 1500,
            "tool_calls_count": 3,
            "success": True,
        }
        await collector.process_metric("fte.metrics", event)

        # Should write latency + tool_calls = 2 record_metric calls
        assert mock_queries.record_metric.call_count == 2
        latency_call = mock_queries.record_metric.call_args_list[0]
        assert latency_call[1]["metric_name"] == "response_latency_ms"
        assert latency_call[1]["metric_value"] == 1500.0
        assert latency_call[1]["channel"] == "email"

    @pytest.mark.asyncio
    @patch("src.workers.metrics_collector.queries")
    async def test_process_metric_no_tool_calls(self, mock_queries):
        mock_queries.record_metric = AsyncMock(return_value="metric-002")
        collector = MetricsCollector()

        event = {
            "event_type": "message_processed",
            "channel": "whatsapp",
            "latency_ms": 800,
            "tool_calls_count": 0,
            "success": True,
        }
        await collector.process_metric("fte.metrics", event)

        # Only latency, no tool_calls metric
        assert mock_queries.record_metric.call_count == 1

    @pytest.mark.asyncio
    @patch("src.workers.metrics_collector.queries")
    async def test_stats_tracking(self, mock_queries):
        mock_queries.record_metric = AsyncMock(return_value="m1")
        collector = MetricsCollector()

        for i in range(5):
            await collector.process_metric("fte.metrics", {
                "event_type": "message_processed",
                "channel": "email",
                "latency_ms": 1000 + i * 100,
                "tool_calls_count": 2,
                "success": True,
            })

        stats = collector.get_stats()
        assert stats["total_events"] == 5
        assert stats["channels"]["email"]["count"] == 5
        assert stats["channels"]["email"]["total_tool_calls"] == 10
        assert stats["channels"]["email"]["errors"] == 0

    @pytest.mark.asyncio
    @patch("src.workers.metrics_collector.queries")
    async def test_stats_multi_channel(self, mock_queries):
        mock_queries.record_metric = AsyncMock(return_value="m1")
        collector = MetricsCollector()

        await collector.process_metric("fte.metrics", {
            "channel": "email", "latency_ms": 100, "tool_calls_count": 1, "success": True,
        })
        await collector.process_metric("fte.metrics", {
            "channel": "whatsapp", "latency_ms": 200, "tool_calls_count": 0, "success": False,
        })

        stats = collector.get_stats()
        assert stats["total_events"] == 2
        assert "email" in stats["channels"]
        assert "whatsapp" in stats["channels"]
        assert stats["channels"]["whatsapp"]["errors"] == 1

    @pytest.mark.asyncio
    @patch("src.workers.metrics_collector.queries")
    async def test_process_metric_error_doesnt_crash(self, mock_queries):
        mock_queries.record_metric = AsyncMock(side_effect=RuntimeError("DB error"))
        collector = MetricsCollector()

        # Should not raise
        await collector.process_metric("fte.metrics", {
            "channel": "email", "latency_ms": 100, "tool_calls_count": 0, "success": True,
        })
        assert collector._event_count == 0  # not incremented on error

    @pytest.mark.asyncio
    async def test_start_creates_consumer(self, mock_consumer):
        collector = MetricsCollector(consumer=mock_consumer)
        mock_consumer.consume = AsyncMock()

        await collector.start()
        assert collector._running is True
        mock_consumer.start.assert_called_once()
        mock_consumer.consume.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop(self, mock_consumer):
        collector = MetricsCollector(consumer=mock_consumer)
        collector._running = True

        await collector.stop()
        assert collector._running is False
        mock_consumer.stop.assert_called_once()

    def test_log_summary(self):
        """Summary logging should not raise even with zero counts."""
        collector = MetricsCollector()
        collector._stats["email"]["count"] = 0
        collector._log_summary()  # should not raise

    def test_get_stats_empty(self):
        collector = MetricsCollector()
        stats = collector.get_stats()
        assert stats["total_events"] == 0
        assert stats["channels"] == {}
