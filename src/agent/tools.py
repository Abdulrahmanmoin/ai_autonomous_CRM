"""
Production Tools — OpenAI Agents SDK @function_tool

Converts all 9 MCP tools from src/agent/mcp_server.py into
@function_tool decorated async functions backed by asyncpg (Neon PostgreSQL).

Tools:
  1. search_knowledge_base     (REQUIRED)
  2. create_ticket              (REQUIRED)
  3. get_customer_history       (REQUIRED)
  4. escalate_to_human          (REQUIRED)
  5. send_response              (REQUIRED)
  6. analyze_sentiment          (BONUS)
  7. get_conversation_context   (BONUS)
  8. update_ticket_status       (BONUS)
  9. identify_customer          (BONUS)
"""

import json
import os
import re
from typing import Annotated

from pydantic import Field
from agents import function_tool

from src.database import queries
from src.agent.formatters import format_response, format_escalation_response


# ─────────────────────────────────────────────
# Escalation keyword sets (ported from src/agent/escalation.py)
# ─────────────────────────────────────────────

LEGAL_KEYWORDS = {"lawyer", "legal", "sue", "attorney", "lawsuit", "court", "litigation"}
REFUND_KEYWORDS = {"refund", "money back", "reimburse", "reimbursement", "compensation"}
PRICING_KEYWORDS = {"discount", "price match", "cheaper", "negotiate", "special pricing", "trial extension"}
HUMAN_REQUEST_KEYWORDS = {"human", "agent", "representative", "real person", "speak to someone", "talk to someone"}
SECURITY_KEYWORDS = {"hacked", "breach", "data leak", "unauthorized access", "data loss", "compromised"}
FRAUD_KEYWORDS = {"fraud", "chargeback", "charged twice", "unauthorized charge", "scam"}

PROFANITY_PATTERN = re.compile(
    r"\b(damn|hell|crap|stupid|idiot|useless|terrible|worst|garbage|trash|pathetic|ridiculous)\b",
    re.IGNORECASE,
)


def _contains_any(text: str, keywords: set[str]) -> bool:
    text_lower = text.lower()
    return any(kw in text_lower for kw in keywords)


def _estimate_sentiment(text: str) -> float:
    """Quick keyword-based sentiment estimation (0.0=negative, 1.0=positive)."""
    if not text or not text.strip():
        return 0.5
    count = 0
    count += len(re.findall(r"\b[A-Z]{3,}\b", text))
    count += text.count("!")
    count += len(PROFANITY_PATTERN.findall(text))
    frustration = ["frustrated", "furious", "unacceptable", "disappointed", "fed up", "sick of", "tired of", "had enough"]
    count += sum(1 for p in frustration if p in text.lower())
    if count >= 5:
        return 0.1
    elif count >= 3:
        return 0.25
    elif count >= 2:
        return 0.4
    elif count >= 1:
        return 0.55
    return 0.7


def _check_escalation(message: str) -> dict | None:
    """Check if a message should be escalated. Returns dict with reason/priority or None."""
    if _contains_any(message, LEGAL_KEYWORDS):
        return {"reason": "legal", "priority": "high"}
    if _contains_any(message, SECURITY_KEYWORDS):
        return {"reason": "security", "priority": "high"}
    if _contains_any(message, FRAUD_KEYWORDS):
        return {"reason": "fraud", "priority": "high"}
    if _contains_any(message, REFUND_KEYWORDS):
        return {"reason": "refund", "priority": "medium"}
    if _contains_any(message, PRICING_KEYWORDS):
        return {"reason": "pricing", "priority": "normal"}
    if _contains_any(message, HUMAN_REQUEST_KEYWORDS):
        return {"reason": "human_request", "priority": "medium"}
    sentiment = _estimate_sentiment(message)
    if sentiment < 0.3:
        return {"reason": "negative_sentiment", "priority": "medium"}
    return None


# ============================================================
# Tool 1: search_knowledge_base (REQUIRED)
# ============================================================

@function_tool
async def search_knowledge_base(
    query: Annotated[str, Field(description="The search query text")],
    max_results: Annotated[int, Field(default=5, ge=1, le=20, description="Maximum results to return")],
) -> str:
    """Search product documentation for relevant information.

    Use this when the customer asks questions about product features,
    how to use something, or needs technical information.
    """
    try:
        results = await queries.search_knowledge_base_keyword(query, max_results)
        if not results:
            return json.dumps({"results": [], "message": "No relevant documentation found."})
        return json.dumps({"results": results, "count": len(results)})
    except Exception as e:
        return json.dumps({"error": f"Knowledge base search failed: {str(e)}"})


# ============================================================
# Tool 2: create_ticket (REQUIRED)
# ============================================================

