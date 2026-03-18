"""
Transition Test Suite — Milestone 5

Validates that production tools behave identically to incubation MCP tools.
Two test classes:
  1. TestTransitionFromIncubation — edge cases from incubation discoveries
  2. TestToolMigration — tools work same as MCP versions
"""

import json
import pytest
import asyncio

from src.agent.tools import (
    analyze_sentiment,
    create_ticket,
    identify_customer,
    search_knowledge_base,
    send_response,
    escalate_to_human,
    get_conversation_context,
    update_ticket_status,
    ALL_TOOLS,
)
from src.agent.formatters import format_response, format_escalation_response
from src.agent.customer_success_agent import create_agent


# Helper to invoke a function_tool with a dict of args
async def invoke(tool, args: dict) -> dict:
    raw = await tool.on_invoke_tool(None, json.dumps(args))
    return json.loads(raw)


# ============================================================
# TestTransitionFromIncubation
# Edge cases discovered during incubation
# ============================================================

class TestTransitionFromIncubation:
    """Edge cases from incubation discoveries (specs/edge-cases.md)."""

    @pytest.mark.asyncio
    async def test_edge_case_empty_message_sentiment(self):
        """Empty messages should return neutral sentiment."""
        result = await invoke(analyze_sentiment, {"message": ""})
        assert result["score"] == 0.5
        assert result["label"] == "neutral"
        assert result["should_escalate"] is False

    @pytest.mark.asyncio
    async def test_edge_case_pricing_escalation(self):
        """Pricing questions must always trigger escalation."""
        result = await invoke(analyze_sentiment, {"message": "Can I get a discount on the annual plan?"})
        assert result["should_escalate"] is True
        assert result["escalation_reason"] == "pricing"

    @pytest.mark.asyncio
    async def test_edge_case_refund_escalation(self):
        """Refund requests must always trigger escalation."""
        result = await invoke(analyze_sentiment, {"message": "I want a refund for last month"})
        assert result["should_escalate"] is True
        assert result["escalation_reason"] == "refund"

    @pytest.mark.asyncio
    async def test_edge_case_legal_escalation(self):
        """Legal mentions must trigger high-priority escalation."""
        result = await invoke(analyze_sentiment, {"message": "I will contact my lawyer about this"})
        assert result["should_escalate"] is True
        assert result["escalation_reason"] == "legal"

    @pytest.mark.asyncio
    async def test_edge_case_security_escalation(self):
        """Security concerns must trigger high-priority escalation."""
        result = await invoke(analyze_sentiment, {"message": "My account has been hacked, unauthorized access!"})
        assert result["should_escalate"] is True
        assert result["escalation_reason"] == "security"

    @pytest.mark.asyncio
    async def test_edge_case_angry_customer(self):
        """Very angry customers get escalation (sentiment < 0.3)."""
        result = await invoke(analyze_sentiment, {
            "message": "This is TERRIBLE!!! WORST service EVER!!! I am FURIOUS and FRUSTRATED!!!"
        })
        assert result["score"] < 0.3
        assert result["should_escalate"] is True
        assert result["label"] == "negative"

    @pytest.mark.asyncio
    async def test_edge_case_human_request(self):
        """Customer requesting human agent triggers escalation."""
        result = await invoke(analyze_sentiment, {"message": "I want to speak to a human representative"})
        assert result["should_escalate"] is True
        assert result["escalation_reason"] == "human_request"

    def test_channel_response_length_email(self):
        """Email response includes greeting and signature."""
        response = format_response("Your issue has been resolved.", "email", "Alice")
        assert "Hello Alice" in response
        assert "Best regards" in response
        assert "FlowCRM Support Team" in response

    def test_channel_response_length_whatsapp(self):
        """WhatsApp responses are concise (under 500 chars total)."""
        response = format_response(
            "Your issue has been resolved. Please try again.",
            "whatsapp",
            "Bob",
        )
        assert len(response) < 500
        assert "Hi Bob" in response

    def test_channel_response_web_form(self):
        """Web form response has greeting and signature."""
        response = format_response("Your issue has been resolved.", "web_form", "Charlie")
        assert "Hi Charlie" in response
        assert "FlowCRM Support" in response

    def test_escalation_response_formatting(self):
        """Escalation responses are properly formatted per channel."""
        for channel in ("email", "whatsapp", "web_form"):
            response = format_escalation_response("refund", channel, "Dave")
            assert "billing team" in response.lower() or "billing" in response.lower()
            assert len(response) > 10


