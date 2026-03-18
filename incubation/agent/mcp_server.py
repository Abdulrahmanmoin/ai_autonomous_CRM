"""
MCP Server - Customer Success FTE

Exposes the Customer Success Agent prototype as an MCP server
with 9 tools for knowledge search, ticket management, customer
identification, sentiment analysis, and channel-aware responses.

Usage:
    python -m src.agent.mcp_server
"""

import json
import os
import sys
from pathlib import Path
from enum import Enum

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
load_dotenv()

from src.agent.knowledge_base import KnowledgeBase
from src.agent.escalation import check_escalation, EscalationPriority
from src.agent.formatter import Channel, format_response, format_escalation_response
from src.agent.customer import CustomerStore
from src.agent.memory import ConversationStore, ConversationStatus
from src.agent.sentiment import SentimentAnalyzer

# --- Initialize shared state ---
kb = KnowledgeBase()
customers = CustomerStore()
conversations = ConversationStore()
sentiment_analyzer = SentimentAnalyzer()

# Track tickets (ticket_id -> ticket metadata)
_tickets: dict[str, dict] = {}
_ticket_counter = 0


def _next_ticket_id() -> str:
    global _ticket_counter
    _ticket_counter += 1
    return f"TKT-{_ticket_counter:04d}"


# --- MCP Server ---
mcp = FastMCP(
    "customer-success-fte",
    instructions=(
        "Customer Success FTE for FlowCRM. "
        "Use these tools to handle customer support across email, whatsapp, and web_form channels."
    ),
)


# ============================================================
# Tool 1: search_knowledge_base (REQUIRED)
# ============================================================
@mcp.tool()
def search_knowledge_base(query: str, max_results: int = 5) -> str:
    """Search product documentation for relevant information.

    Use this when the customer asks questions about product features,
    how to use something, or needs technical information.

    Args:
        query: The search query text
        max_results: Maximum number of results to return (default 5)

    Returns:
        JSON string with matching documentation sections and relevance scores
    """
    results = kb.search(query, max_results=max_results)
    if not results:
        return json.dumps({"results": [], "message": "No relevant documentation found."})

    return json.dumps({
        "results": [
            {
                "title": r.section_title,
                "content": r.content[:500],
                "relevance_score": r.relevance_score,
            }
            for r in results
        ],
        "count": len(results),
    })


# ============================================================
# Tool 2: create_ticket (REQUIRED)
# ============================================================
@mcp.tool()
def create_ticket(
    customer_id: str,
    issue: str,
    priority: str,
    channel: str,
) -> str:
    """Create a support ticket in the system with channel tracking.

    MUST be called before responding to any customer message.

    Args:
        customer_id: Customer email address (primary identifier)
        issue: Description of the customer's issue
        priority: Ticket priority - one of: low, medium, high
        channel: Source channel - one of: email, whatsapp, web_form

    Returns:
        JSON string with ticket_id and ticket details
    """
    if priority not in ("low", "medium", "high"):
        return json.dumps({"error": f"Invalid priority: {priority}. Must be low, medium, or high."})
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}. Must be email, whatsapp, or web_form."})

    ticket_id = _next_ticket_id()

    # Identify/create customer
    customer = customers.identify(email=customer_id, channel=channel)

    # Create conversation
    conv = conversations.get_or_create_conversation(customer.customer_id, channel)
    conversations.add_message(conv, "customer", issue, channel)

    # Store ticket
    _tickets[ticket_id] = {
        "ticket_id": ticket_id,
        "customer_id": customer.customer_id,
        "conversation_id": conv.conversation_id,
        "issue": issue,
        "priority": priority,
        "channel": channel,
        "status": "open",
    }

    return json.dumps({
        "ticket_id": ticket_id,
        "conversation_id": conv.conversation_id,
        "customer_id": customer.customer_id,
        "priority": priority,
        "channel": channel,
        "status": "open",
        "is_returning_customer": customer.total_interactions > 1,
    })


