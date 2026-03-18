# Transition Checklist: General Agent → Custom Agent

> Consolidates all incubation discoveries for the Transition Phase.
> PDF Reference: Pages 10-11 (Step 1)

---

## 1. Discovered Requirements

From `specs/discovery-log.md` (sections 8, 12) and `specs/customer-success-fte-spec.md`:

- [x] Multi-channel support: email, whatsapp, web_form with different formatting
- [x] Ticket-first workflow: ALWAYS create ticket before responding
- [x] Conversation memory: follow-up messages reference previous interactions
- [x] Cross-channel customer identification: email as primary key, phone-to-email mapping
- [x] Repeated issue detection: same customer + same issue = higher priority
- [x] Billing distinction: billing_question (handleable) vs billing_issue (may escalate)
- [x] Empty/greeting handling: agent must prompt for more info, not crash
- [x] Feature request vs feature commitment: accept feedback OK, promising features NOT OK
- [x] Plan-aware responses: some features are Pro/Enterprise only
- [x] Known limitations: proactively reference (e.g., no mobile app)
- [x] Escalation check runs BEFORE response generation (avoid wasted LLM calls)
- [x] Channel formatting is the LAST step before sending
- [x] Sentiment threshold: <0.3 escalate, 0.3-0.5 empathy-first, >0.7 normal
- [x] Knowledge search: top 3-5 results as context for LLM
- [x] Guardrails are non-negotiable: never discuss competitors, never promise features, never approve refunds
- [x] Conversation timeout: 24 hours, then new conversation
- [x] After SOLVED/ESCALATED status: next contact creates new conversation

---

## 2. Working Prompts

### System Prompt That Worked

Source: `src/agent/core.py` lines 75-103

```
You are a Customer Success agent for FlowCRM, a SaaS CRM platform for small businesses.

## Your Purpose
Handle routine customer support queries with speed, accuracy, and empathy.

## Rules
- ONLY answer using the provided knowledge base context. Do NOT make up information.
- If the knowledge base context does not contain the answer, say you don't have that information and suggest contacting support.
- NEVER discuss competitor products.
- NEVER promise features not documented.
- NEVER process refunds or offer discounts.
- NEVER share internal processes or system details.
- Be empathetic: acknowledge frustration before solving problems.
- Be concise and actionable.

## Channel: {channel}
{channel_instructions}

## Conversation Context
{conversation_context}

## Customer Sentiment
Current sentiment: {sentiment_label} (score: {sentiment_score:.2f})
Trend: {sentiment_trend}
{sentiment_guidance}

## Knowledge Base Context
{kb_context}
```

### Channel Instructions That Worked

Source: `src/agent/core.py` lines 105-124

- **Email**: "Formal but warm tone. Detailed, structured information. Do NOT include greeting/signature. Under 400 words."
- **WhatsApp**: "Conversational and concise. Under 120 chars preferred, max 200 chars. Short, direct sentences. No greeting/signature."
- **Web Form**: "Semi-formal, helpful tone. Clear steps when applicable. No greeting/signature. Under 250 words."

### Tool Descriptions That Worked

Source: `src/agent/mcp_server.py` — 9 tools:

| Tool | Description Used |
|------|-----------------|
| `search_knowledge_base` | "Search product documentation for relevant information" |
| `create_ticket` | "Create a new support ticket" |
| `get_customer_history` | "Get complete interaction history for a customer across all channels" |
| `escalate_to_human` | "Escalate a ticket to human support team" |
| `send_response` | "Send a channel-formatted response to the customer" |
| `analyze_sentiment` | "Analyze the sentiment/emotional tone of a customer message" |
| `get_conversation_context` | "Get the full conversation thread for context" |
| `update_ticket_status` | "Update the status of a support ticket" |
| `identify_customer` | "Identify or create a customer profile from email or phone" |

---

## 3. Edge Cases Found

Source: `specs/edge-cases.md` — **87 edge cases total**