@function_tool
async def create_ticket(
    customer_email: Annotated[str, Field(description="Customer email address (primary identifier)")],
    issue: Annotated[str, Field(description="Description of the customer's issue")],
    priority: Annotated[str, Field(description="Ticket priority: low, medium, or high")],
    channel: Annotated[str, Field(description="Source channel: email, whatsapp, or web_form")],
) -> str:
    """Create a support ticket in the system with channel tracking.

    MUST be called before responding to any customer message.
    Creates/identifies the customer, starts a conversation, logs the issue, and returns a ticket.
    """
    if priority not in ("low", "medium", "high"):
        return json.dumps({"error": f"Invalid priority: {priority}. Must be low, medium, or high."})
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}. Must be email, whatsapp, or web_form."})

    try:
        # Identify or create customer
        customer = await queries.identify_customer(email=customer_email, channel=channel)
        cid = customer["customer_id"]

        # Get or create conversation
        conv = await queries.get_or_create_conversation(cid, channel)
        conv_id = conv["conversation_id"]

        # Store customer message
        await queries.add_message(conv_id, "customer", issue, channel)

        # Create ticket
        ticket = await queries.create_ticket(
            customer_id=cid,
            conversation_id=conv_id,
            subject=issue[:200],
            priority=priority,
            channel=channel,
        )

        return json.dumps({
            "ticket_id": ticket["ticket_id"],
            "ticket_number": ticket["ticket_number"],
            "conversation_id": conv_id,
            "customer_id": cid,
            "priority": priority,
            "channel": channel,
            "status": "open",
            "is_returning_customer": customer["is_returning"],
        })
    except Exception as e:
        return json.dumps({"error": f"Failed to create ticket: {str(e)}"})


# ============================================================
# Tool 3: get_customer_history (REQUIRED)
# ============================================================

@function_tool
async def get_customer_history(
    customer_id: Annotated[str, Field(description="Customer ID from create_ticket or identify_customer")],
) -> str:
    """Get customer's interaction history across ALL channels.

    Use this to understand the customer's context before responding.
    Returns the customer profile and all conversation history.
    """
    try:
        history = await queries.get_customer_history(customer_id)
        if "error" in history:
            return json.dumps(history)

        # Serialize datetime objects
        for conv in history.get("conversations", []):
            for msg in conv.get("messages", []):
                for key in ("created_at",):
                    if key in msg and msg[key] is not None:
                        msg[key] = str(msg[key])

        return json.dumps(history, default=str)
    except Exception as e:
        return json.dumps({"error": f"Failed to get customer history: {str(e)}"})


# ============================================================
# Tool 4: escalate_to_human (REQUIRED)
# ============================================================

@function_tool
async def escalate_to_human(
    ticket_id: Annotated[str, Field(description="The ticket ID to escalate")],
    reason: Annotated[str, Field(description="Detailed reason for escalation")],
) -> str:
    """Hand off a complex issue to human support. Include full context.

    Use this when:
    - Customer asks about pricing, refunds, or legal matters
    - Customer sentiment is very negative (< 0.3)
    - Customer explicitly requests a human
    - You cannot find relevant information after searching
    """
    try:
        result = await queries.update_ticket_status(ticket_id, "escalated", escalation_reason=reason)
        if "error" in result:
            return json.dumps(result)

        escalation_id = f"ESC-{ticket_id[:8]}"
        return json.dumps({
            "escalation_id": escalation_id,
            "ticket_id": ticket_id,
            "reason": reason,
            "status": "escalated",
            "message": "Ticket has been escalated to the appropriate team.",
        })
    except Exception as e:
        return json.dumps({"error": f"Failed to escalate: {str(e)}"})


# ============================================================
# Tool 5: send_response (REQUIRED)
# ============================================================

@function_tool
async def send_response(
    ticket_id: Annotated[str, Field(description="The ticket ID this response is for")],
    conversation_id: Annotated[str, Field(description="The conversation ID to store the response in")],
    message: Annotated[str, Field(description="The response message content (raw, will be formatted)")],
    channel: Annotated[str, Field(description="Target channel: email, whatsapp, or web_form")],
    customer_name: Annotated[str | None, Field(default=None, description="Customer name for greeting personalization")] = None,
) -> str:
    """Send a response to the customer via the appropriate channel.

    Automatically formats the response for the target channel:
    - email: Formal with greeting and signature (max 500 words)
    - whatsapp: Concise and conversational (max 300 chars)
    - web_form: Semi-formal (max 300 words)

    NEVER respond without using this tool.
    """
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}"})

    try:
        formatted = format_response(message, channel, customer_name)

        # Store agent response in conversation
        await queries.add_message(conversation_id, "agent", formatted, channel)

        return json.dumps({
            "ticket_id": ticket_id,
            "channel": channel,
            "formatted_response": formatted,
            "original_length": len(message),
            "formatted_length": len(formatted),
            "delivery_status": "sent",
        })
    except Exception as e:
        return json.dumps({"error": f"Failed to send response: {str(e)}"})


