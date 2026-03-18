---
name: customer-identification
description: Identify or create a unified customer profile from email or phone. Use on every incoming customer message BEFORE any other processing.
---

# Customer Identification

Unify customer identity across email, WhatsApp, and web form channels.

## When to Use

On **every** incoming customer message, as the **first step** before sentiment analysis, KB search, or response generation.

## How It Works

Use the `identify_customer` MCP tool or call `CustomerStore.identify()` directly.

### Inputs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| email | str | Yes (unless phone provided) | Customer email address — primary identifier |
| phone | str | No | Phone number (for WhatsApp contacts) |
| name | str | No | Customer display name |
| channel | str | Yes | Source channel: `email`, `whatsapp`, or `web_form` |

### Outputs

| Field | Type | Description |
|-------|------|-------------|
| customer_id | str | Unified identifier (email, or `whatsapp:{phone}` if phone-only) |
| is_returning | bool | True if customer has prior interactions |
| channels_used | list[str] | All channels this customer has used |
| total_interactions | int | Lifetime interaction count |

## Identity Resolution Rules

1. **Email provided** → look up by email. Create new profile if not found.
2. **Phone provided (no email)** → check `_phone_to_email` index. If mapped, return existing profile. Otherwise create temp ID `whatsapp:{phone}`.
3. **Both email and phone** → look up by email, then link phone to email for future lookups.
4. A customer who first contacts via WhatsApp (phone-only) and later provides their email gets merged into the email-based profile.

## Key Files

- `src/agent/customer.py` — `CustomerStore` class with `identify()`, `get_by_email()`, `_phone_to_email` index
- `src/agent/mcp_server.py` — `identify_customer` MCP tool (tool 9)

## Example

```
Incoming WhatsApp from +923001234516:
1. identify(phone="+923001234516", channel="whatsapp") → new customer "whatsapp:+923001234516"

Later, same person emails from ali@startup.com:
2. identify(email="ali@startup.com", phone="+923001234516", channel="email") → merged profile, customer_id="ali@startup.com"

Next WhatsApp message (phone only):
3. identify(phone="+923001234516", channel="whatsapp") → finds ali@startup.com via phone index
```
