"""
Channel Response Formatter Module

Formats agent responses based on the target channel:
- Email: Formal with greeting + signature, up to 500 words
- WhatsApp: Concise, conversational, prefer <160 chars, max 300 chars
- Web Form: Semi-formal, up to 300 words
"""

from enum import Enum


class Channel(str, Enum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    WEB_FORM = "web_form"


CHANNEL_CONFIG = {
    Channel.EMAIL: {
        "max_words": 500,
        "max_chars": None,
        "style": "formal",
        "needs_greeting": True,
        "needs_signature": True,
    },
    Channel.WHATSAPP: {
        "max_words": None,
        "max_chars": 300,
        "preferred_chars": 160,
        "style": "conversational",
        "needs_greeting": False,
        "needs_signature": False,
    },
    Channel.WEB_FORM: {
        "max_words": 300,
        "max_chars": None,
        "style": "semi-formal",
        "needs_greeting": True,
        "needs_signature": True,
    },
}

EMAIL_SIGNATURE = "\nBest regards,\nFlowCRM Support Team"
WEB_SIGNATURE = "\nFlowCRM Support"


def _truncate_to_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]) + "..."


def _truncate_to_chars(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rsplit(" ", 1)[0] + "..."


def format_response(
    response_text: str,
    channel: Channel,
    customer_name: str | None = None,
) -> str:
    """
    Format a raw agent response for the target channel.

    Args:
        response_text: The raw response from the LLM
        channel: Target channel (email, whatsapp, web_form)
        customer_name: Customer's name for greetings

    Returns:
        Formatted response string
    """
    config = CHANNEL_CONFIG[channel]
    name = customer_name or "there"

    if channel == Channel.EMAIL:
        greeting = f"Hello {name},\n\n"
        body = response_text.strip()
        closing = f"\n\nPlease let us know if you need any further assistance."
        full = greeting + body + closing + EMAIL_SIGNATURE

        # Truncate body if needed (excluding greeting/signature)
        if config["max_words"]:
            body = _truncate_to_words(body, config["max_words"])
            full = greeting + body + closing + EMAIL_SIGNATURE

        return full

    elif channel == Channel.WHATSAPP:
        # Keep it short and conversational
        text = response_text.strip()

        # Remove formal greetings if the LLM added them
        import re
        text = re.sub(r"^(Dear|Hello|Hi there|Hi)\s*[^,!\n]*[,!]?\s*", "", text, count=1).strip()

        # Add casual greeting
        greeting = f"Hi{' ' + customer_name.split()[0] if customer_name else ''}! "
        closing = "\n\nLet me know if you need help with anything else."

        body = text
        max_chars = config["max_chars"]
        # Reserve space for greeting and closing
        available = max_chars - len(greeting) - len(closing)
        if len(body) > available:
            body = _truncate_to_chars(body, available)

        return greeting + body + closing

    elif channel == Channel.WEB_FORM:
        greeting = f"Hi {name},\n\n"
        body = response_text.strip()
        closing = "\n\nIf the issue continues, feel free to reply and we'll assist further."

        if config["max_words"]:
            body = _truncate_to_words(body, config["max_words"])

        return greeting + body + closing + WEB_SIGNATURE

    return response_text


def format_escalation_response(
    reason: str,
    channel: Channel,
    customer_name: str | None = None,
) -> str:
    """
    Format an escalation message for the customer.

    Args:
        reason: Internal escalation reason
        channel: Target channel
        customer_name: Customer's name

    Returns:
        Customer-facing escalation message
    """
    name = customer_name or "there"

    # Map internal reasons to customer-facing messages
    team_map = {
        "legal": "our compliance team",
        "security": "our security team",
        "fraud": "our billing team",
        "refund": "our billing team",
        "pricing": "our sales team",
        "feature_commitment": "our product team",
        "human_request": "a human support agent",
        "negative_sentiment": "a senior support agent",
    }

    team = team_map.get(reason, "our support team")

    if channel == Channel.EMAIL:
        return (
            f"Hello {name},\n\n"
            f"Thank you for reaching out to FlowCRM Support.\n\n"
            f"I've forwarded your request to {team}. "
            f"They will review it and get back to you shortly.\n\n"
            f"We appreciate your patience.\n\n"
            f"Please let us know if you need any further assistance."
            f"{EMAIL_SIGNATURE}"
        )

    elif channel == Channel.WHATSAPP:
        short_name = customer_name.split()[0] if customer_name else "there"
        return (
            f"Hi {short_name}! I've forwarded your request to {team}. "
            f"They'll get back to you shortly."
            f"\n\nLet me know if you need help with anything else."
        )

    elif channel == Channel.WEB_FORM:
        return (
            f"Hi {name},\n\n"
            f"I've forwarded your request to {team}. "
            f"They will review it and get back to you shortly.\n\n"
            f"If the issue continues, feel free to reply and we'll assist further."
            f"{WEB_SIGNATURE}"
        )

    return f"Your request has been forwarded to {team}. They will respond shortly."
