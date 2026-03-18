"""
Core Interaction Loop - Customer Success Agent Prototype

Workflow:
1. Identify customer (cross-channel)
2. Get or create conversation (with memory)
3. Normalize incoming message
4. Analyze sentiment (LLM-powered)
5. Check escalation rules BEFORE generating response
6. Search knowledge base for relevant docs
7. Call Gemini LLM to generate response (with conversation context)
8. Format response for the target channel
9. Store messages and update state
10. Return structured result
"""

import os
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from google import genai
from dotenv import load_dotenv

from src.agent.knowledge_base import KnowledgeBase, SearchResult
from src.agent.escalation import check_escalation, EscalationResult
from src.agent.formatter import Channel, format_response, format_escalation_response
from src.agent.customer import CustomerStore, CustomerProfile
from src.agent.memory import ConversationStore, Conversation, ConversationStatus
from src.agent.sentiment import SentimentAnalyzer


# Load environment
load_dotenv()


@dataclass
class TicketInput:
    """Incoming customer message with metadata."""
    message: str
    channel: Channel
    customer_email: str
    customer_name: str | None = None
    customer_phone: str | None = None
    subject: str | None = None
    category: str | None = None
    ticket_id: str | None = None
    timestamp: str | None = None


@dataclass
class AgentResponse:
    """Structured response from the agent."""
    ticket_id: str
    conversation_id: str
    customer_id: str
    response_text: str
    channel: Channel
    escalated: bool
    escalation_reason: str | None = None
    escalation_priority: str | None = None
    sentiment_score: float = 0.5
    sentiment_confidence: float = 0.5
    sentiment_trend: str = "stable"
    topics: list[str] = field(default_factory=list)
    knowledge_sources: list[str] = field(default_factory=list)
    conversation_status: str = "in_progress"
    is_returning_customer: bool = False
    channels_used: list[str] = field(default_factory=list)
    processing_time_ms: int = 0


# System prompt for Gemini - channel-aware with conversation context
SYSTEM_PROMPT = """You are a Customer Success agent for FlowCRM, a SaaS CRM platform for small businesses.

## Your Purpose
Handle routine customer support queries with speed, accuracy, and empathy.

## Rules
- ONLY answer using the provided knowledge base context. Do NOT make up information.
- If the knowledge base context does not contain the answer, say you don't have that information and suggest contacting support.
- NEVER discuss competitor products.
- NEVER promise features not documented.
- NEVER process refunds or offer discounts.
- NEVER share internal processes or system details.
- Be empathetic: acknowledge frustration before solving problems.
- Be concise and actionable.

## Channel: {channel}
{channel_instructions}

## Conversation Context
{conversation_context}

## Customer Sentiment
Current sentiment: {sentiment_label} (score: {sentiment_score:.2f})
Trend: {sentiment_trend}
{sentiment_guidance}

## Knowledge Base Context
{kb_context}
"""

CHANNEL_INSTRUCTIONS = {
    Channel.EMAIL: (
        "This is an EMAIL response. Write in a formal but warm tone. "
        "Provide detailed, structured information. "
        "Do NOT include greeting or signature - they will be added automatically. "
        "Keep your response body under 400 words."
    ),
    Channel.WHATSAPP: (
        "This is a WHATSAPP response. Be conversational and concise. "
        "Keep your response under 120 characters if possible. Maximum 200 characters. "
        "Use short, direct sentences. No formal structure needed. "
        "Do NOT include greeting or signature - they will be added automatically."
    ),
    Channel.WEB_FORM: (
        "This is a WEB FORM response. Use a semi-formal, helpful tone. "
        "Provide clear steps when applicable. "
        "Do NOT include greeting or signature - they will be added automatically. "
        "Keep your response body under 250 words."
    ),
}


def _sentiment_label(score: float) -> str:
    if score >= 0.7:
        return "positive"
    elif score >= 0.4:
        return "neutral"
    else:
        return "negative"


def _sentiment_guidance(score: float, trend: str) -> str:
    parts = []
    if score < 0.4:
        parts.append("Customer seems frustrated. Lead with empathy and acknowledgment.")
    if trend == "declining":
        parts.append("Sentiment is declining. Be extra careful and supportive.")
    if trend == "improving":
        parts.append("Sentiment is improving. Keep up the helpful approach.")
    return " ".join(parts) if parts else "Customer tone is neutral/positive."


