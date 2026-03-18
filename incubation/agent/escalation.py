"""
Escalation Checker Module

Checks incoming messages against escalation rules from escalation-rules.md.
Returns whether to escalate, the reason, and the priority level.
"""

import re
from dataclasses import dataclass
from enum import Enum


class EscalationPriority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    NORMAL = "normal"
    NONE = "none"


@dataclass
class EscalationResult:
    should_escalate: bool
    reason: str
    priority: EscalationPriority
    category: str


# Keywords and patterns for each escalation category
LEGAL_KEYWORDS = {"lawyer", "legal", "sue", "attorney", "lawsuit", "court", "litigation"}
REFUND_KEYWORDS = {"refund", "money back", "reimburse", "reimbursement", "compensation"}
PRICING_KEYWORDS = {"discount", "price match", "cheaper", "negotiate", "special pricing", "trial extension"}
HUMAN_REQUEST_KEYWORDS = {"human", "agent", "representative", "real person", "speak to someone", "talk to someone"}
SECURITY_KEYWORDS = {"hacked", "breach", "data leak", "unauthorized access", "data loss", "compromised"}
FRAUD_KEYWORDS = {"fraud", "chargeback", "charged twice", "unauthorized charge", "scam"}
PROFANITY_PATTERNS = re.compile(
    r"\b(damn|hell|crap|crap|stupid|idiot|useless|terrible|worst|garbage|trash|pathetic|ridiculous)\b",
    re.IGNORECASE,
)


def _contains_any(text: str, keywords: set[str]) -> bool:
    text_lower = text.lower()
    return any(kw in text_lower for kw in keywords)


def _count_negative_signals(text: str) -> int:
    """Count negative tone indicators for sentiment estimation."""
    count = 0
    text_lower = text.lower()

    # ALL CAPS words (anger signal)
    caps_words = re.findall(r"\b[A-Z]{3,}\b", text)
    count += len(caps_words)

    # Exclamation marks
    count += text.count("!")

    # Profanity/strong negative words
    count += len(PROFANITY_PATTERNS.findall(text))

    # Frustration phrases
    frustration_phrases = [
        "frustrated", "furious", "unacceptable", "disappointed",
        "fed up", "sick of", "tired of", "had enough",
    ]
    count += sum(1 for p in frustration_phrases if p in text_lower)

    return count


def estimate_sentiment(text: str) -> float:
    """
    Estimate sentiment score (0.0 = very negative, 1.0 = very positive).
    Simple heuristic for prototype. Will be replaced by LLM-based analysis in Milestone 3.
    """
    if not text or not text.strip():
        return 0.5  # neutral for empty

    neg_signals = _count_negative_signals(text)

    if neg_signals >= 5:
        return 0.1
    elif neg_signals >= 3:
        return 0.25
    elif neg_signals >= 2:
        return 0.4
    elif neg_signals >= 1:
        return 0.55
    else:
        return 0.7


def check_escalation(message: str, category: str | None = None) -> EscalationResult:
    """
    Check if a message should be escalated based on escalation rules.

    Args:
        message: The customer's message text
        category: Optional pre-classified category from ticket

    Returns:
        EscalationResult with escalation decision, reason, and priority
    """
    if not message or not message.strip():
        return EscalationResult(
            should_escalate=False,
            reason="",
            priority=EscalationPriority.NONE,
            category="empty_message",
        )

    # 1. Legal threats/questions - HIGH PRIORITY
    if _contains_any(message, LEGAL_KEYWORDS) or category in ("legal_question", "legal_threat"):
        return EscalationResult(
            should_escalate=True,
            reason="Legal concern detected. Escalating to legal/compliance team.",
            priority=EscalationPriority.HIGH,
            category="legal",
        )

    # 2. Security breach / data loss - HIGH PRIORITY
    if _contains_any(message, SECURITY_KEYWORDS):
        return EscalationResult(
            should_escalate=True,
            reason="Security or data breach concern. Escalating for immediate review.",
            priority=EscalationPriority.HIGH,
            category="security",
        )

    # 3. Fraud / chargeback - HIGH PRIORITY
    if _contains_any(message, FRAUD_KEYWORDS):
        return EscalationResult(
            should_escalate=True,
            reason="Billing fraud or chargeback claim. Escalating to billing team.",
            priority=EscalationPriority.HIGH,
            category="fraud",
        )

    # 4. Refund request - MEDIUM PRIORITY
    if _contains_any(message, REFUND_KEYWORDS) or category == "refund_request":
        return EscalationResult(
            should_escalate=True,
            reason="Refund request detected. Escalating to billing team.",
            priority=EscalationPriority.MEDIUM,
            category="refund",
        )

    # 5. Pricing negotiation - NORMAL PRIORITY
    if _contains_any(message, PRICING_KEYWORDS) or category == "pricing_negotiation":
        return EscalationResult(
            should_escalate=True,
            reason="Pricing negotiation detected. Escalating to sales team.",
            priority=EscalationPriority.NORMAL,
            category="pricing",
        )

    # 6. Custom feature commitment - NORMAL PRIORITY
    if category == "custom_feature_request":
        promise_patterns = ["build", "custom feature", "guarantee", "promise", "commit"]
        if any(p in message.lower() for p in promise_patterns):
            return EscalationResult(
                should_escalate=True,
                reason="Custom feature request. Escalating to product team.",
                priority=EscalationPriority.NORMAL,
                category="feature_commitment",
            )

    # 7. Human request - MEDIUM PRIORITY
    if _contains_any(message, HUMAN_REQUEST_KEYWORDS):
        return EscalationResult(
            should_escalate=True,
            reason="Customer requested human agent.",
            priority=EscalationPriority.MEDIUM,
            category="human_request",
        )

    # 8. Sentiment check - MEDIUM PRIORITY
    sentiment = estimate_sentiment(message)
    if sentiment < 0.3:
        return EscalationResult(
            should_escalate=True,
            reason=f"Highly negative sentiment detected (score: {sentiment:.2f}). Escalating for human review.",
            priority=EscalationPriority.MEDIUM,
            category="negative_sentiment",
        )

    # No escalation needed
    return EscalationResult(
        should_escalate=False,
        reason="",
        priority=EscalationPriority.NONE,
        category=category or "general",
    )