# ============================================================
# TestToolMigration
# Tools work same as MCP versions
# ============================================================

class TestToolMigration:
    """Verify @function_tool versions match MCP tool behavior."""

    def test_all_nine_tools_registered(self):
        """All 9 tools are present."""
        assert len(ALL_TOOLS) == 9
        names = {t.name for t in ALL_TOOLS}
        expected = {
            "search_knowledge_base",
            "create_ticket",
            "get_customer_history",
            "escalate_to_human",
            "send_response",
            "analyze_sentiment",
            "get_conversation_context",
            "update_ticket_status",
            "identify_customer",
        }
        assert names == expected

    def test_agent_has_all_tools(self):
        """Agent is created with all 9 tools."""
        agent = create_agent("email")
        assert agent.name == "Customer Success FTE"
        assert len(agent.tools) == 9

    def test_agent_channel_instructions(self):
        """Agent instructions include channel-specific text."""
        agent = create_agent("whatsapp")
        assert "WHATSAPP" in agent.instructions
        assert "concise" in agent.instructions.lower()

    @pytest.mark.asyncio
    async def test_knowledge_search_handles_no_results(self):
        """No results returns helpful message, no crash."""
        result = await invoke(search_knowledge_base, {
            "query": "xyznonexistentquery12345",
            "max_results": 3,
        })
        # Should either return empty results or an error (DB connection), but not crash
        assert "results" in result or "error" in result
        if "results" in result:
            assert result["results"] == []
            assert "message" in result

    @pytest.mark.asyncio
    async def test_create_ticket_validates_priority(self):
        """Invalid priority is rejected."""
        result = await invoke(create_ticket, {
            "customer_email": "test@example.com",
            "issue": "Test issue",
            "priority": "urgent",
            "channel": "email",
        })
        assert "error" in result
        assert "priority" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_create_ticket_validates_channel(self):
        """Invalid channel is rejected."""
        result = await invoke(create_ticket, {
            "customer_email": "test@example.com",
            "issue": "Test issue",
            "priority": "medium",
            "channel": "sms",
        })
        assert "error" in result
        assert "channel" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_identify_customer_validates_channel(self):
        """Invalid channel is rejected."""
        result = await invoke(identify_customer, {
            "identifier": "test@example.com",
            "channel": "fax",
        })
        assert "error" in result

    @pytest.mark.asyncio
    async def test_send_response_validates_channel(self):
        """Invalid channel is rejected."""
        result = await invoke(send_response, {
            "ticket_id": "fake-id",
            "conversation_id": "fake-conv",
            "message": "Hello",
            "channel": "telegram",
        })
        assert "error" in result

    @pytest.mark.asyncio
    async def test_escalation_keywords_detected(self):
        """All escalation keyword categories are detected."""
        tests = [
            ("I will sue you", "legal"),
            ("I want a refund", "refund"),
            ("Give me a discount", "pricing"),
            ("My account was hacked", "security"),
            ("This is fraud, charged twice", "fraud"),
            ("Let me talk to a human agent", "human_request"),
        ]
        for msg, expected_reason in tests:
            result = await invoke(analyze_sentiment, {"message": msg})
            assert result["should_escalate"] is True, f"Failed for: {msg}"
            assert result["escalation_reason"] == expected_reason, (
                f"Expected {expected_reason} for '{msg}', got {result.get('escalation_reason')}"
            )

    @pytest.mark.asyncio
    async def test_sentiment_score_ranges(self):
        """Sentiment scores are within valid range 0-1."""
        messages = [
            "Thank you so much!",
            "How do I reset my password?",
            "This is TERRIBLE!!!",
            "",
        ]
        for msg in messages:
            result = await invoke(analyze_sentiment, {"message": msg})
            assert 0.0 <= result["score"] <= 1.0, f"Score out of range for: {msg}"
            assert result["label"] in ("positive", "neutral", "negative")

    def test_formatter_truncation_email(self):
        """Email formatter truncates long responses."""
        long_text = " ".join(["word"] * 600)
        result = format_response(long_text, "email", "Test")
        words = result.split()
        # Should be truncated (500 word body + greeting/closing/signature)
        assert len(words) < 600

    def test_formatter_truncation_whatsapp(self):
        """WhatsApp formatter keeps response under max chars."""
        long_text = "A" * 500
        result = format_response(long_text, "whatsapp", "Test")
        assert len(result) <= 350  # 300 max + some tolerance for greeting/closing