| Category | Count | Key Examples |
|----------|-------|-------------|
| General (all channels) | 21 | Empty message, greeting only, "are you a bot?", competitor question, KB no results |
| Email-specific | 20 | No subject, old ticket reply, auto-reply detection, HTML stripping, legal email |
| WhatsApp-specific | 20 | "human"/"agent" keyword, phone-only customer, emoji-only, rapid-fire messages |
| Web Form-specific | 11 | Fake email, rapid resubmit, XSS input, very short message |
| Escalation | 8 | Mild frustration (0.3-0.5), legal keyword in simple context, sarcasm |
| Cross-channel | 7 | Email→WhatsApp, phone-only→email merge, 3-channel same day |

All 87 cases have: description, handling strategy, and test scenario.

---

## 4. Response Patterns

Source: `specs/channel-templates.md` and `src/agent/formatter.py`

### Email
- Greeting: `Hello {name},`
- Body: Formal, detailed, structured paragraphs, up to 500 words
- Closing: `Please let us know if you need any further assistance.`
- Signature: `Best regards, FlowCRM Support Team`
- No emojis. No slang.

### WhatsApp
- Greeting: `Hi {first_name}!`
- Body: Concise, conversational, <160 chars preferred, max 300 chars
- Closing: `Let me know if you need help with anything else.`
- No signature. Strips LLM-added formal greetings via regex.

### Web Form
- Greeting: `Hi {name},`
- Body: Semi-formal, clear steps, up to 300 words
- Closing: `If the issue continues, feel free to reply and we'll assist further.`
- Signature: `FlowCRM Support`

### Escalation Response Pattern
- Maps internal category to customer-facing team name
- Example: "refund" → "our billing team", "legal" → "our compliance team"
- Format: "I've forwarded your request to {team}. They will review it and get back to you shortly."

---

## 5. Escalation Rules (Finalized)

Source: `context/escalation-rules.md` + `src/agent/escalation.py`

### Immediate Escalation (No Response Generation)

| Priority | Trigger | Target Team |
|----------|---------|-------------|
| HIGH | Legal keywords (lawyer, legal, sue, attorney, lawsuit, court) | Compliance |
| HIGH | Security breach (hacked, breach, data leak, unauthorized access) | Security |
| HIGH | Fraud (fraud, chargeback, charged twice, unauthorized charge) | Billing |
| MEDIUM | Refund request (refund, money back, reimburse, compensation) | Billing |
| MEDIUM | Human request (human, agent, representative, real person) | Human support |
| MEDIUM | Sentiment < 0.3 | Senior support |
| NORMAL | Pricing negotiation (discount, price match, negotiate) | Sales |
| NORMAL | Custom feature commitment (build + promise/guarantee) | Product |

### Conditional Escalation
- KB search fails twice → escalate
- Same issue repeated 3+ times → escalate
- Billing dispute: check if simple question first

### Never Escalate
- Login/password issues, feature how-to, bug reports, performance questions, billing questions (plan changes)

### Final Rule
> "If unsure whether to escalate: **Escalate.**"

---

## 6. Performance Baseline

Source: `specs/performance-baseline.md`

| Metric | Target | Actual | Status |
|--------|--------|--------|--------|
| Accuracy | > 85% | **92.7%** (51/55 correct) | PASS |
| Escalation rate | < 20% | 36.4% (20/55) | Below target |
| Avg processing time | < 3000ms | **698.4ms** | PASS |
| Cross-channel ID | > 95% | **100%** (1/1 cross-channel customer found) | PASS |

### Response Time by Channel
| Channel | Avg (ms) |
|---------|----------|
| Email | 720.3 |
| WhatsApp | 658.5 |
| Web Form | 703.7 |

### Known Issues
- 4 false escalations (T001, T002, T004, T006): LLM sentiment scored neutral messages as very negative
- Escalation rate inflated by dataset composition (38% escalation-category tickets)
- Gemini free tier: 20 req/day, 5 req/min → keyword fallback used for most test runs
