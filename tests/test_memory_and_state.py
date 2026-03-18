"""
Milestone 3 Validation Tests - Memory and State

Tests:
1. Conversation memory persists across turns
2. Cross-channel customer identification (email <-> phone)
3. LLM sentiment analysis produces scores
4. Escalation triggers on low sentiment
5. Topics tracked per conversation
6. Resolution status lifecycle
7. Cross-channel scenarios (3+)

Usage:
    python -m tests.test_memory_and_state
"""

import sys
import time
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.agent.core import CustomerSuccessAgent, TicketInput, AgentResponse
from src.agent.formatter import Channel
from src.agent.customer import CustomerStore
from src.agent.memory import ConversationStore, ConversationStatus
from src.agent.sentiment import SentimentAnalyzer


def separator(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def test_customer_identification():
    """Test cross-channel customer identification."""
    separator("TEST: Customer Identification")

    store = CustomerStore()

    # 1. Customer first contacts via email
    c1 = store.identify(email="ali@startup.com", name="Ali Khan", channel="email")
    print(f"1. Email contact: id={c1.customer_id}, channels={c1.channels_used}")
    assert c1.customer_id == "ali@startup.com"
    assert "email" in c1.channels_used

    # 2. Same customer contacts via WhatsApp with phone
    c2 = store.identify(
        email="ali@startup.com", phone="+923001234516", name="Ali Khan", channel="whatsapp"
    )
    print(f"2. WhatsApp contact (with email): id={c2.customer_id}, channels={c2.channels_used}")
    assert c2.customer_id == c1.customer_id  # Same customer!
    assert c2.channels_used == {"email", "whatsapp"}
    assert c2.total_interactions == 2

    # 3. Another WhatsApp message with only phone (no email)
    c3 = store.identify(phone="+923001234516", channel="whatsapp")
    print(f"3. WhatsApp (phone only): id={c3.customer_id}, channels={c3.channels_used}")
    assert c3.customer_id == c1.customer_id  # Still same customer via phone lookup!
    assert c3.total_interactions == 3

    # 4. New customer via web form
    c4 = store.identify(email="sara@agency.io", name="Sara Ahmed", channel="web_form")
    print(f"4. New customer: id={c4.customer_id}, channels={c4.channels_used}")
    assert c4.customer_id == "sara@agency.io"
    assert c4.total_interactions == 1

    # 5. WhatsApp with unknown phone (no email match)
    c5 = store.identify(phone="+923009999999", channel="whatsapp")
    print(f"5. Unknown WhatsApp: id={c5.customer_id}, channels={c5.channels_used}")
    assert "whatsapp:+923009999999" == c5.customer_id

    print(f"\nTotal customers: {store.count()}")
    assert store.count() == 3  # ali, sara, unknown

    print("\nPASS: Customer identification works correctly\n")


def test_conversation_memory():
    """Test conversation memory persists across turns."""
    separator("TEST: Conversation Memory")

    store = ConversationStore()

    # Turn 1: Customer starts on email
    conv = store.get_or_create_conversation("ali@startup.com", "email")
    print(f"1. Created conversation: {conv.conversation_id}")
    store.add_message(conv, "customer", "I can't log in", "email", sentiment_score=0.5, topics=["login"])
    store.add_message(conv, "agent", "Try resetting your password", "email")

    assert conv.message_count == 2
    assert conv.status == ConversationStatus.IN_PROGRESS
    assert "login" in conv.topics

    # Turn 2: Same customer continues on same channel
    conv2 = store.get_or_create_conversation("ali@startup.com", "email")
    print(f"2. Same conversation: {conv2.conversation_id} (should match)")
    assert conv2.conversation_id == conv.conversation_id  # Same conversation!
    store.add_message(conv2, "customer", "Still not working", "email", sentiment_score=0.35, topics=["login", "password"])

    assert conv2.message_count == 3
    assert "password" in conv2.topics
    print(f"   Topics: {conv2.topics}")
    print(f"   Sentiment history: {conv2.sentiment_history}")

    # Turn 3: Customer switches to WhatsApp
    conv3 = store.get_or_create_conversation("ali@startup.com", "whatsapp")
    print(f"3. Cross-channel: {conv3.conversation_id} (should still match)")
    assert conv3.conversation_id == conv.conversation_id  # SAME conversation, different channel!
    assert conv3.channels_used == {"email", "whatsapp"}
    store.add_message(conv3, "customer", "My login is broken", "whatsapp", sentiment_score=0.25)

    print(f"   Channels used: {conv3.channels_used}")
    print(f"   Sentiment trend: {conv3.sentiment_trend}")
    assert conv3.sentiment_trend == "stable" or conv3.sentiment_trend == "declining"

    # Context summary should show cross-channel history
    summary = conv3.get_context_summary()
    print(f"\n   Context summary:\n{summary}\n")
    assert "email" in summary.lower()
    assert "whatsapp" in summary.lower()

    print("PASS: Conversation memory persists across turns and channels\n")


def test_resolution_status_lifecycle():
    """Test resolution status transitions."""
    separator("TEST: Resolution Status Lifecycle")

    store = ConversationStore()

    conv = store.get_or_create_conversation("test@test.com", "web_form")
    print(f"1. New conversation: status={conv.status.value}")
    assert conv.status == ConversationStatus.NEW

    store.add_message(conv, "customer", "Help me", "web_form")
    print(f"2. After first message: status={conv.status.value}")
    assert conv.status == ConversationStatus.IN_PROGRESS

    store.update_status(conv, ConversationStatus.SOLVED)
    print(f"3. Solved: status={conv.status.value}, resolved_at={conv.resolved_at}")
    assert conv.status == ConversationStatus.SOLVED
    assert conv.resolved_at is not None

    # New conversation after solved
    conv2 = store.get_or_create_conversation("test@test.com", "web_form")
    print(f"4. New conversation after solve: id={conv2.conversation_id}")
    assert conv2.conversation_id != conv.conversation_id  # New conversation!

    # Test escalation status
    store.add_message(conv2, "customer", "I want a refund!", "web_form")
    store.update_status(conv2, ConversationStatus.ESCALATED, "Refund request")
    print(f"5. Escalated: status={conv2.status.value}, reason={conv2.escalation_reason}")
    assert conv2.status == ConversationStatus.ESCALATED
    assert conv2.escalated_at is not None

    # History should show both conversations
    history = store.get_customer_history("test@test.com")
    print(f"6. Customer history: {len(history)} conversations")
    assert len(history) == 2

    print("\nPASS: Resolution status lifecycle works correctly\n")


def test_sentiment_analysis():
    """Test LLM-powered sentiment analysis."""
    separator("TEST: Sentiment Analysis (LLM)")

    if not os.getenv("GEMINI_API_KEY"):
        print("SKIP: GEMINI_API_KEY not set\n")
        return

    from dotenv import load_dotenv
    load_dotenv()
    analyzer = SentimentAnalyzer()

    test_cases = [
        ("How do I reset my password?", 0.35, 0.75, "neutral"),
        ("This is TERRIBLE! WORST product!", 0.0, 0.35, "negative"),
        ("Thanks, that fixed my issue!", 0.65, 1.0, "positive"),
        ("I can't log in", 0.2, 0.6, "slightly negative"),
    ]

    for msg, low, high, label in test_cases:
        result = analyzer.analyze(msg)
        score = result["score"]
        topics = result["topics"]
        status = "OK" if low <= score <= high else "WARN"
        print(f"  {status}: '{msg[:50]}' -> score={score:.2f}, topics={topics}")
        time.sleep(2)  # Rate limit

    print("\nPASS: Sentiment analysis produces scores and topics\n")


def test_full_cross_channel_scenarios():
    """Test 3 complete cross-channel scenarios with the full agent."""
    separator("TEST: Full Cross-Channel Scenarios (with LLM)")

    if not os.getenv("GEMINI_API_KEY"):
        print("SKIP: GEMINI_API_KEY not set\n")
        return

    from dotenv import load_dotenv
    load_dotenv()

    # Shared stores across all scenarios
    customer_store = CustomerStore()
    conversation_store = ConversationStore()

    agent = CustomerSuccessAgent(
        customer_store=customer_store,
        conversation_store=conversation_store,
    )

    DELAY = 15  # seconds between LLM calls to respect 5 req/min rate limit

    # --- Scenario 1: Customer emails, then follows up on WhatsApp ---
    print("--- Scenario 1: Email -> WhatsApp follow-up ---\n")

    r1 = agent.process_ticket(TicketInput(
        message="My Gmail integration keeps disconnecting every day.",
        channel=Channel.EMAIL,
        customer_email="fatima@leads.com",
        customer_name="Fatima Noor",
    ))
    print(f"  Turn 1 (email): escalated={r1.escalated}, sentiment={r1.sentiment_score:.2f}")
    print(f"    Topics: {r1.topics}")
    print(f"    Response: {r1.response_text[:120]}...")
    time.sleep(DELAY)

    r2 = agent.process_ticket(TicketInput(
        message="Still having the same Gmail issue. Any update?",
        channel=Channel.WHATSAPP,
        customer_email="fatima@leads.com",
        customer_name="Fatima Noor",
        customer_phone="+923001234504",
    ))
    print(f"  Turn 2 (whatsapp): escalated={r2.escalated}, sentiment={r2.sentiment_score:.2f}")
    print(f"    Is returning: {r2.is_returning_customer}")
    print(f"    Channels used: {r2.channels_used}")
    print(f"    Response: {r2.response_text[:120]}...")

    assert r2.is_returning_customer, "Should recognize returning customer"
    assert "whatsapp" in r2.channels_used and "email" in r2.channels_used
    # If first turn wasn't escalated, should be same conversation
    if not r1.escalated:
        assert r2.conversation_id == r1.conversation_id, "Should be same conversation"

    time.sleep(DELAY)

    # --- Scenario 2: Customer submits web form, then emails ---
    print("\n--- Scenario 2: Web Form -> Email follow-up ---\n")

    r3 = agent.process_ticket(TicketInput(
        message="How can I assign a lead to another team member?",
        channel=Channel.WEB_FORM,
        customer_email="maryam@agency.pk",
        customer_name="Maryam Javed",
    ))
    print(f"  Turn 1 (web_form): sentiment={r3.sentiment_score:.2f}, topics={r3.topics}, escalated={r3.escalated}")
    time.sleep(DELAY)

    r4 = agent.process_ticket(TicketInput(
        message="Thanks for the lead assignment help. How do I also create tasks for leads?",
        channel=Channel.EMAIL,
        customer_email="maryam@agency.pk",
        customer_name="Maryam Javed",
    ))
    print(f"  Turn 2 (email): is_returning={r4.is_returning_customer}, channels={r4.channels_used}")
    print(f"    Same conversation: {r4.conversation_id == r3.conversation_id}")
    print(f"    Sentiment trend: {r4.sentiment_trend}")
    print(f"    Response: {r4.response_text[:120]}...")

    assert r4.is_returning_customer, "Should recognize returning customer"
    # If first turn wasn't escalated, should be same conversation
    if not r3.escalated:
        assert r4.conversation_id == r3.conversation_id, "Should be same conversation"

    time.sleep(DELAY)

    # --- Scenario 3: Angry customer across channels, triggers sentiment escalation ---
    print("\n--- Scenario 3: Sentiment declining -> escalation ---\n")

    r5 = agent.process_ticket(TicketInput(
        message="I'm having trouble with CSV import.",
        channel=Channel.EMAIL,
        customer_email="angry@customer.com",
        customer_name="Test User",
    ))
    print(f"  Turn 1 (email): sentiment={r5.sentiment_score:.2f}, escalated={r5.escalated}")
    time.sleep(DELAY)

    r6 = agent.process_ticket(TicketInput(
        message="This is UNACCEPTABLE! NOTHING works! Your product is GARBAGE! I'm FURIOUS!",
        channel=Channel.WHATSAPP,
        customer_email="angry@customer.com",
        customer_name="Test User",
        customer_phone="+923001111111",
    ))
    print(f"  Turn 2 (whatsapp): sentiment={r6.sentiment_score:.2f}, escalated={r6.escalated}")
    print(f"    Sentiment trend: {r6.sentiment_trend}")
    print(f"    Escalation reason: {r6.escalation_reason}")

    # Should be escalated due to very negative sentiment or keyword match
    assert r6.escalated, "Should escalate due to negative sentiment"

    # --- Summary ---
    separator("CROSS-CHANNEL SUMMARY")
    print(f"Total customers: {customer_store.count()}")
    print(f"Active conversations: {len(conversation_store.get_active_conversations())}")

    for cust in customer_store.get_all():
        history = conversation_store.get_customer_history(cust.customer_id)
        print(f"\n  Customer: {cust.customer_id}")
        print(f"    Channels: {sorted(cust.channels_used)}")
        print(f"    Interactions: {cust.total_interactions}")
        print(f"    Conversations: {len(history)}")
        for conv in history:
            print(f"      {conv.conversation_id}: {conv.status.value}, "
                  f"{conv.message_count} messages, channels={sorted(conv.channels_used)}, "
                  f"topics={conv.topics}")


if __name__ == "__main__":
    print("FlowCRM - Milestone 3: Memory and State Tests")
    print(f"{'='*60}\n")

    # Offline tests (no API needed)
    test_customer_identification()
    test_conversation_memory()
    test_resolution_status_lifecycle()

    # LLM tests (needs API key)
    test_sentiment_analysis()
    test_full_cross_channel_scenarios()

    print(f"\n{'='*60}")
    print("All Milestone 3 tests complete.")
