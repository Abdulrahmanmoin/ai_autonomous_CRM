---
name: escalation-decision
description: Decide whether a customer issue should be escalated to human support. Use after sentiment analysis, before generating any response.
---

# Escalation Decision

Determine if a customer issue must be handed off to a human agent, combining keyword rules with sentiment thresholds.

## When to Use

**After** sentiment analysis, **before** generating or sending any response. Every message must pass through escalation checks.

## How It Works

Use the `escalate_to_human` MCP tool (for executing escalation) or call `check_escalation()` from `src/agent/escalation.py` (for the decision logic).

### Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| message | str | Yes | The normalized customer message |
| category | str | No | Ticket category if pre-classified |
| sentiment_score | float | No | Current sentiment score from Sentiment Analysis skill |

### Outputs

| Field | Type | Description |
|-------|------|-------------|
| should_escalate | bool | True if the ticket must be escalated |
| reason | str | Explanation (e.g., "Refund request detected") |
| priority | str | `high`, `medium`, `normal`, or `none` |
| escalation_category | str | Category: `legal`, `security`, `fraud`, `refund`, `pricing`, `human_request`, `negative_sentiment` |

## Escalation Rules (Priority Order)

| Priority | Category | Trigger Keywords |
|----------|----------|-----------------|
| HIGH | Legal | lawyer, legal, sue, attorney, lawsuit, court |
| HIGH | Security | hacked, breach, data leak, unauthorized access, compromised |
| HIGH | Fraud | fraud, chargeback, charged twice, unauthorized charge |
| MEDIUM | Refund | refund, money back, reimburse, compensation |
| MEDIUM | Human request | human, agent, representative, real person, speak to someone |
| MEDIUM | Negative sentiment | sentiment score < 0.3 |
| NORMAL | Pricing | discount, price match, negotiate, special pricing |
| NORMAL | Feature commitment | custom feature + promise/guarantee/commit |

## Sentiment-Based Escalation

If no keyword rule triggers but `sentiment_score < 0.3`, escalate with:
- Category: `negative_sentiment`
- Priority: `medium`
- Reason: "Highly negative sentiment detected"

This catches angry customers who don't use specific escalation keywords.

## What Happens on Escalation

1. Ticket status is set to `escalated`
2. Conversation status is set to `ESCALATED`
3. Customer receives a channel-appropriate escalation response (handled by Channel Adaptation skill)
4. The agent does NOT attempt to answer the question

## In-Scope (Agent Handles)

- Product feature questions
- How-to guidance
- Bug report intake
- General feedback
- Billing questions (not disputes/refunds)

## Key Files

- `src/agent/escalation.py` — `check_escalation()`, keyword sets, `estimate_sentiment()` heuristic
- `src/agent/mcp_server.py` — `escalate_to_human` MCP tool (tool 4), `update_ticket_status` (tool 8)
