"""
Kafka Event Streaming Client — Production

Provides FTEKafkaProducer and FTEKafkaConsumer wrappers around aiokafka
with JSON serialization, timestamp injection, and topic definitions.

PDF Reference: Exercise 2.5 (pages 47-48)
"""

import json
import os
import logging
from datetime import datetime, timezone
from typing import Callable, Awaitable

from aiokafka import AIOKafkaProducer, AIOKafkaConsumer

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

# Topic definitions for multi-channel FTE (PDF page 47)
TOPICS = {
    # Incoming tickets from all channels (unified queue)
    "tickets_incoming": "fte.tickets.incoming",
    # Channel-specific inbound
    "email_inbound": "fte.channels.email.inbound",
    "whatsapp_inbound": "fte.channels.whatsapp.inbound",
    "webform_inbound": "fte.channels.webform.inbound",
    # Channel-specific outbound
    "email_outbound": "fte.channels.email.outbound",
    "whatsapp_outbound": "fte.channels.whatsapp.outbound",
    # Escalations
    "escalations": "fte.escalations",
    # Metrics and monitoring
    "metrics": "fte.metrics",
    # Dead letter queue for failed processing
    "dlq": "fte.dlq",
}


class FTEKafkaProducer:
    """Async Kafka producer with JSON serialization."""

    def __init__(self, bootstrap_servers: str | None = None):
        self._bootstrap = bootstrap_servers or KAFKA_BOOTSTRAP_SERVERS
        self.producer: AIOKafkaProducer | None = None

    async def start(self):
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        await self.producer.start()
        logger.info("Kafka producer started (%s)", self._bootstrap)

    async def stop(self):
        if self.producer:
            await self.producer.stop()
            self.producer = None
            logger.info("Kafka producer stopped")

    async def publish(self, topic: str, event: dict, key: str | None = None):
        """Publish an event to a Kafka topic with automatic timestamp."""
        if not self.producer:
            raise RuntimeError("Producer not started. Call start() first.")
        event["timestamp"] = datetime.now(timezone.utc).isoformat()
        await self.producer.send_and_wait(topic, value=event, key=key)
        logger.debug("Published to %s: %s", topic, event.get("event_type", "unknown"))


class FTEKafkaConsumer:
    """Async Kafka consumer with JSON deserialization."""

    def __init__(
        self,
        topics: list[str],
        group_id: str,
        bootstrap_servers: str | None = None,
    ):
        self._bootstrap = bootstrap_servers or KAFKA_BOOTSTRAP_SERVERS
        self._topics = topics
        self._group_id = group_id
        self.consumer: AIOKafkaConsumer | None = None

    async def start(self):
        self.consumer = AIOKafkaConsumer(
            *self._topics,
            bootstrap_servers=self._bootstrap,
            group_id=self._group_id,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            auto_offset_reset="earliest",
        )
        await self.consumer.start()
        logger.info(
            "Kafka consumer started (group=%s, topics=%s)",
            self._group_id,
            self._topics,
        )

    async def stop(self):
        if self.consumer:
            await self.consumer.stop()
            self.consumer = None
            logger.info("Kafka consumer stopped (group=%s)", self._group_id)

    async def consume(self, handler: Callable[[str, dict], Awaitable[None]]):
        """Consume messages and call handler(topic, value) for each."""
        if not self.consumer:
            raise RuntimeError("Consumer not started. Call start() first.")
        async for msg in self.consumer:
            try:
                await handler(msg.topic, msg.value)
            except Exception as e:
                logger.error(
                    "Error processing message from %s: %s", msg.topic, e, exc_info=True
                )