# ============================================================
# Tool 3: get_customer_history (REQUIRED)
# ============================================================
@mcp.tool()
def get_customer_history(customer_id: str) -> str:
    """Get customer's interaction history across ALL channels.

    Use this to understand the customer's context before responding.

    Args:
        customer_id: Customer email address

    Returns:
        JSON string with customer profile and conversation history
    """
    customer = customers.get_by_email(customer_id)
    if not customer:
        return json.dumps({"error": f"Customer not found: {customer_id}", "conversations": []})

    history = conversations.get_customer_history(customer.customer_id)

    return json.dumps({
        "customer_id": customer.customer_id,
        "name": customer.name,
        "email": customer.email,
        "phone": customer.phone,
        "channels_used": sorted(customer.channels_used),
        "total_interactions": customer.total_interactions,
        "conversations": [
            {
                "conversation_id": conv.conversation_id,
                "status": conv.status.value,
                "channels_used": sorted(conv.channels_used),
                "message_count": conv.message_count,
                "topics": sorted(conv.topics),
                "latest_sentiment": conv.latest_sentiment,
                "sentiment_trend": conv.sentiment_trend,
                "context_summary": conv.get_context_summary(max_messages=5),
            }
            for conv in history
        ],
    })


# ============================================================
# Tool 4: escalate_to_human (REQUIRED)
# ============================================================
@mcp.tool()
def escalate_to_human(ticket_id: str, reason: str) -> str:
    """Hand off a complex issue to human support. Include full context.

    Use this when:
    - Customer asks about pricing, refunds, or legal matters
    - Customer sentiment is very negative (< 0.3)
    - Customer explicitly requests a human
    - You cannot find relevant information after searching

    Args:
        ticket_id: The ticket ID to escalate
        reason: Detailed reason for escalation

    Returns:
        JSON string with escalation confirmation and ID
    """
    ticket = _tickets.get(ticket_id)
    if not ticket:
        return json.dumps({"error": f"Ticket not found: {ticket_id}"})

    # Update ticket status
    ticket["status"] = "escalated"

    # Update conversation status
    conv = conversations.get_conversation_by_id(ticket["conversation_id"])
    if conv:
        conversations.update_status(conv, ConversationStatus.ESCALATED, reason)

    escalation_id = f"ESC-{ticket_id}"

    return json.dumps({
        "escalation_id": escalation_id,
        "ticket_id": ticket_id,
        "customer_id": ticket["customer_id"],
        "channel": ticket["channel"],
        "reason": reason,
        "status": "escalated",
        "message": "Ticket has been escalated to the appropriate team.",
    })


# ============================================================
# Tool 5: send_response (REQUIRED)
# ============================================================
@mcp.tool()
def send_response(ticket_id: str, message: str, channel: str) -> str:
    """Send a response to the customer via the appropriate channel.

    Automatically formats the response for the target channel:
    - email: Formal with greeting and signature (max 500 words)
    - whatsapp: Concise and conversational (max 300 chars)
    - web_form: Semi-formal (max 300 words)

    NEVER respond without using this tool.

    Args:
        ticket_id: The ticket ID this response is for
        message: The response message content
        channel: Target channel - one of: email, whatsapp, web_form

    Returns:
        JSON string with formatted response and delivery status
    """
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}"})

    ticket = _tickets.get(ticket_id)
    customer_name = None
    if ticket:
        customer = customers.get_by_email(ticket["customer_id"])
        if customer:
            customer_name = customer.name

    ch = Channel(channel)
    formatted = format_response(message, ch, customer_name)

    # Store agent response in conversation
    if ticket:
        conv = conversations.get_conversation_by_id(ticket["conversation_id"])
        if conv:
            conversations.add_message(conv, "agent", formatted, channel)

    return json.dumps({
        "ticket_id": ticket_id,
        "channel": channel,
        "formatted_response": formatted,
        "original_length": len(message),
        "formatted_length": len(formatted),
        "delivery_status": "sent",
    })


# ============================================================
# Tool 6: analyze_sentiment (BONUS)
# ============================================================
@mcp.tool()
def analyze_sentiment(message: str) -> str:
    """Analyze the sentiment of a customer message.

    Use this on every incoming customer message to understand their emotional state.

    Args:
        message: The customer message text to analyze

    Returns:
        JSON string with sentiment score (0-1), confidence, and extracted topics
    """
    result = sentiment_analyzer.analyze(message)
    return json.dumps({
        "score": result["score"],
        "confidence": result["confidence"],
        "topics": result["topics"],
        "label": "positive" if result["score"] >= 0.7 else "negative" if result["score"] < 0.4 else "neutral",
        "should_escalate": result["score"] < 0.3,
    })


