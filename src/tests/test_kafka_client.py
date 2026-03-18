"""
Tests for Kafka client — validates structure and configuration
without requiring a live Kafka broker.
"""

import json
import pytest
from src.kafka_client import FTEKafkaProducer, FTEKafkaConsumer, TOPICS


class TestKafkaTopics:
    """Verify topic configuration matches PDF spec."""

    def test_nine_topics_defined(self):
        assert len(TOPICS) == 9

    def test_all_topic_names_prefixed(self):
        for key, topic in TOPICS.items():
            assert topic.startswith("fte."), f"Topic {key} missing fte. prefix: {topic}"

    def test_required_topics_exist(self):
        required = [
            "tickets_incoming",
            "email_inbound",
            "whatsapp_inbound",
            "webform_inbound",
            "email_outbound",
            "whatsapp_outbound",
            "escalations",
            "metrics",
            "dlq",
        ]
        for key in required:
            assert key in TOPICS, f"Missing topic key: {key}"

    def test_topic_values_unique(self):
        values = list(TOPICS.values())
        assert len(values) == len(set(values)), "Duplicate topic names found"


class TestFTEKafkaProducer:
    """Verify producer initialization."""

    def test_producer_init_default_bootstrap(self):
        p = FTEKafkaProducer()
        assert p._bootstrap == "localhost:9092"

    def test_producer_init_custom_bootstrap(self):
        p = FTEKafkaProducer("kafka:9092")
        assert p._bootstrap == "kafka:9092"

    def test_producer_not_started(self):
        p = FTEKafkaProducer()
        assert p.producer is None

    @pytest.mark.asyncio
    async def test_publish_without_start_raises(self):
        p = FTEKafkaProducer()
        with pytest.raises(RuntimeError, match="not started"):
            await p.publish("test", {"key": "value"})


class TestFTEKafkaConsumer:
    """Verify consumer initialization."""

    def test_consumer_init(self):
        c = FTEKafkaConsumer(
            topics=[TOPICS["tickets_incoming"]],
            group_id="test-group",
        )
        assert c._topics == ["fte.tickets.incoming"]
        assert c._group_id == "test-group"

    def test_consumer_multiple_topics(self):
        c = FTEKafkaConsumer(
            topics=[TOPICS["email_inbound"], TOPICS["whatsapp_inbound"]],
            group_id="multi-group",
        )
        assert len(c._topics) == 2

    def test_consumer_not_started(self):
        c = FTEKafkaConsumer(topics=["test"], group_id="g")
        assert c.consumer is None

    @pytest.mark.asyncio
    async def test_consume_without_start_raises(self):
        c = FTEKafkaConsumer(topics=["test"], group_id="g")
        with pytest.raises(RuntimeError, match="not started"):
            await c.consume(lambda t, v: None)
