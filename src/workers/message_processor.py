"""
Unified Message Processor — Kafka Consumer Worker

Consumes messages from fte.tickets.incoming and processes them through the
Customer Success agent. Handles customer resolution, conversation management,
agent execution, response storage, and metrics publishing.

PDF Reference: Exercise 2.4 (pages 42-47)
"""

import json
import time
import logging
from datetime import datetime, timezone

from agents import Runner

from src.agent.customer_success_agent import create_agent
from src.agent.formatters import format_response, format_escalation_response
from src.kafka_client import FTEKafkaProducer, FTEKafkaConsumer, TOPICS
from src.database import queries
from src.channels.email_sender import send_response_email, is_configured as smtp_configured
from src.channels.whatsapp_handler import WhatsAppHandler

logger = logging.getLogger(__name__)

# Channels that we support
VALID_CHANNELS = {"email", "whatsapp", "web_form"}

# Max conversation history messages to feed the agent
MAX_HISTORY_MESSAGES = 20

# Apology messages per channel when processing fails
APOLOGY_MESSAGES = {
    "email": (
        "We apologize for the inconvenience. Our team has been notified about your "
        "request and will get back to you shortly."
    ),
    "whatsapp": "Sorry, we hit a snag processing your message. Our team is on it!",
    "web_form": (
        "We're sorry — something went wrong processing your request. "
        "Our team has been notified and will follow up shortly."
    ),
}