# ============================================================
# Tool 7: get_conversation_context (BONUS)
# ============================================================
@mcp.tool()
def get_conversation_context(conversation_id: str) -> str:
    """Get the full conversation thread for a given conversation.

    Args:
        conversation_id: The conversation ID to retrieve

    Returns:
        JSON string with full conversation details and message history
    """
    conv = conversations.get_conversation_by_id(conversation_id)
    if not conv:
        return json.dumps({"error": f"Conversation not found: {conversation_id}"})

    return json.dumps({
        "conversation_id": conv.conversation_id,
        "customer_id": conv.customer_id,
        "status": conv.status.value,
        "initial_channel": conv.initial_channel,
        "channels_used": sorted(conv.channels_used),
        "topics": sorted(conv.topics),
        "sentiment_history": conv.sentiment_history,
        "sentiment_trend": conv.sentiment_trend,
        "messages": [
            {
                "role": msg.role,
                "content": msg.content[:300],
                "channel": msg.channel,
                "timestamp": msg.timestamp,
                "sentiment_score": msg.sentiment_score,
                "topics": msg.topics,
            }
            for msg in conv.messages
        ],
        "context_summary": conv.get_context_summary(),
    })


# ============================================================
# Tool 8: update_ticket_status (BONUS)
# ============================================================
@mcp.tool()
def update_ticket_status(ticket_id: str, status: str) -> str:
    """Update the status of a support ticket.

    Args:
        ticket_id: The ticket ID to update
        status: New status - one of: open, in_progress, solved, pending, escalated

    Returns:
        JSON string confirming the status update
    """
    valid_statuses = ("open", "in_progress", "solved", "pending", "escalated")
    if status not in valid_statuses:
        return json.dumps({"error": f"Invalid status: {status}. Must be one of: {', '.join(valid_statuses)}"})

    ticket = _tickets.get(ticket_id)
    if not ticket:
        return json.dumps({"error": f"Ticket not found: {ticket_id}"})

    old_status = ticket["status"]
    ticket["status"] = status

    # Update conversation status too
    conv = conversations.get_conversation_by_id(ticket["conversation_id"])
    if conv:
        status_map = {
            "open": ConversationStatus.NEW,
            "in_progress": ConversationStatus.IN_PROGRESS,
            "solved": ConversationStatus.SOLVED,
            "pending": ConversationStatus.PENDING,
            "escalated": ConversationStatus.ESCALATED,
        }
        conversations.update_status(conv, status_map[status])

    return json.dumps({
        "ticket_id": ticket_id,
        "old_status": old_status,
        "new_status": status,
        "updated": True,
    })


# ============================================================
# Tool 9: identify_customer (BONUS)
# ============================================================
@mcp.tool()
def identify_customer(identifier: str, channel: str, name: str | None = None) -> str:
    """Identify or create a customer from an email or phone number.

    Use this on every incoming message to unify customer identity across channels.

    Args:
        identifier: Customer email address or phone number
        channel: Source channel - one of: email, whatsapp, web_form
        name: Optional customer name

    Returns:
        JSON string with unified customer profile
    """
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}"})

    # Determine if identifier is email or phone
    is_phone = identifier.startswith("+") or identifier.replace("-", "").isdigit()

    if is_phone:
        customer = customers.identify(phone=identifier, name=name, channel=channel)
    else:
        customer = customers.identify(email=identifier, name=name, channel=channel)

    return json.dumps({
        "customer_id": customer.customer_id,
        "email": customer.email,
        "name": customer.name,
        "phone": customer.phone,
        "channels_used": sorted(customer.channels_used),
        "total_interactions": customer.total_interactions,
        "is_new": customer.total_interactions == 1,
    })


# ============================================================
# Entry point
# ============================================================
if __name__ == "__main__":
    mcp.run(transport="stdio")
