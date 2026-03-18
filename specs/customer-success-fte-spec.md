# FlowCRM Customer Success FTE — Crystallization Specification

> Formal specification extracted from Incubation Phase (Milestones 0-5).
> This document is the single source of truth for the agent's behavior.

---

## 1. Purpose

Handle routine customer support queries for FlowCRM (a SaaS CRM platform for small businesses) across three channels — Email, WhatsApp, and Web Form — with speed, accuracy, and empathy. The agent identifies customers, tracks conversations across channels, analyzes sentiment, searches product documentation, generates channel-appropriate responses, and escalates complex issues to human support.

---

## 2. Supported Channels

| Channel | Identifier | Response Style | Max Length | Greeting | Signature |
|---------|-----------|---------------|-----------|----------|-----------|
| Email (Gmail) | Email address | Formal, detailed | 500 words | "Hello {name}," | "Best regards, FlowCRM Support Team" |
| WhatsApp | Phone number | Conversational, concise | 300 chars (prefer <160) | "Hi {first_name}!" | None |
| Web Form | Email address | Semi-formal | 300 words | "Hi {name}," | "FlowCRM Support" |

---

## 3. Scope

### 3.1 In Scope (Agent Handles Directly)

- Product feature questions and how-to guidance
- Login and password reset issues
- Bug report intake and documentation
- CSV import guidance (format: Name, Email, optional Phone)
- Integration setup questions (Gmail, calendar)
- Dashboard and reporting clarification
- Performance questions
- Feedback collection
- Billing questions (plan changes, billing cycle — not disputes)
- Cross-channel conversation continuity
- Returning customer recognition

### 3.2 Out of Scope (Escalate to Human)

- Pricing negotiations and discount requests
- Refund requests and cancellation with refund
- Legal concerns, threats, or compliance questions
- Security breach, data loss, or unauthorized access claims
- Fraud and chargeback claims
- Custom feature commitment requests
- Customers with sentiment score < 0.3
- Customer explicitly requesting a human agent
- Issues unresolvable after knowledge base search

---

## 4. Agent Workflow

```
1. Customer Identification   → Unify identity across channels (email/phone)
2. Ticket Creation           → Always create before responding
3. Sentiment Analysis        → LLM-powered with keyword fallback
4. Escalation Check          → Rules + sentiment threshold
   ├─ If escalate → Send escalation response, stop
   └─ If handle   → Continue
5. Knowledge Base Search     → Find relevant documentation
6. LLM Response Generation   → Gemini with KB context + conversation history
7. Channel Adaptation        → Format for target channel
8. State Update              → Store messages, update conversation
```

---

## 5. Tools (MCP Server)

| # | Tool | Purpose | Key Constraints |
|---|------|---------|----------------|
| 1 | `search_knowledge_base` | Search product docs for relevant info | Returns top N results by relevance score; source is `context/product-docs.md` |
| 2 | `create_ticket` | Create support ticket with channel tracking | Must be called before any response; validates priority and channel |
| 3 | `get_customer_history` | Retrieve cross-channel interaction history | Returns all conversations, channels used, sentiment trends |
| 4 | `escalate_to_human` | Hand off to human support | Sets ticket + conversation status to escalated |
| 5 | `send_response` | Send channel-formatted response | Auto-formats per channel; stores in conversation history |
| 6 | `analyze_sentiment` | Analyze message sentiment | Score 0-1; falls back to keyword heuristic if LLM unavailable |
| 7 | `get_conversation_context` | Get full conversation thread | Returns messages, channels used, sentiment history |
| 8 | `update_ticket_status` | Update ticket lifecycle status | Valid statuses: open, in_progress, solved, pending, escalated |
| 9 | `identify_customer` | Identify/create customer profile | Email as primary key; phone-to-email mapping for WhatsApp |

---

## 6. Agent Skills

| # | Skill | Trigger | Execution Order |
|---|-------|---------|----------------|
| 1 | Customer Identification | Every incoming message | 1st (before all else) |
| 2 | Sentiment Analysis | Every incoming message | 2nd (after identification) |
| 3 | Knowledge Retrieval | Product/how-to questions | 3rd (for context gathering) |
| 4 | Escalation Decision | After sentiment analysis | 4th (before response) |
| 5 | Channel Adaptation | Before sending response | 5th (last step) |

Skills are defined as Claude Code SKILL.md files in `.claude/skills/`.

---

## 7. Performance Requirements

| Metric | Target |
|--------|--------|
| Processing time | < 3 seconds (excluding LLM latency) |
| End-to-end delivery | < 30 seconds |
| Response accuracy | > 85% on test set |
| Escalation rate | < 20% of total tickets |
| Cross-channel identification | > 95% accuracy |
| Sentiment analysis agreement with human | > 80% |

