"""
Milestone 4 Validation Tests - MCP Server

Tests all 9 MCP tools individually and as a workflow.
Tests error handling for invalid inputs.

Usage:
    python -m tests.test_mcp_server
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

# Import the MCP server module to get access to tools and shared state
from src.agent import mcp_server
from src.agent.mcp_server import (
    search_knowledge_base,
    create_ticket,
    get_customer_history,
    escalate_to_human,
    send_response,
    analyze_sentiment,
    get_conversation_context,
    update_ticket_status,
    identify_customer,
    # Shared state for reset
    customers,
    conversations,
    _tickets,
)


def separator(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def reset_state():
    """Reset shared state between tests."""
    customers._customers.clear()
    customers._phone_to_email.clear()
    conversations._conversations.clear()
    conversations._conv_counter = 0
    _tickets.clear()
    mcp_server._ticket_counter = 0


def test_tool_1_search_knowledge_base():
    separator("Tool 1: search_knowledge_base")

    # Normal search
    result = json.loads(search_knowledge_base("password reset"))
    print(f"  Query 'password reset': {result['count']} results")
    assert result["count"] > 0
    assert result["results"][0]["relevance_score"] > 0

    # Empty query
    result = json.loads(search_knowledge_base(""))
    print(f"  Empty query: {result}")
    assert result["results"] == []

    # No match
    result = json.loads(search_knowledge_base("xyznonexistent"))
    print(f"  No match: {result.get('count', 0)} results")
    assert result.get("count", 0) == 0 or result["results"] == []

    print("  PASS\n")


def test_tool_2_create_ticket():
    separator("Tool 2: create_ticket")
    reset_state()

    # Normal ticket
    result = json.loads(create_ticket(
        customer_id="ali@startup.com",
        issue="Cannot log in to my account",
        priority="medium",
        channel="email",
    ))
    print(f"  Created: {result['ticket_id']}, conv={result['conversation_id']}")
    assert result["ticket_id"] == "TKT-0001"
    assert result["status"] == "open"
    assert result["channel"] == "email"
    assert result["is_returning_customer"] is False

    # Second ticket from same customer (returning)
    result2 = json.loads(create_ticket(
        customer_id="ali@startup.com",
        issue="Still cannot log in",
        priority="high",
        channel="whatsapp",
    ))
    print(f"  Second: {result2['ticket_id']}, returning={result2['is_returning_customer']}")
    assert result2["is_returning_customer"] is True

    # Invalid priority
    result3 = json.loads(create_ticket("a@b.com", "test", "urgent", "email"))
    print(f"  Invalid priority: {result3}")
    assert "error" in result3

    # Invalid channel
    result4 = json.loads(create_ticket("a@b.com", "test", "low", "sms"))
    print(f"  Invalid channel: {result4}")
    assert "error" in result4

    print("  PASS\n")


def test_tool_3_get_customer_history():
    separator("Tool 3: get_customer_history")
    reset_state()

    # Create some tickets first
    create_ticket("sara@agency.io", "Web form issue", "low", "web_form")
    create_ticket("sara@agency.io", "Email follow-up", "medium", "email")

    result = json.loads(get_customer_history("sara@agency.io"))
    print(f"  Customer: {result['customer_id']}")
    print(f"  Channels used: {result['channels_used']}")
    print(f"  Conversations: {len(result['conversations'])}")
    assert result["customer_id"] == "sara@agency.io"
    assert "email" in result["channels_used"]
    assert "web_form" in result["channels_used"]
    assert result["total_interactions"] == 2

    # Non-existent customer
    result2 = json.loads(get_customer_history("nobody@nowhere.com"))
    print(f"  Not found: {result2}")
    assert "error" in result2

    print("  PASS\n")


def test_tool_4_escalate_to_human():
    separator("Tool 4: escalate_to_human")
    reset_state()

    # Create a ticket first
    t = json.loads(create_ticket("hina@enterprise.io", "Legal question", "high", "email"))
    ticket_id = t["ticket_id"]

    result = json.loads(escalate_to_human(ticket_id, "Customer raised legal compliance question"))
    print(f"  Escalated: {result['escalation_id']}")
    print(f"  Status: {result['status']}")
    assert result["status"] == "escalated"
    assert result["ticket_id"] == ticket_id

    # Verify ticket status was updated
    assert _tickets[ticket_id]["status"] == "escalated"

    # Non-existent ticket
    result2 = json.loads(escalate_to_human("TKT-9999", "test"))
    print(f"  Not found: {result2}")
    assert "error" in result2

    print("  PASS\n")


def test_tool_5_send_response():
    separator("Tool 5: send_response")
    reset_state()

    # Create ticket
    t = json.loads(create_ticket("ali@startup.com", "Login issue", "medium", "email"))
    ticket_id = t["ticket_id"]

    # Populate customer name
    customers.identify(email="ali@startup.com", name="Ali Khan", channel="email")

    # Send email response
    result = json.loads(send_response(
        ticket_id, "Try resetting your password via the Forgot Password link.", "email"
    ))
    print(f"  Email: {result['formatted_length']} chars, status={result['delivery_status']}")
    assert "Hello Ali Khan" in result["formatted_response"]
    assert "Best regards" in result["formatted_response"]

    # Send WhatsApp response
    result2 = json.loads(send_response(
        ticket_id, "Try resetting your password via the Forgot Password link.", "whatsapp"
    ))
    print(f"  WhatsApp: {result2['formatted_length']} chars")
    assert result2["formatted_length"] < result["formatted_length"]

    # Send web response
    result3 = json.loads(send_response(
        ticket_id, "Try resetting your password via the Forgot Password link.", "web_form"
    ))
    print(f"  Web form: {result3['formatted_length']} chars")

    # Invalid channel
    result4 = json.loads(send_response(ticket_id, "test", "sms"))
    assert "error" in result4

    print("  PASS\n")


def test_tool_6_analyze_sentiment():
    separator("Tool 6: analyze_sentiment")

    # Uses LLM with fallback - test the output structure
    result = json.loads(analyze_sentiment("How do I reset my password?"))
    print(f"  Neutral: score={result['score']}, label={result['label']}, topics={result['topics']}")
    assert 0 <= result["score"] <= 1
    assert result["label"] in ("positive", "neutral", "negative")
    assert "should_escalate" in result

    result2 = json.loads(analyze_sentiment("This is TERRIBLE! WORST product!"))
    print(f"  Angry: score={result2['score']}, label={result2['label']}, escalate={result2['should_escalate']}")
    assert result2["score"] < result["score"]  # Should be more negative

    print("  PASS\n")


def test_tool_7_get_conversation_context():
    separator("Tool 7: get_conversation_context")
    reset_state()

    # Create tickets to build a conversation
    t = json.loads(create_ticket("test@test.com", "First message", "low", "web_form"))
    conv_id = t["conversation_id"]

    # Add via second channel
    create_ticket("test@test.com", "Follow-up from email", "medium", "email")

    result = json.loads(get_conversation_context(conv_id))
    print(f"  Conversation: {result['conversation_id']}")
    print(f"  Channels: {result['channels_used']}")
    print(f"  Messages: {len(result['messages'])}")
    assert len(result["messages"]) >= 2
    assert "web_form" in result["channels_used"]
    assert "email" in result["channels_used"]

    # Not found
    result2 = json.loads(get_conversation_context("CONV-FAKE"))
    assert "error" in result2

    print("  PASS\n")


def test_tool_8_update_ticket_status():
    separator("Tool 8: update_ticket_status")
    reset_state()

    t = json.loads(create_ticket("user@test.com", "Bug report", "medium", "web_form"))
    ticket_id = t["ticket_id"]

    # Update to in_progress
    result = json.loads(update_ticket_status(ticket_id, "in_progress"))
    print(f"  {result['old_status']} -> {result['new_status']}")
    assert result["old_status"] == "open"
    assert result["new_status"] == "in_progress"

    # Update to solved
    result2 = json.loads(update_ticket_status(ticket_id, "solved"))
    print(f"  {result2['old_status']} -> {result2['new_status']}")
    assert result2["new_status"] == "solved"

    # Invalid status
    result3 = json.loads(update_ticket_status(ticket_id, "closed"))
    assert "error" in result3

    # Non-existent ticket
    result4 = json.loads(update_ticket_status("TKT-9999", "solved"))
    assert "error" in result4

    print("  PASS\n")


def test_tool_9_identify_customer():
    separator("Tool 9: identify_customer")
    reset_state()

    # New customer via email
    result = json.loads(identify_customer("ali@startup.com", "email", "Ali Khan"))
    print(f"  New email customer: {result['customer_id']}, new={result['is_new']}")
    assert result["is_new"] is True
    assert result["customer_id"] == "ali@startup.com"

    # Same customer via WhatsApp (with phone)
    result2 = json.loads(identify_customer("+923001234516", "whatsapp", "Ali Khan"))
    print(f"  New WhatsApp customer: {result2['customer_id']}, new={result2['is_new']}")

    # Returning customer via email
    result3 = json.loads(identify_customer("ali@startup.com", "email"))
    print(f"  Returning: {result3['customer_id']}, new={result3['is_new']}, channels={result3['channels_used']}")
    assert result3["is_new"] is False

    # Invalid channel
    result4 = json.loads(identify_customer("x@x.com", "sms"))
    assert "error" in result4

    print("  PASS\n")


def test_full_workflow():
    """Test the complete workflow: identify -> create_ticket -> search -> send_response."""
    separator("FULL WORKFLOW TEST")
    reset_state()

    # Step 1: Identify customer
    cust = json.loads(identify_customer("fatima@leads.com", "email", "Fatima Noor"))
    print(f"1. Identified: {cust['customer_id']}")

    # Step 2: Create ticket
    ticket = json.loads(create_ticket(
        cust["customer_id"], "Gmail integration disconnecting", "high", "email"
    ))
    print(f"2. Ticket: {ticket['ticket_id']}")

    # Step 3: Analyze sentiment
    sent = json.loads(analyze_sentiment("My Gmail integration keeps disconnecting every day."))
    print(f"3. Sentiment: {sent['score']:.2f} ({sent['label']})")

    # Step 4: Search knowledge base
    docs = json.loads(search_knowledge_base("Gmail integration disconnecting"))
    print(f"4. KB results: {docs['count']}")

    # Step 5: Send response
    resp = json.loads(send_response(
        ticket["ticket_id"],
        "We're aware of occasional disconnections with Gmail integration. Please try reconnecting your Gmail account from Settings > Integrations.",
        "email",
    ))
    print(f"5. Response sent: {resp['delivery_status']} ({resp['formatted_length']} chars)")

    # Step 6: Customer follows up on WhatsApp
    cust2 = json.loads(identify_customer("fatima@leads.com", "whatsapp"))
    print(f"6. Same customer on WhatsApp: new={cust2['is_new']}, channels={cust2['channels_used']}")
    assert cust2["is_new"] is False
    assert "whatsapp" in cust2["channels_used"]

    # Step 7: Get history
    hist = json.loads(get_customer_history("fatima@leads.com"))
    print(f"7. History: {hist['total_interactions']} interactions, {len(hist['conversations'])} convs")

    # Step 8: Update status to solved
    status = json.loads(update_ticket_status(ticket["ticket_id"], "solved"))
    print(f"8. Status: {status['new_status']}")

    print("\n  FULL WORKFLOW PASS\n")


def test_mcp_server_starts():
    """Verify the MCP server object is properly configured."""
    separator("MCP SERVER CONFIGURATION")

    from src.agent.mcp_server import mcp

    print(f"  Server name: {mcp.name}")
    print(f"  Server type: {type(mcp).__name__}")

    # List registered tools
    tools = mcp._tool_manager._tools
    print(f"  Registered tools: {len(tools)}")
    for name in sorted(tools.keys()):
        print(f"    - {name}")

    assert len(tools) >= 9, f"Expected 9+ tools, got {len(tools)}"

    required = {
        "search_knowledge_base",
        "create_ticket",
        "get_customer_history",
        "escalate_to_human",
        "send_response",
    }
    registered = set(tools.keys())
    missing = required - registered
    assert not missing, f"Missing required tools: {missing}"

    print("\n  PASS: MCP server configured with 9 tools\n")


if __name__ == "__main__":
    print("FlowCRM - Milestone 4: MCP Server Tests")
    print(f"{'='*60}\n")

    test_mcp_server_starts()
    test_tool_1_search_knowledge_base()
    test_tool_2_create_ticket()
    test_tool_3_get_customer_history()
    test_tool_4_escalate_to_human()
    test_tool_5_send_response()
    test_tool_6_analyze_sentiment()
    test_tool_7_get_conversation_context()
    test_tool_8_update_ticket_status()
    test_tool_9_identify_customer()
    test_full_workflow()

    print(f"\n{'='*60}")
    print("All Milestone 4 tests complete.")