class UnifiedMessageProcessor:
    """
    Kafka consumer that processes incoming support messages through the agent.

    Flow per message:
    1. Extract channel from message
    2. Resolve customer identity
    3. Get or create conversation (24h window reuse)
    4. Store inbound message
    5. Load conversation history
    6. Run agent via Runner.run()
    7. Store agent response (outbound message) with metrics
    8. Publish metrics to fte.metrics topic
    9. On error: send apology + publish to fte.escalations
    """

    def __init__(
        self,
        producer: FTEKafkaProducer | None = None,
        consumer: FTEKafkaConsumer | None = None,
    ):
        self.producer = producer
        self.consumer = consumer
        self._running = False

    async def start(self):
        """Initialize producer/consumer and begin consuming messages."""
        if not self.producer:
            self.producer = FTEKafkaProducer()
            await self.producer.start()

        if not self.consumer:
            self.consumer = FTEKafkaConsumer(
                topics=[TOPICS["tickets_incoming"]],
                group_id="fte-message-processor",
            )
            await self.consumer.start()

        self._running = True
        logger.info("UnifiedMessageProcessor started")
        await self.consumer.consume(self.process_message)

    async def stop(self):
        """Stop the consumer and producer."""
        self._running = False
        if self.consumer:
            await self.consumer.stop()
        if self.producer:
            await self.producer.stop()
        logger.info("UnifiedMessageProcessor stopped")

    async def process_message(self, topic: str, message: dict):
        """
        Main processing pipeline for a single incoming message.

        Expected message format:
        {
            "channel": "email" | "whatsapp" | "web_form",
            "content": "Customer message text",
            "customer_email": "user@example.com",   # for email/web_form
            "customer_phone": "+1234567890",         # for whatsapp
            "customer_name": "John Doe",             # optional
            "subject": "Issue subject",              # optional
            "message_id": "external-id",             # optional channel message ID
            "metadata": {}                           # optional extra data
        }
        """
        start_time = time.monotonic()
        channel = None
        customer = None
        conversation = None

        try:
            # 1. Extract and validate channel
            channel = message.get("channel", "").lower()
            if channel not in VALID_CHANNELS:
                logger.warning("Invalid channel '%s', defaulting to web_form", channel)
                channel = "web_form"

            content = message.get("content", "").strip()
            if not content:
                logger.warning("Empty message content, skipping")
                return

            logger.info("Processing %s message: %.80s...", channel, content)

            # 2. Resolve customer identity
            customer = await self.resolve_customer(message, channel)
            customer_id = customer["customer_id"]

            # 3. Get or create conversation
            conversation = await self.get_or_create_conversation(
                customer_id, channel, message
            )
            conversation_id = conversation["conversation_id"]

            # 4. Store inbound message
            await self.store_message(
                conversation_id=conversation_id,
                channel=channel,
                direction="inbound",
                role="customer",
                content=content,
                channel_message_id=message.get("message_id"),
            )

            # 5. Load conversation history
            history = await self.load_conversation_history(conversation_id)

            # Prepend customer context so the agent uses the real data, not guessed from the body
            customer_email = message.get("customer_email") or ""
            customer_phone = message.get("customer_phone") or ""
            customer_name = message.get("customer_name") or "Unknown"
            subject = message.get("subject") or ""
            context_prefix = (
                f"[SYSTEM CONTEXT — use this data, do NOT guess or extract from the message body]\n"
                f"Customer Email: {customer_email}\n"
                f"Customer Phone: {customer_phone}\n"
                f"Customer Name: {customer_name}\n"
                f"Subject: {subject}\n"
                f"Channel: {channel}\n"
                f"Customer ID: {customer_id}\n"
                f"Conversation ID: {conversation_id}\n"
            )
            if history and history[0].get("role") == "user":
                history[0]["content"] = context_prefix + "\n" + history[0]["content"]
            else:
                history.insert(0, {"role": "user", "content": context_prefix + "\n" + content})

            # 6. Run agent
            agent = create_agent(channel=channel)
            result = await Runner.run(agent, input=history)

            elapsed_ms = int((time.monotonic() - start_time) * 1000)

            # Extract response and metadata
            response_text = result.final_output or ""
            logger.info("final_output (%d chars): %.200s", len(response_text), response_text or "(empty)")

            tool_calls_list = []
            last_tool_output = ""
            for item in result.new_items:
                item_cls = type(item).__name__
                logger.info("Agent item: %s", item_cls)

                if item_cls == "ToolCallItem":
                    raw = item.raw_item
                    name = raw.get("name", "unknown") if isinstance(raw, dict) else getattr(raw, "name", "unknown")
                    call_id = raw.get("call_id", "") if isinstance(raw, dict) else getattr(raw, "call_id", "")
                    tool_calls_list.append({"name": name, "call_id": call_id})
                    logger.info("Tool call: %s", name)

                elif item_cls == "ToolCallOutputItem":
                    # output is the direct return value from the tool function
                    output = item.output
                    logger.info("Tool output type=%s: %.300s", type(output).__name__, str(output))
                    # Try to parse — could be str or dict
                    parsed = None
                    if isinstance(output, str):
                        try:
                            parsed = json.loads(output)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    elif isinstance(output, dict):
                        parsed = output
                    if parsed:
                        if "formatted_response" in parsed:
                            last_tool_output = parsed["formatted_response"]
                            logger.info("Got formatted_response (%d chars)", len(last_tool_output))
                        elif "message" in parsed:
                            last_tool_output = parsed["message"]
                            logger.info("Got message (%d chars)", len(last_tool_output))

                elif item_cls == "MessageOutputItem":
                    raw = item.raw_item
                    content = getattr(raw, "content", [])
                    for part in content:
                        text = getattr(part, "text", None)
                        if text:
                            last_tool_output = text
                            logger.info("Message text (%d chars): %.200s", len(text), text)

            # If final_output is empty, use extracted tool output
            if not response_text and last_tool_output:
                response_text = last_tool_output
                logger.info("Using tool output as response (%d chars)", len(response_text))

            # Fallback: if agent produced no response at all, run a simple completion
            if not response_text:
                logger.warning("Agent produced no response — running fallback generation")
                try:
                    from src.agent.customer_success_agent import _get_model
                    fallback_model = _get_model()
                    fallback_result = await Runner.run(
                        create_agent(channel=channel),
                        input=[
                            {"role": "user", "content": content},
                            {"role": "assistant", "content": "I'll help you with that. Let me respond directly."},
                            {"role": "user", "content": f"Please write a helpful {channel} response to the customer's message above. Be concise and helpful. Do NOT use any tools."},
                        ],
                    )
                    response_text = fallback_result.final_output or ""
                    logger.info("Fallback response (%d chars): %.200s", len(response_text), response_text)
                except Exception as fb_err:
                    logger.error("Fallback generation failed: %s", fb_err)
                    response_text = (
                        "Thank you for reaching out. Our team has received your message "
                        "and will get back to you shortly."
                    )

            # 7. Store agent response (outbound)
            await self.store_message(
                conversation_id=conversation_id,
                channel=channel,
                direction="outbound",
                role="agent",
                content=response_text,
                latency_ms=elapsed_ms,
                tool_calls=tool_calls_list,
            )

            # 8. Send response email to customer (for web_form and email channels)
            logger.info(
                "Step 8: channel=%s, response_text_len=%d, customer_email=%s, smtp_ok=%s",
                channel, len(response_text), message.get("customer_email"), smtp_configured(),
            )
            if channel in ("web_form", "email") and response_text:
                customer_email = message.get("customer_email")
                customer_name = message.get("customer_name")
                subject = message.get("subject", "Your Support Request")
                if customer_email:
                    email_sent = await send_response_email(
                        to_email=customer_email,
                        customer_name=customer_name,
                        subject=subject,
                        response_body=response_text,
                    )
                    logger.info("Email send result: %s", email_sent)
                else:
                    logger.warning("No customer_email in message, skipping email send")

            # 8b. Send WhatsApp reply (for whatsapp channel)
            if channel == "whatsapp" and response_text:
                customer_phone = message.get("customer_phone")
                if customer_phone:
                    try:
                        wa_handler = WhatsAppHandler()
                        chunks = wa_handler.format_response(response_text)
                        for chunk in chunks:
                            await wa_handler.send_message(customer_phone, chunk)
                        logger.info("WhatsApp reply sent to %s (%d chunks)", customer_phone, len(chunks))
                    except Exception as e:
                        logger.error("Failed to send WhatsApp reply: %s", e)
                else:
                    logger.warning("No customer_phone in message, skipping WhatsApp reply")

            # 9. Mark conversation as solved
            await queries.update_conversation_status(conversation_id, "solved")

            # 10. Publish metrics
            await self._publish_metrics(
                channel=channel,
                customer_id=customer_id,
                conversation_id=conversation_id,
                latency_ms=elapsed_ms,
                tool_calls_count=len(tool_calls_list),
                success=True,
            )

            logger.info(
                "Processed %s message in %dms (tools=%d)",
                channel, elapsed_ms, len(tool_calls_list),
            )

        except Exception as e:
            logger.error("Error processing message: %s", e, exc_info=True)
            await self.handle_error(message, e, channel, customer, conversation)

    async def resolve_customer(self, message: dict, channel: str) -> dict:
        """Find or create customer by email/phone from the message."""
        email = message.get("customer_email")
        phone = message.get("customer_phone")
        name = message.get("customer_name")

        return await queries.identify_customer(
            email=email,
            phone=phone,
            name=name,
            channel=channel,
        )

    async def get_or_create_conversation(
        self, customer_id: str, channel: str, message: dict
    ) -> dict:
        """Get active conversation or create new one (24h window reuse)."""
        return await queries.get_or_create_conversation(customer_id, channel)

    async def store_message(
        self,
        conversation_id: str,
        channel: str,
        direction: str,
        role: str,
        content: str,
        latency_ms: int | None = None,
        tool_calls: list | None = None,
        channel_message_id: str | None = None,
    ) -> str:
        """Store a message (inbound or outbound) in the database."""
        return await queries.add_message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            channel=channel,
            direction=direction,
            latency_ms=latency_ms,
            tool_calls=tool_calls,
            channel_message_id=channel_message_id,
            delivery_status="delivered" if direction == "outbound" else "received",
        )

    async def load_conversation_history(
        self, conversation_id: str
    ) -> list[dict]:
        """
        Load messages from the conversation and format them as OpenAI-style
        message dicts for Runner.run() input.
        """
        ctx = await queries.get_conversation_context(
            conversation_id, max_messages=MAX_HISTORY_MESSAGES
        )
        if "error" in ctx:
            return []

        messages = []
        for msg in ctx.get("messages", []):
            role = msg.get("role", "customer")
            content = msg.get("content", "")
            if role == "customer":
                messages.append({"role": "user", "content": content})
            elif role == "agent":
                messages.append({"role": "assistant", "content": content})

        return messages

    async def handle_error(
        self,
        message: dict,
        error: Exception,
        channel: str | None = None,
        customer: dict | None = None,
        conversation: dict | None = None,
    ):
        """Send apology message to customer and publish escalation event."""
        channel = channel or message.get("channel", "web_form")
        apology = APOLOGY_MESSAGES.get(channel, APOLOGY_MESSAGES["web_form"])

        # Store apology as outbound message if we have a conversation
        if conversation and conversation.get("conversation_id"):
            try:
                customer_name = customer.get("name") if customer else None
                formatted_apology = format_response(apology, channel, customer_name)
                await self.store_message(
                    conversation_id=conversation["conversation_id"],
                    channel=channel,
                    direction="outbound",
                    role="agent",
                    content=formatted_apology,
                )
            except Exception as e2:
                logger.error("Failed to store apology message: %s", e2)

        # Publish escalation event
        if self.producer:
            try:
                await self.producer.publish(
                    TOPICS["escalations"],
                    {
                        "event_type": "processing_error",
                        "channel": channel,
                        "customer_id": customer["customer_id"] if customer else None,
                        "conversation_id": (
                            conversation["conversation_id"] if conversation else None
                        ),
                        "error": str(error),
                        "original_message": message.get("content", "")[:500],
                    },
                    key=str(customer["customer_id"]) if customer else None,
                )
            except Exception as e2:
                logger.error("Failed to publish escalation: %s", e2)

        # Publish to DLQ
        if self.producer:
            try:
                await self.producer.publish(
                    TOPICS["dlq"],
                    {
                        "event_type": "processing_failure",
                        "source_topic": TOPICS["tickets_incoming"],
                        "original_message": message,
                        "error": str(error),
                        "error_type": type(error).__name__,
                    },
                )
            except Exception as e2:
                logger.error("Failed to publish to DLQ: %s", e2)

    async def _publish_metrics(
        self,
        channel: str,
        customer_id: str,
        conversation_id: str,
        latency_ms: int,
        tool_calls_count: int,
        success: bool,
    ):
        """Publish processing metrics to the fte.metrics topic."""
        if not self.producer:
            return

        try:
            await self.producer.publish(
                TOPICS["metrics"],
                {
                    "event_type": "message_processed",
                    "channel": channel,
                    "customer_id": customer_id,
                    "conversation_id": conversation_id,
                    "latency_ms": latency_ms,
                    "tool_calls_count": tool_calls_count,
                    "success": success,
                },
                key=customer_id,
            )
        except Exception as e:
            logger.error("Failed to publish metrics: %s", e)