class CustomerSuccessAgent:
    def __init__(
        self,
        knowledge_base: KnowledgeBase | None = None,
        customer_store: CustomerStore | None = None,
        conversation_store: ConversationStore | None = None,
        sentiment_analyzer: SentimentAnalyzer | None = None,
    ):
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.kb = knowledge_base or KnowledgeBase()
        self.customers = customer_store or CustomerStore()
        self.conversations = conversation_store or ConversationStore()
        self.sentiment = sentiment_analyzer or SentimentAnalyzer()
        self._ticket_counter = 0

    def _generate_ticket_id(self) -> str:
        self._ticket_counter += 1
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"TKT-{ts}-{self._ticket_counter:04d}"

    def _normalize_message(self, ticket: TicketInput) -> str:
        """Normalize message regardless of source channel."""
        msg = ticket.message.strip() if ticket.message else ""
        return " ".join(msg.split())

    def process_ticket(self, ticket: TicketInput) -> AgentResponse:
        """
        Process a customer ticket through the full pipeline.

        Workflow:
        1. Identify customer
        2. Get/create conversation
        3. Normalize message
        4. Analyze sentiment (LLM)
        5. Check escalation
        6. Search KB
        7. Generate LLM response (with conversation context)
        8. Format for channel
        9. Store messages & update state
        """
        start_time = datetime.now(timezone.utc)
        ticket_id = ticket.ticket_id or self._generate_ticket_id()

        # Step 1: Identify customer
        customer = self.customers.identify(
            email=ticket.customer_email,
            phone=ticket.customer_phone,
            name=ticket.customer_name,
            channel=ticket.channel.value,
        )
        is_returning = customer.total_interactions > 1

        # Step 2: Get or create conversation
        conversation = self.conversations.get_or_create_conversation(
            customer_id=customer.customer_id,
            channel=ticket.channel.value,
        )

        # Step 3: Normalize message
        normalized_msg = self._normalize_message(ticket)

        # Handle empty messages
        if not normalized_msg:
            response_text = format_response(
                "It looks like your message was empty. Could you please describe the issue you need help with?",
                ticket.channel,
                ticket.customer_name,
            )
            self.conversations.add_message(
                conversation, "customer", "", ticket.channel.value
            )
            self.conversations.add_message(
                conversation, "agent", response_text, ticket.channel.value
            )
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            return AgentResponse(
                ticket_id=ticket_id,
                conversation_id=conversation.conversation_id,
                customer_id=customer.customer_id,
                response_text=response_text,
                channel=ticket.channel,
                escalated=False,
                sentiment_score=0.5,
                sentiment_confidence=1.0,
                sentiment_trend="stable",
                conversation_status=conversation.status.value,
                is_returning_customer=is_returning,
                channels_used=sorted(customer.channels_used),
                processing_time_ms=int(elapsed),
            )

        # Step 4: Analyze sentiment (LLM-powered)
        sentiment_result = self.sentiment.analyze(normalized_msg)
        sentiment_score = sentiment_result["score"]
        sentiment_confidence = sentiment_result["confidence"]
        topics = sentiment_result["topics"]

        # Store customer message with sentiment and topics
        self.conversations.add_message(
            conversation,
            "customer",
            normalized_msg,
            ticket.channel.value,
            sentiment_score=sentiment_score,
            topics=topics,
        )

        # Step 5: Check escalation BEFORE generating response
        esc_result = check_escalation(normalized_msg, ticket.category)

        # Also escalate if LLM sentiment is very negative
        if not esc_result.should_escalate and sentiment_score < 0.3:
            esc_result = EscalationResult(
                should_escalate=True,
                reason=f"Highly negative sentiment detected (LLM score: {sentiment_score:.2f}).",
                priority=__import__("src.agent.escalation", fromlist=["EscalationPriority"]).EscalationPriority.MEDIUM,
                category="negative_sentiment",
            )

        if esc_result.should_escalate:
            response_text = format_escalation_response(
                esc_result.category,
                ticket.channel,
                ticket.customer_name,
            )
            # Store agent response and update status
            self.conversations.add_message(
                conversation, "agent", response_text, ticket.channel.value
            )
            self.conversations.update_status(
                conversation, ConversationStatus.ESCALATED, esc_result.reason
            )

            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            return AgentResponse(
                ticket_id=ticket_id,
                conversation_id=conversation.conversation_id,
                customer_id=customer.customer_id,
                response_text=response_text,
                channel=ticket.channel,
                escalated=True,
                escalation_reason=esc_result.reason,
                escalation_priority=esc_result.priority.value,
                sentiment_score=sentiment_score,
                sentiment_confidence=sentiment_confidence,
                sentiment_trend=conversation.sentiment_trend,
                topics=topics,
                conversation_status=conversation.status.value,
                is_returning_customer=is_returning,
                channels_used=sorted(customer.channels_used),
                processing_time_ms=int(elapsed),
            )

        # Step 6: Search knowledge base
        kb_results = self.kb.search(normalized_msg, max_results=3)
        kb_context = self.kb.format_results_for_llm(kb_results)
        knowledge_sources = [r.section_title for r in kb_results]

        # Step 7: Generate response via Gemini (with conversation context)
        conv_context = conversation.get_context_summary(max_messages=6)
        trend = conversation.sentiment_trend

        system = SYSTEM_PROMPT.format(
            channel=ticket.channel.value,
            channel_instructions=CHANNEL_INSTRUCTIONS[ticket.channel],
            conversation_context=conv_context,
            sentiment_score=sentiment_score,
            sentiment_label=_sentiment_label(sentiment_score),
            sentiment_trend=trend,
            sentiment_guidance=_sentiment_guidance(sentiment_score, trend),
            kb_context=kb_context,
        )

        user_prompt = f"Customer message: {normalized_msg}"
        if ticket.subject:
            user_prompt = f"Subject: {ticket.subject}\n{user_prompt}"
        if is_returning:
            user_prompt += "\n(Note: This is a returning customer. Acknowledge their history if relevant.)"

        try:
            llm_response = self.client.models.generate_content(
                model=self.model_name,
                contents=system + "\n\n" + user_prompt,
            )
            raw_response = llm_response.text.strip()
        except Exception as e:
            print(f"[LLM ERROR] {type(e).__name__}: {e}")
            raw_response = (
                "I apologize, but I'm having trouble processing your request right now. "
                "Please try again in a moment, or our support team will follow up with you shortly."
            )

        # Step 8: Format for channel
        response_text = format_response(
            raw_response,
            ticket.channel,
            ticket.customer_name,
        )

        # Step 9: Store agent response
        self.conversations.add_message(
            conversation, "agent", response_text, ticket.channel.value
        )

        elapsed = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        return AgentResponse(
            ticket_id=ticket_id,
            conversation_id=conversation.conversation_id,
            customer_id=customer.customer_id,
            response_text=response_text,
            channel=ticket.channel,
            escalated=False,
            sentiment_score=sentiment_score,
            sentiment_confidence=sentiment_confidence,
            sentiment_trend=trend,
            topics=topics,
            knowledge_sources=knowledge_sources,
            conversation_status=conversation.status.value,
            is_returning_customer=is_returning,
            channels_used=sorted(customer.channels_used),
            processing_time_ms=int(elapsed),
        )


def process_ticket_from_dict(ticket_dict: dict) -> AgentResponse:
    """Convenience function to process a ticket from a JSON dict."""
    channel_str = ticket_dict.get("channel", "web_form")
    channel = Channel(channel_str)

    ticket = TicketInput(
        message=ticket_dict.get("message", ""),
        channel=channel,
        customer_email=ticket_dict.get("customer_email", "unknown@unknown.com"),
        customer_name=ticket_dict.get("customer_name"),
        customer_phone=ticket_dict.get("customer_phone"),
        subject=ticket_dict.get("subject"),
        category=ticket_dict.get("category"),
        ticket_id=ticket_dict.get("ticket_id"),
    )

    agent = CustomerSuccessAgent()
    return agent.process_ticket(ticket)
