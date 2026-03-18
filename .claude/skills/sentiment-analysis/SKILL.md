---
name: sentiment-analysis
description: Analyze the emotional tone of a customer message using LLM with keyword fallback. Use on every incoming customer message after identification.
---

# Sentiment Analysis

Analyze customer message sentiment to guide response tone and escalation decisions.

## When to Use

On **every** incoming customer message, **after** customer identification and **before** escalation decision.

## How It Works

Use the `analyze_sentiment` MCP tool or call `SentimentAnalyzer.analyze()` directly. Uses Gemini LLM with `response_mime_type="application/json"` for structured output. Falls back to keyword-based heuristic when LLM is unavailable.

### Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| message | str | Yes | The customer message text to analyze |

### Outputs

| Field | Type | Description |
|-------|------|-------------|
| score | float | Sentiment score 0.0 (very negative) to 1.0 (very positive) |
| confidence | float | Analysis confidence 0.0 to 1.0 |
| label | str | Human label: `positive` (>=0.7), `neutral` (0.4-0.7), `negative` (<0.4) |
| topics | list[str] | 1-3 extracted topic keywords |
| should_escalate | bool | True if score < 0.3 |

## Score Interpretation

| Score Range | Label | Action |
|-------------|-------|--------|
| 0.7 - 1.0 | positive | Normal response |
| 0.4 - 0.7 | neutral | Normal response |
| 0.3 - 0.4 | negative | Lead with empathy |
| 0.0 - 0.3 | negative | **Escalate to human** |

## Sentiment Trend

When tracked across a conversation (via `ConversationStore`):
- **improving**: last score > previous by 0.15+
- **declining**: last score < previous by 0.15+
- **stable**: change within 0.15

Use trend to adjust response tone:
- Declining → be extra careful and supportive
- Improving → maintain helpful approach

## Fallback Behavior

When the Gemini API is unavailable (rate limit, network error), the keyword-based fallback counts:
- ALL CAPS words (anger signal)
- Exclamation marks
- Profanity/strong negative words
- Frustration phrases ("frustrated", "unacceptable", "fed up", etc.)

5+ signals → 0.10, 3+ → 0.25, 2+ → 0.40, 1+ → 0.55, 0 → 0.70

## Key Files

- `src/agent/sentiment.py` — `SentimentAnalyzer` class, `_extract_json()` helper, `SENTIMENT_PROMPT`
- `src/agent/escalation.py` — `estimate_sentiment()` (keyword fallback)
- `src/agent/mcp_server.py` — `analyze_sentiment` MCP tool (tool 6)
