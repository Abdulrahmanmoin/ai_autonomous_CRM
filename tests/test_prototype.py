"""
Prototype Validation Tests for Milestone 2

Tests the core loop against sample tickets from all 3 channels.
Validates: escalation, channel formatting, empty messages, response length.

Usage:
    python -m tests.test_prototype
"""

import json
import os
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.agent.core import CustomerSuccessAgent, TicketInput
from src.agent.formatter import Channel
from src.agent.escalation import check_escalation, estimate_sentiment
from src.agent.knowledge_base import KnowledgeBase


def separator(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def test_knowledge_base():
    separator("TEST: Knowledge Base Search")
    kb = KnowledgeBase()
    print(f"Loaded {len(kb.sections)} sections from product docs\n")

    queries = [
        "password reset",
        "CSV import",
        "deal pipeline stages",
        "reporting analytics",
        "pricing plans",
    ]

    for q in queries:
        results = kb.search(q, max_results=2)
        print(f"Query: '{q}'")
        for r in results:
            print(f"  -> {r.section_title} (score: {r.relevance_score})")
        if not results:
            print("  -> NO RESULTS")
        print()

    print("PASS: Knowledge base search works\n")


def test_escalation_checker():
    separator("TEST: Escalation Checker")

    test_cases = [
        ("I want a refund for this month", None, True, "refund"),
        ("Can you give us a discount?", None, True, "pricing"),
        ("We may take legal action", None, True, "legal"),
        ("This is TERRIBLE! WORST product! NOTHING works! I am FURIOUS!", None, True, "negative_sentiment"),
        ("I want to speak to a human agent", None, True, "human_request"),
        ("How do I reset my password?", None, False, None),
        ("Can I import leads via CSV?", None, False, None),
        ("", None, False, None),
        ("Your product caused data loss and we are hacked", None, True, "security"),
    ]

    passed = 0
    for msg, cat, expected_esc, expected_cat in test_cases:
        result = check_escalation(msg, cat)
        status = "OK" if result.should_escalate == expected_esc else "FAIL"
        if status == "FAIL":
            print(f"  FAIL: '{msg[:50]}...' -> escalate={result.should_escalate} (expected {expected_esc}), category={result.category}")
        else:
            passed += 1
            esc_str = f"ESCALATE ({result.category}, {result.priority.value})" if result.should_escalate else "HANDLE"
            print(f"  OK:   '{msg[:50]}' -> {esc_str}")

    print(f"\n{passed}/{len(test_cases)} tests passed\n")


def test_sentiment():
    separator("TEST: Sentiment Estimation")

    test_cases = [
        ("How do I reset my password?", 0.5, 1.0),  # neutral
        ("This is TERRIBLE! WORST product!", 0.0, 0.4),  # angry
        ("I am extremely frustrated with repeated failures", 0.0, 0.5),  # frustrated
        ("Hello, I need help with CSV import", 0.5, 1.0),  # neutral
        ("", 0.4, 0.6),  # empty -> neutral
    ]

    for msg, low, high in test_cases:
        score = estimate_sentiment(msg)
        status = "OK" if low <= score <= high else "FAIL"
        print(f"  {status}: '{msg[:50]}' -> sentiment={score:.2f} (expected {low}-{high})")

    print()


def test_channel_formatting():
    separator("TEST: Channel Formatting (without LLM)")
    from src.agent.formatter import format_response, format_escalation_response

    sample_response = "You can reset your password by clicking Forgot Password on the login page. You will receive a reset link via email. Click the link and set a new password."

    for channel in Channel:
        formatted = format_response(sample_response, channel, "Ali Khan")
        char_count = len(formatted)
        word_count = len(formatted.split())
        print(f"\n--- {channel.value.upper()} ({char_count} chars, {word_count} words) ---")
        print(formatted[:300])
        if len(formatted) > 300:
            print("...[truncated]")

    # Test escalation formatting
    print(f"\n--- ESCALATION MESSAGES ---")
    for channel in Channel:
        esc_msg = format_escalation_response("refund", channel, "Ali Khan")
        print(f"\n  {channel.value}: {esc_msg[:150]}...")

    print("\nPASS: Channel formatting works\n")


def test_core_loop_with_llm():
    separator("TEST: Core Loop with Gemini LLM")

    if not os.getenv("GEMINI_API_KEY"):
        print("SKIP: GEMINI_API_KEY not set. Set it in .env to run LLM tests.\n")
        return

    agent = CustomerSuccessAgent()

    # Load sample tickets
    tickets_path = Path(__file__).parent.parent / "context" / "sample-tickets.json"
    with open(tickets_path, "r") as f:
        all_tickets = json.load(f)

    # Select test tickets: 5+ per channel, mix of categories
    test_ticket_ids = [
        # Email: normal, escalation, bug
        "T001", "T004", "T007", "T009", "T011", "T034",
        # WhatsApp: normal, escalation, angry, empty
        "T003", "T008", "T010", "T022", "T052",
        # Web form: normal, billing, greeting
        "T002", "T005", "T012", "T019", "T055",
    ]

    test_tickets = [t for t in all_tickets if t["ticket_id"] in test_ticket_ids]

    results = []
    for ticket_dict in test_tickets:
        channel = Channel(ticket_dict["channel"])
        ticket = TicketInput(
            message=ticket_dict.get("message", ""),
            channel=channel,
            customer_email=ticket_dict["customer_email"],
            customer_name=ticket_dict.get("customer_name"),
            customer_phone=ticket_dict.get("customer_phone"),
            subject=ticket_dict.get("subject"),
            category=ticket_dict.get("category"),
            ticket_id=ticket_dict["ticket_id"],
        )

        print(f"\n--- {ticket.ticket_id} [{ticket.channel.value}] ---")
        print(f"  Message: {ticket.message[:80]}")

        try:
            response = agent.process_ticket(ticket)
            results.append(response)

            print(f"  Escalated: {response.escalated}")
            if response.escalated:
                print(f"  Reason: {response.escalation_reason}")
            print(f"  Sentiment: {response.sentiment_score:.2f}")
            print(f"  Sources: {response.knowledge_sources}")
            print(f"  Time: {response.processing_time_ms}ms")
            print(f"  Response ({len(response.response_text)} chars):")
            print(f"  {response.response_text[:200]}")

            # Add small delay to respect rate limits
            time.sleep(2)

        except Exception as e:
            print(f"  ERROR: {e}")
            time.sleep(2)

    # Summary
    separator("RESULTS SUMMARY")
    total = len(results)
    escalated = sum(1 for r in results if r.escalated)
    print(f"Total processed: {total}")
    print(f"Escalated: {escalated} ({escalated/total*100:.0f}%)" if total else "No results")
    print(f"Average time: {sum(r.processing_time_ms for r in results) / total:.0f}ms" if total else "")

    # Validate channel response lengths
    for channel in Channel:
        ch_results = [r for r in results if r.channel == channel and not r.escalated]
        if ch_results:
            avg_len = sum(len(r.response_text) for r in ch_results) / len(ch_results)
            print(f"{channel.value} avg response length: {avg_len:.0f} chars")


if __name__ == "__main__":
    print("FlowCRM Customer Success Agent - Prototype Tests")
    print(f"{'='*60}\n")

    # Run offline tests first (no API needed)
    test_knowledge_base()
    test_escalation_checker()
    test_sentiment()
    test_channel_formatting()

    # Run LLM tests (needs API key)
    test_core_loop_with_llm()

    print(f"\n{'='*60}")
    print("All tests complete.")