# ============================================================
# Tool 6: analyze_sentiment (BONUS)
# ============================================================

@function_tool
async def analyze_sentiment(
    message: Annotated[str, Field(description="The customer message text to analyze")],
) -> str:
    """Analyze the sentiment of a customer message.

    Use this on every incoming customer message to understand their emotional state.
    Returns sentiment score (0-1), label, topics, and whether escalation is recommended.
    """
    if not message or not message.strip():
        return json.dumps({"score": 0.5, "confidence": 1.0, "topics": [], "label": "neutral", "should_escalate": False})

    score = _estimate_sentiment(message)
    escalation = _check_escalation(message)

    # Extract simple topic keywords
    words = re.findall(r"\b[a-z]{4,}\b", message.lower())
    stop_words = {"this", "that", "with", "from", "have", "been", "will", "would", "could", "should", "about", "your", "they", "them", "their", "what", "when", "where", "which", "there", "here", "very", "just", "some", "more", "also"}
    topics = list(dict.fromkeys(w for w in words if w not in stop_words))[:3]

    label = "positive" if score >= 0.7 else "negative" if score < 0.4 else "neutral"

    result = {
        "score": score,
        "confidence": 0.6,
        "topics": topics,
        "label": label,
        "should_escalate": score < 0.3 or escalation is not None,
    }
    if escalation:
        result["escalation_reason"] = escalation["reason"]
        result["escalation_priority"] = escalation["priority"]

    return json.dumps(result)


# ============================================================
# Tool 7: get_conversation_context (BONUS)
# ============================================================

@function_tool
async def get_conversation_context(
    conversation_id: Annotated[str, Field(description="The conversation ID to retrieve")],
    max_messages: Annotated[int, Field(default=10, ge=1, le=50, description="Maximum messages to return")] = 10,
) -> str:
    """Get the full conversation thread for a given conversation.

    Returns conversation details with message history for context.
    """
    try:
        context = await queries.get_conversation_context(conversation_id, max_messages)
        if "error" in context:
            return json.dumps(context)
        return json.dumps(context, default=str)
    except Exception as e:
        return json.dumps({"error": f"Failed to get conversation: {str(e)}"})


# ============================================================
# Tool 8: update_ticket_status (BONUS)
# ============================================================

@function_tool
async def update_ticket_status(
    ticket_id: Annotated[str, Field(description="The ticket ID to update")],
    status: Annotated[str, Field(description="New status: open, in_progress, solved, pending, or escalated")],
) -> str:
    """Update the status of a support ticket.

    Valid statuses: open, in_progress, solved, pending, escalated.
    """
    try:
        result = await queries.update_ticket_status(ticket_id, status)
        return json.dumps(result)
    except Exception as e:
        return json.dumps({"error": f"Failed to update ticket: {str(e)}"})


# ============================================================
# Tool 9: identify_customer (BONUS)
# ============================================================

@function_tool
async def identify_customer(
    identifier: Annotated[str, Field(description="Customer email address or phone number")],
    channel: Annotated[str, Field(description="Source channel: email, whatsapp, or web_form")],
    name: Annotated[str | None, Field(default=None, description="Optional customer name")] = None,
) -> str:
    """Identify or create a customer from an email or phone number.

    Use this on every incoming message to unify customer identity across channels.
    Resolves by email first, then phone, or creates a new customer profile.
    """
    if channel not in ("email", "whatsapp", "web_form"):
        return json.dumps({"error": f"Invalid channel: {channel}"})

    try:
        is_phone = identifier.startswith("+") or identifier.replace("-", "").replace(" ", "").isdigit()

        if is_phone:
            customer = await queries.identify_customer(phone=identifier, name=name, channel=channel)
        else:
            customer = await queries.identify_customer(email=identifier, name=name, channel=channel)

        return json.dumps({
            "customer_id": customer["customer_id"],
            "email": customer["email"],
            "name": customer["name"],
            "phone": customer["phone"],
            "channels_used": customer["channels_used"],
            "total_interactions": customer["total_interactions"],
            "is_new": not customer["is_returning"],
        })
    except Exception as e:
        return json.dumps({"error": f"Failed to identify customer: {str(e)}"})


# ─────────────────────────────────────────────
# All tools list for Agent registration
# ─────────────────────────────────────────────

ALL_TOOLS = [
    search_knowledge_base,
    create_ticket,
    get_customer_history,
    escalate_to_human,
    send_response,
    analyze_sentiment,
    get_conversation_context,
    update_ticket_status,
    identify_customer,
]
