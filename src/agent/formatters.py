"""
Channel Response Formatters — Production

Ported from src/agent/formatter.py. Formats agent responses
based on the target channel with appropriate tone, greeting, length, and signature.
"""

import re


CHANNEL_CONFIG = {
    "email": {
        "max_words": 500,
        "max_chars": None,
        "style": "formal",
        "needs_greeting": True,
        "needs_signature": True,
    },
    "whatsapp": {
        "max_words": None,
        "max_chars": 300,
        "preferred_chars": 160,
        "style": "conversational",
        "needs_greeting": False,
        "needs_signature": False,
    },
    "web_form": {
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


def format_response(response_text: str, channel: str, customer_name: str | None = None) -> str:
    """Format a raw agent response for the target channel."""
    config = CHANNEL_CONFIG.get(channel)
    if not config:
        return response_text

    name = customer_name or "there"

    if channel == "email":
        greeting = f"Hello {name},\n\n"
        body = response_text.strip()
        closing = "\n\nPlease let us know if you need any further assistance."
        if config["max_words"]:
            body = _truncate_to_words(body, config["max_words"])
        return greeting + body + closing + EMAIL_SIGNATURE

    elif channel == "whatsapp":
        text = response_text.strip()
        text = re.sub(r"^(Dear|Hello|Hi there|Hi)\s*[^,!\n]*[,!]?\s*", "", text, count=1).strip()
        short_name = customer_name.split()[0] if customer_name else ""
        greeting = f"Hi{' ' + short_name if short_name else ''}! "
        closing = "\n\nLet me know if you need help with anything else."
        available = config["max_chars"] - len(greeting) - len(closing)
        body = _truncate_to_chars(text, available) if len(text) > available else text
        return greeting + body + closing

    elif channel == "web_form":
        greeting = f"Hi {name},\n\n"
        body = response_text.strip()
        closing = "\n\nIf the issue continues, feel free to reply and we'll assist further."
        if config["max_words"]:
            body = _truncate_to_words(body, config["max_words"])
        return greeting + body + closing + WEB_SIGNATURE

    return response_text


_TEAM_MAP = {
    "legal": "our compliance team",
    "security": "our security team",
    "fraud": "our billing team",
    "refund": "our billing team",
    "pricing": "our sales team",
    "feature_commitment": "our product team",
    "human_request": "a human support agent",
    "negative_sentiment": "a senior support agent",
}


def format_escalation_response(reason: str, channel: str, customer_name: str | None = None) -> str:
    """Format an escalation message for the customer."""
    name = customer_name or "there"
    team = _TEAM_MAP.get(reason, "our support team")

    if channel == "email":
        return (
            f"Hello {name},\n\n"
            f"Thank you for reaching out to FlowCRM Support.\n\n"
            f"I've forwarded your request to {team}. "
            f"They will review it and get back to you shortly.\n\n"
            f"We appreciate your patience.\n\n"
            f"Please let us know if you need any further assistance."
            f"{EMAIL_SIGNATURE}"
        )

    elif channel == "whatsapp":
        short_name = customer_name.split()[0] if customer_name else "there"
        return (
            f"Hi {short_name}! I've forwarded your request to {team}. "
            f"They'll get back to you shortly."
            f"\n\nLet me know if you need help with anything else."
        )

    elif channel == "web_form":
        return (
            f"Hi {name},\n\n"
            f"I've forwarded your request to {team}. "
            f"They will review it and get back to you shortly.\n\n"
            f"If the issue continues, feel free to reply and we'll assist further."
            f"{WEB_SIGNATURE}"
        )

    return f"Your request has been forwarded to {team}. They will respond shortly."
