---
name: channel-adaptation
description: Format an agent response for the target channel (email, whatsapp, web_form) with appropriate tone, greeting, length, and signature. Use before sending any response.
---

# Channel Adaptation

Format raw agent responses for the target communication channel with appropriate tone, length constraints, greeting, and signature.

## When to Use

**Before sending any response** to the customer. This is always the **last skill** in the pipeline.

## How It Works

Use the `send_response` MCP tool (formats + records delivery) or call `format_response()` / `format_escalation_response()` from `src/agent/formatter.py` directly.

### Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| message | str | Yes | Raw response text to format |
| channel | str | Yes | Target channel: `email`, `whatsapp`, or `web_form` |
| customer_name | str | No | Customer name for personalized greeting |
| is_escalation | bool | No | Use escalation formatting instead |
| escalation_category | str | No | Category for escalation team mapping |

### Outputs

| Field | Type | Description |
|-------|------|-------------|
| formatted_response | str | Channel-appropriate response text |
| original_length | int | Character count of raw message |
| formatted_length | int | Character count after formatting |
| channel | str | Channel used |

## Channel Specifications

### Email (`email`)
- **Tone**: Formal but warm
- **Max length**: 500 words
- **Greeting**: "Hello {name},"
- **Closing**: "Please let us know if you need any further assistance."
- **Signature**: "Best regards, FlowCRM Support Team"
- **Structure**: Detailed, can include numbered steps

### WhatsApp (`whatsapp`)
- **Tone**: Conversational, concise
- **Preferred length**: <160 characters
- **Max length**: 300 characters
- **Greeting**: "Hi {first_name}!"
- **Closing**: "Let me know if you need help with anything else."
- **No signature**
- **Auto-strips**: Formal LLM greetings (Dear/Hello/Hi there) are removed

### Web Form (`web_form`)
- **Tone**: Semi-formal, helpful
- **Max length**: 300 words
- **Greeting**: "Hi {name},"
- **Closing**: "If the issue continues, feel free to reply and we'll assist further."
- **Signature**: "FlowCRM Support"

## Escalation Responses

When `is_escalation=True`, the formatter maps the internal category to a customer-facing team name:

| Internal Category | Customer Sees |
|------------------|---------------|
| legal | "our compliance team" |
| security | "our security team" |
| fraud / refund | "our billing team" |
| pricing | "our sales team" |
| human_request | "a human support agent" |
| negative_sentiment | "a senior support agent" |
| feature_commitment | "our product team" |

## Key Files

- `src/agent/formatter.py` — `Channel` enum, `format_response()`, `format_escalation_response()`, `CHANNEL_CONFIG`
- `src/agent/mcp_server.py` — `send_response` MCP tool (tool 5)