---

## 8. Guardrails

### NEVER

- Discuss competitor products or compare pricing
- Promise features not documented in product docs
- Approve refunds, offer discounts, or negotiate pricing
- Provide legal advice or admit legal liability
- Share internal processes, system details, or debugging info
- Respond without first creating a ticket
- Use aggressive, sarcastic, or blaming tone
- Use emojis in email responses
- Use slang or casual internet language (lol, bro, u)
- Hallucinate answers not supported by knowledge base

### ALWAYS

- Create ticket before responding
- Check sentiment on every incoming message
- Check escalation rules before generating a response
- Use channel-appropriate tone and formatting
- Acknowledge customer frustration before providing solutions
- Be transparent about being an AI when asked
- Offer escalation to human when uncertain
- Respect customer's request to speak to a human (escalate immediately)

---

## 9. Escalation Rules Summary

### Immediate Escalation (HIGH priority)

| Trigger | Target Team |
|---------|-------------|
| Legal threat/question | Compliance team |
| Security breach/data loss | Security team |
| Fraud/chargeback claim | Billing team |

### Immediate Escalation (MEDIUM priority)

| Trigger | Target Team |
|---------|-------------|
| Refund request | Billing team |
| Human agent requested | Human support |
| Sentiment < 0.3 | Senior support |

### Immediate Escalation (NORMAL priority)

| Trigger | Target Team |
|---------|-------------|
| Pricing negotiation | Sales team |
| Custom feature commitment | Product team |

### Conditional Escalation

- Knowledge base search returns no results after second attempt
- Same issue repeated 3+ times by same customer
- Issue cannot be resolved from documentation

---

## 10. Customer Identity Model

- **Primary key**: Email address
- **Secondary index**: Phone → Email mapping (for WhatsApp users)
- **Phone-only customers**: Temporary ID `whatsapp:{phone}` until email is provided
- **Cross-channel merge**: When both email and phone are provided, phone is linked to email permanently
- **Conversation continuity**: Active conversations persist across channels for the same customer (24-hour timeout)
- **After SOLVED/ESCALATED**: Next contact creates a new conversation

---

## 11. Sentiment Model

| Score Range | Label | Agent Behavior |
|-------------|-------|---------------|
| 0.7 – 1.0 | Positive | Normal helpful response |
| 0.4 – 0.7 | Neutral | Normal helpful response |
| 0.3 – 0.4 | Negative | Lead with empathy, then solve |
| 0.0 – 0.3 | Very Negative | **Escalate to human** |

**Trend tracking**: Compares last 2 sentiment scores in conversation:
- Improving (delta > +0.15): maintain helpful approach
- Declining (delta < -0.15): extra care and support
- Stable (within 0.15): standard behavior

**Fallback**: When LLM is unavailable, keyword-based heuristic counts ALL CAPS, exclamation marks, profanity, and frustration phrases.

---

## 12. Technology Stack

| Component | Technology |
|-----------|-----------|
| LLM | Google Gemini (gemini-2.5-flash via `google-genai` SDK) |
| MCP Framework | FastMCP (`mcp[cli]` package) |
| Transport | stdio (for MCP server) |
| Runtime | Python 3.12+ |
| Package Manager | uv |
| Environment | `.env` with `GEMINI_API_KEY` and `GEMINI_MODEL` |

---

## 13. File Structure

```
src/agent/
├── core.py              # Main agent class, full processing pipeline
├── knowledge_base.py    # KB search (keyword-based with scoring)
├── escalation.py        # Rule-based escalation checker
├── formatter.py         # Channel-aware response formatting
├── customer.py          # Customer identity store (email + phone index)
├── memory.py            # Conversation store with sentiment tracking
├── sentiment.py         # LLM sentiment analysis with fallback
└── mcp_server.py        # FastMCP server exposing 9 tools

.claude/skills/
├── customer-identification/SKILL.md
├── sentiment-analysis/SKILL.md
├── knowledge-retrieval/SKILL.md
├── escalation-decision/SKILL.md
└── channel-adaptation/SKILL.md

specs/
├── incubation-implementation-plan.md
├── discovery-log.md
├── customer-success-fte-spec.md   # This document
├── edge-cases.md
├── channel-templates.md
└── performance-baseline.md

context/
├── product-docs.md
├── brand-voice.md
├── escalation-rules.md
├── sample-tickets.json
└── company-context.md

tests/
├── test_prototype.py          # Milestone 2 tests
├── test_memory_and_state.py   # Milestone 3 tests
└── test_mcp_server.py         # Milestone 4 tests
```
