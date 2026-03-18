"""
Metrics Collector — Kafka Consumer Worker

Consumes metric events from fte.metrics topic and persists them
to the agent_metrics table via queries.record_metric().
Logs summary stats periodically.

PDF Reference: Exercise 2.4 (pages 42-47)
"""

import logging
import time
from collections import defaultdict

from src.kafka_client import FTEKafkaConsumer, TOPICS
from src.database import queries

logger = logging.getLogger(__name__)

# How often to log summary stats (in number of processed events)
SUMMARY_INTERVAL = 50


class MetricsCollector:
    """
    Kafka consumer that reads from fte.metrics and writes to agent_metrics table.

    Tracks running stats and logs a summary every SUMMARY_INTERVAL events.
    """

    def __init__(self, consumer: FTEKafkaConsumer | None = None):
        self.consumer = consumer
        self._running = False
        self._event_count = 0
        self._stats = defaultdict(lambda: {
            "count": 0,
            "total_latency_ms": 0,
            "total_tool_calls": 0,
            "errors": 0,
        })

    async def start(self):
        """Initialize consumer and begin consuming metrics."""
        if not self.consumer:
            self.consumer = FTEKafkaConsumer(
                topics=[TOPICS["metrics"]],
                group_id="fte-metrics-collector",
            )
        await self.consumer.start()

        self._running = True
        logger.info("MetricsCollector started")
        await self.consumer.consume(self.process_metric)

    async def stop(self):
        """Stop the consumer."""
        self._running = False
        if self.consumer:
            await self.consumer.stop()
        logger.info("MetricsCollector stopped")

    async def process_metric(self, topic: str, event: dict):
        """
        Process a single metric event from Kafka.

        Expected event format:
        {
            "event_type": "message_processed",
            "channel": "email" | "whatsapp" | "web_form",
            "customer_id": "uuid",
            "conversation_id": "uuid",
            "latency_ms": 1234,
            "tool_calls_count": 3,
            "success": true,
            "timestamp": "ISO8601"
        }
        """
        try:
            event_type = event.get("event_type", "unknown")
            channel = event.get("channel")
            latency_ms = event.get("latency_ms", 0)
            tool_calls_count = event.get("tool_calls_count", 0)
            success = event.get("success", True)

            # Write latency metric
            await queries.record_metric(
                metric_name="response_latency_ms",
                metric_value=float(latency_ms),
                channel=channel,
                dimensions={
                    "event_type": event_type,
                    "conversation_id": event.get("conversation_id"),
                    "success": success,
                },
            )

            # Write tool calls metric
            if tool_calls_count > 0:
                await queries.record_metric(
                    metric_name="tool_calls_count",
                    metric_value=float(tool_calls_count),
                    channel=channel,
                    dimensions={
                        "conversation_id": event.get("conversation_id"),
                    },
                )

            # Track running stats
            ch = channel or "unknown"
            self._stats[ch]["count"] += 1
            self._stats[ch]["total_latency_ms"] += latency_ms
            self._stats[ch]["total_tool_calls"] += tool_calls_count
            if not success:
                self._stats[ch]["errors"] += 1

            self._event_count += 1

            # Log summary periodically
            if self._event_count % SUMMARY_INTERVAL == 0:
                self._log_summary()

        except Exception as e:
            logger.error("Failed to process metric event: %s", e, exc_info=True)

    def _log_summary(self):
        """Log aggregated stats summary."""
        logger.info("=== Metrics Summary (after %d events) ===", self._event_count)
        for channel, stats in sorted(self._stats.items()):
            count = stats["count"]
            avg_latency = (
                stats["total_latency_ms"] / count if count > 0 else 0
            )
            avg_tools = (
                stats["total_tool_calls"] / count if count > 0 else 0
            )
            logger.info(
                "  %s: %d msgs, avg_latency=%dms, avg_tools=%.1f, errors=%d",
                channel, count, avg_latency, avg_tools, stats["errors"],
            )

    def get_stats(self) -> dict:
        """Return current stats for inspection/testing."""
        return {
            "total_events": self._event_count,
            "channels": dict(self._stats),
        }
