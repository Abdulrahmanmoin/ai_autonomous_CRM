"""
Conversation Memory Module

Stores conversation history per customer across all channels.
Supports multi-turn conversations, topic tracking, and resolution status.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class ConversationStatus(str, Enum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    SOLVED = "solved"
    PENDING = "pending"
    ESCALATED = "escalated"


@dataclass
class Message:
    role: str  # "customer" or "agent"
    content: str
    channel: str
    timestamp: str
    sentiment_score: float | None = None
    topics: list[str] = field(default_factory=list)


@dataclass
class Conversation:
    conversation_id: str
    customer_id: str  # email address
    status: ConversationStatus = ConversationStatus.NEW
    initial_channel: str = ""
    current_channel: str = ""
    channels_used: set[str] = field(default_factory=set)
    messages: list[Message] = field(default_factory=list)
    topics: set[str] = field(default_factory=set)
    sentiment_history: list[float] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    resolved_at: str | None = None
    escalated_at: str | None = None
    escalation_reason: str | None = None

    @property
    def message_count(self) -> int:
        return len(self.messages)

    @property
    def latest_sentiment(self) -> float | None:
        return self.sentiment_history[-1] if self.sentiment_history else None

    @property
    def sentiment_trend(self) -> str:
        """Returns 'improving', 'declining', or 'stable'."""
        if len(self.sentiment_history) < 2:
            return "stable"
        recent = self.sentiment_history[-1]
        previous = self.sentiment_history[-2]
        diff = recent - previous
        if diff > 0.15:
            return "improving"
        elif diff < -0.15:
            return "declining"
        return "stable"

    def get_context_summary(self, max_messages: int = 10) -> str:
        """Get recent conversation context formatted for LLM."""
        if not self.messages:
            return "No previous conversation history."

        recent = self.messages[-max_messages:]
        lines = [f"Conversation started on channel: {self.initial_channel}"]
        if len(self.channels_used) > 1:
            lines.append(f"Customer has used channels: {', '.join(self.channels_used)}")
        if self.topics:
            lines.append(f"Topics discussed: {', '.join(self.topics)}")

        lines.append(f"\nRecent messages ({len(recent)} of {len(self.messages)}):")
        for msg in recent:
            role_label = "Customer" if msg.role == "customer" else "Agent"
            channel_note = f" [{msg.channel}]" if len(self.channels_used) > 1 else ""
            lines.append(f"  {role_label}{channel_note}: {msg.content[:200]}")

        return "\n".join(lines)


# Conversation timeout: 24 hours of inactivity = new conversation
CONVERSATION_TIMEOUT_HOURS = 24


class ConversationStore:
    """In-memory conversation store. Will be PostgreSQL in production."""

    def __init__(self):
        # customer_id -> list of conversations (most recent last)
        self._conversations: dict[str, list[Conversation]] = {}
        self._conv_counter = 0

    def _generate_conv_id(self) -> str:
        self._conv_counter += 1
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"CONV-{ts}-{self._conv_counter:04d}"

    def _is_timed_out(self, conv: Conversation) -> bool:
        """Check if conversation has timed out (24h inactivity)."""
        if not conv.updated_at:
            return True
        try:
            last = datetime.fromisoformat(conv.updated_at)
            now = datetime.now(timezone.utc)
            hours = (now - last).total_seconds() / 3600
            return hours > CONVERSATION_TIMEOUT_HOURS
        except (ValueError, TypeError):
            return True

    def get_or_create_conversation(
        self, customer_id: str, channel: str
    ) -> Conversation:
        """
        Get the active conversation for a customer, or create a new one.
        A conversation times out after 24 hours of inactivity.
        """
        now = datetime.now(timezone.utc).isoformat()

        if customer_id in self._conversations:
            convs = self._conversations[customer_id]
            # Find the latest non-closed, non-timed-out conversation
            for conv in reversed(convs):
                if conv.status not in (
                    ConversationStatus.SOLVED,
                    ConversationStatus.ESCALATED,
                ) and not self._is_timed_out(conv):
                    # Reuse this conversation
                    conv.current_channel = channel
                    conv.channels_used.add(channel)
                    conv.updated_at = now
                    return conv

        # Create new conversation
        conv = Conversation(
            conversation_id=self._generate_conv_id(),
            customer_id=customer_id,
            status=ConversationStatus.NEW,
            initial_channel=channel,
            current_channel=channel,
            channels_used={channel},
            created_at=now,
            updated_at=now,
        )

        if customer_id not in self._conversations:
            self._conversations[customer_id] = []
        self._conversations[customer_id].append(conv)
        return conv

    def add_message(
        self,
        conversation: Conversation,
        role: str,
        content: str,
        channel: str,
        sentiment_score: float | None = None,
        topics: list[str] | None = None,
    ) -> Message:
        """Add a message to a conversation."""
        now = datetime.now(timezone.utc).isoformat()
        msg = Message(
            role=role,
            content=content,
            channel=channel,
            timestamp=now,
            sentiment_score=sentiment_score,
            topics=topics or [],
        )
        conversation.messages.append(msg)
        conversation.updated_at = now

        # Update conversation-level tracking
        if sentiment_score is not None:
            conversation.sentiment_history.append(sentiment_score)
        if topics:
            conversation.topics.update(topics)
        if conversation.status == ConversationStatus.NEW:
            conversation.status = ConversationStatus.IN_PROGRESS

        return msg

    def update_status(
        self,
        conversation: Conversation,
        status: ConversationStatus,
        reason: str | None = None,
    ):
        """Update conversation status."""
        now = datetime.now(timezone.utc).isoformat()
        conversation.status = status
        conversation.updated_at = now
        if status == ConversationStatus.SOLVED:
            conversation.resolved_at = now
        elif status == ConversationStatus.ESCALATED:
            conversation.escalated_at = now
            conversation.escalation_reason = reason

    def get_customer_history(self, customer_id: str) -> list[Conversation]:
        """Get all conversations for a customer (across all channels)."""
        return self._conversations.get(customer_id, [])

    def get_conversation_by_id(self, conversation_id: str) -> Conversation | None:
        """Look up a conversation by its ID."""
        for convs in self._conversations.values():
            for conv in convs:
                if conv.conversation_id == conversation_id:
                    return conv
        return None

    def get_active_conversations(self) -> list[Conversation]:
        """Get all active (non-resolved) conversations."""
        active = []
        for convs in self._conversations.values():
            for conv in convs:
                if conv.status in (ConversationStatus.NEW, ConversationStatus.IN_PROGRESS):
                    active.append(conv)
        return active
