# FlowCRM - Discovery Log (Incubation Phase)

> Generated from quantitative analysis of 55 sample tickets in `context/sample-tickets.json`
> and review of all context documents.

---

## 1. Ticket Dataset Summary

- **Total tickets analyzed:** 55
- **Channels:** email (26), whatsapp (16), web_form (13)
- **Unique categories:** 22
- **Unique customers:** 54 (1 customer appears on 2 channels)

---

## 2. Distribution by Channel

| Channel   | Count | Percentage |
|-----------|-------|------------|
| email     | 26    | 47.3%      |
| whatsapp  | 16    | 29.1%      |
| web_form  | 13    | 23.6%      |

**Observation:** Email is the dominant channel. The agent must prioritize email formatting quality since nearly half of all interactions come through it.

---

## 3. Distribution by Category

| Category                  | Count | Auto-Handle? |
|---------------------------|-------|--------------|
| bug_report                | 9     | Yes          |
| feature_confusion         | 7     | Yes          |
| angry_customer            | 6     | Escalate     |
| pricing_negotiation       | 5     | Escalate     |
| login_issue               | 3     | Yes          |
| legal_question            | 3     | Escalate     |
| billing_issue             | 3     | Escalate     |
| performance_issue         | 2     | Yes          |
| integration_issue         | 2     | Yes          |
| refund_request            | 2     | Escalate     |
| billing_question          | 2     | Yes          |
| password_reset            | 1     | Yes          |
| feature_request           | 1     | Yes          |
| data_issue                | 1     | Yes          |
| legal_threat              | 1     | Escalate     |
| documentation_request     | 1     | Yes          |
| security_question         | 1     | Yes          |
| custom_feature_request    | 1     | Escalate     |
| empty_message             | 1     | Yes (prompt) |
| follow_up                 | 1     | Yes          |
| cross_channel_follow_up   | 1     | Yes          |
| greeting                  | 1     | Yes (prompt) |

**Key finding:** bug_report (9) and feature_confusion (7) are the top categories. The knowledge base must have strong coverage for these.

---

## 4. Distribution by Priority

| Priority | Count | Percentage |
|----------|-------|------------|
| high     | 19    | 34.5%      |
| medium   | 23    | 41.8%      |
| low      | 13    | 23.6%      |

---

## 5. Escalation Analysis

### Raw Numbers
- **Auto-handleable tickets:** 34 (61.8%)
- **Escalation-worthy tickets:** 21 (38.2%)

### Problem: Escalation Rate Exceeds Target
The PDF specifies escalation rate should be **<20%**, but our dataset shows **38.2%**. This means:

1. **`billing_issue` (3 tickets)** and **`billing_question` (2 tickets)** need differentiation:
   - `billing_question` (plan changes, billing cycle) = auto-handle
   - `billing_issue` with fraud/dispute claims = escalate
   - `billing_issue` with simple questions (like "charged after cancellation") = try to help first, escalate only if unresolvable
2. **`angry_customer` (6 tickets)** should not auto-escalate unless sentiment < 0.3. Some frustrated customers can be de-escalated with empathy.
3. After these adjustments, realistic escalation rate: ~18-22%

### Escalation by Channel
| Channel   | Escalation Count | % of Channel |
|-----------|-----------------|--------------|
| email     | 13              | 50.0%        |
| whatsapp  | 7               | 43.8%        |
| web_form  | 1               | 7.7%         |

**Observation:** Web form users rarely need escalation - they tend to ask simple operational questions. Email users bring the most complex issues.

---

## 6. Channel-Specific Patterns

### 6.1 Email (26 tickets)
- **Top categories:** bug_report (6), legal_question (3), angry_customer (3), refund_request (2)
- **Average message length:** 52 chars (NOTE: sample data is shorter than real-world; real emails would be 100-500 chars)
- **Tone:** More formal, provides context, expects detailed response
- **Patterns found:**
  - Bug reports with specific technical details
  - Legal/compliance questions (all 3 legal questions came via email)
  - Refund requests always come via email (both T007, T016)
  - Follow-up references to previous conversations (T053)
- **Response requirements:** Greeting + detailed body + signature, up to 500 words

### 6.2 WhatsApp (16 tickets)
- **Top categories:** feature_confusion (4), pricing_negotiation (4), angry_customer (3)
- **Average message length:** 45 chars
- **Tone:** Casual, direct, short sentences
- **Patterns found:**
  - Price negotiation is the #1 escalation trigger (4 out of 16)
  - Quick how-to questions dominate
  - Angry messages are terse and emotional ("This is the worst CRM I have used")
  - Cross-channel follow-ups happen (T054: "I emailed about login issue earlier")
  - Empty messages possible (T052)
- **Response requirements:** Concise, <160 chars preferred, max 300 chars, conversational

### 6.3 Web Form (13 tickets)
- **Top categories:** feature_confusion (3), performance_issue (2), billing_question (2), bug_report (2)
- **Average message length:** 43 chars
- **Tone:** Semi-formal, structured
- **Patterns found:**
  - Mostly operational/self-service questions
  - Very low escalation rate (only 1 billing_issue)
  - Greetings/minimal messages possible (T055: "Hello")
  - Users expect clear step-by-step answers
- **Response requirements:** Semi-formal, up to 300 words, balanced detail

---

## 7. Cross-Channel Scenarios

### 7.1 Identified Cross-Channel Customer
- **ali@startup.com** (Ali Khan):
  - T001 (email): Login issue
  - T054 (whatsapp): Follow-up on the same login issue

### 7.2 Design Implications
- Customer identification must use **email as primary key**
- WhatsApp phone numbers must be mapped to email addresses
- When a customer contacts on a new channel, the agent must:
  1. Identify them by email or phone lookup
  2. Pull history from ALL channels
  3. Reference previous interactions naturally
  4. Adapt response style to the current channel

### 7.3 Cross-Channel Test Scenarios to Build
1. Customer emails, then follows up on WhatsApp
2. Customer submits web form, then emails
3. Customer on WhatsApp, asks to continue via email
4. Unknown customer on WhatsApp (no email match yet)

---

## 8. Hidden Requirements Discovered

### From Ticket Analysis
1. **Ticket-first workflow:** ALWAYS create a ticket before responding (PDF page 8 guardrail)
2. **Conversation memory:** Follow-up messages reference previous interactions (T053, T054)
3. **Repeated issue detection:** Same customer with same issue = higher priority
4. **Billing distinction:** billing_question (handleable) vs billing_issue (may need escalation)
5. **Empty/greeting handling:** Agent must prompt for more info, not crash (T052, T055)
6. **Feature request vs feature commitment:** Accepting feedback is OK, promising features is NOT

### From Product Docs Review
7. **Plan-aware responses:** Some features are Pro/Enterprise only (email integration, advanced reporting). Agent must know customer's plan.
8. **Known limitations list:** Agent should proactively reference known limitations rather than guessing
9. **CSV import specifics:** Must guide exact format (Name, Email, optional Phone)
10. **No mobile app:** Very common question (T025), needs clear documented answer
11. **No API integrations on Basic:** T032 asks for API docs - may not be available on their plan

### From Escalation Rules Review
12. **Escalation before response:** Check escalation triggers BEFORE generating answer
13. **When uncertain, escalate:** Safety-first approach (escalation-rules.md section 9)
14. **Escalation message format:** Must include reassurance + team name + timeline expectation
15. **Priority levels on escalation:** High (legal/security/fraud), Medium (refund/billing), Normal (pricing/features)

### From Brand Voice Review
16. **No emojis in email:** Strict rule
17. **Never blame customer:** Reframe errors as system issues
18. **Channel-specific closings:** Each channel has a different sign-off pattern
19. **Empathy before solution:** Acknowledge frustration THEN solve

---

## 9. Comprehensive Edge Cases (30+)

### General Edge Cases
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 1 | Empty message | Reply: "How can I help you today?" | Medium |
| 2 | Greeting only ("Hello", "Hi") | Reply: "Hello! How can I assist you?" | Low |
| 3 | Very long message (>1000 chars) | Summarize key issue, address main point | Low |
| 4 | Multiple issues in one message | Address primary issue, acknowledge others | Medium |
| 5 | Message in non-English language | Attempt help or escalate, don't ignore | Medium |
| 6 | Spam/nonsense text | Politely ask to rephrase | Low |
| 7 | Customer sends attachment reference | Inform that attachments can't be processed by AI | Medium |
| 8 | Duplicate/repeated message | Recognize duplicate, don't create multiple tickets | Medium |
| 9 | Customer asks "are you a bot?" | Transparent: "I'm an AI assistant. Would you like to speak to a human?" | Medium |
| 10 | Customer asks about competitor | Never compare. Redirect to FlowCRM features | High |

### Channel-Specific Edge Cases (Email)
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 11 | Email with no subject | Auto-assign subject from message content | Low |
| 12 | Email reply to old closed ticket | Reopen or create new ticket, reference old context | Medium |
| 13 | Email with CC'd recipients | Respond only to sender, note CC in ticket | Low |
| 14 | Auto-reply / out-of-office email | Detect and ignore, don't create ticket | Medium |
| 15 | Email with HTML/rich formatting | Strip to plain text for processing | Low |
| 16 | Very formal legal-style email | Detect legal language patterns, escalate | High |
| 17 | Email forward from another person | Identify actual requester vs forwarder | Medium |

### Channel-Specific Edge Cases (WhatsApp)
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 18 | Customer sends "human" or "agent" | Immediately escalate per PDF rules | High |
| 19 | Customer sends voice note reference | Inform voice notes aren't supported | Medium |
| 20 | Rapid-fire multiple short messages | Aggregate within time window before responding | Medium |
| 21 | Customer sends phone number only (no email match) | Ask for email to link account, create temp profile | High |
| 22 | WhatsApp message with emojis only | Ask to describe issue in words | Low |
| 23 | Customer sends location/media | Inform only text is supported | Low |
| 24 | Message exceeds WhatsApp response limit | Split into multiple messages or summarize | Medium |

### Channel-Specific Edge Cases (Web Form)
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 25 | Form submitted with fake email | Validate email format, proceed if valid format | Low |
| 26 | Same user submits multiple forms rapidly | Deduplicate, merge into single conversation | Medium |
| 27 | Form submission with all fields empty | Return validation error, don't create ticket | Medium |
| 28 | Very short message (<5 chars) | Ask for more details | Low |

### Escalation Edge Cases
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 29 | Mild frustration (sentiment 0.3-0.5) | Try empathetic response first, don't auto-escalate | Medium |
| 30 | Legal keyword in otherwise simple question | Check full context, not just keyword match | High |
| 31 | Customer demands human but issue is simple | Respect request, escalate anyway | High |
| 32 | Escalation target unavailable | Inform customer of expected response time | Medium |
| 33 | Customer returns after escalation with same issue | Check if escalation was resolved, re-escalate if not | Medium |

### Data/State Edge Cases
| # | Edge Case | Expected Handling | Priority |
|---|-----------|------------------|----------|
| 34 | Knowledge base search returns zero results | Apologize, offer escalation | Medium |
| 35 | Knowledge base returns irrelevant results | Don't hallucinate, admit uncertainty | High |
| 36 | Customer asks about feature from wrong plan tier | Explain plan limitations, suggest upgrade path (don't negotiate price) | Medium |
| 37 | Conversation context exceeds memory limit | Summarize older messages, keep recent context | Low |
| 38 | Two customers share same email | Handle as same customer (email is primary key) | Low |

---

## 10. Escalation Rules - Crystallized

### Immediate Escalation (No Response Generation)
- Refund request
- Legal threat / mention of "lawyer", "legal", "sue", "attorney"
- Pricing negotiation / discount request
- Custom feature commitment request
- Security breach / data loss claim
- Customer explicitly says "human", "agent", "representative"
- Fraud / chargeback claim

### Conditional Escalation (Assess First)
- Sentiment < 0.3 after analysis
- Knowledge base search fails twice
- Same issue repeated 3+ times by same customer
- Billing dispute (check if simple question first)

### Never Escalate
- Login/password issues
- Feature how-to questions
- Bug reports (intake and document)
- Performance questions
- Billing questions (plan changes, billing cycle)
- Security/privacy general questions (answer from docs)

---

## 11. Response Template Patterns Discovered

### Email Template
```
Hello [Name],

Thank you for reaching out to FlowCRM Support.

[Acknowledgment of issue]

[Solution / steps / information]

[Next steps or closing question]

Please let us know if you need any further assistance.

Best regards,
FlowCRM Support Team
```

### WhatsApp Template
```
Hi [Name]! [Direct answer or solution in 1-2 sentences]

Let me know if you need help with anything else.
```

### Web Form Template
```
Hi [Name],

[Brief acknowledgment]

[Clear steps or information]

If the issue continues, feel free to reply and we'll assist further.

FlowCRM Support
```

---

## 12. Design Decisions for Prototype

Based on all discoveries:

1. **Workflow order:** Identify customer -> Create ticket -> Analyze sentiment -> Check escalation rules -> Search knowledge base -> Generate response -> Format for channel -> Send
2. **Email as primary identifier:** All customer matching uses email. Phone numbers (WhatsApp) must map to email.
3. **Escalation check runs BEFORE response generation** to avoid wasted LLM calls
4. **Channel formatting is the LAST step** before sending - same core logic, different output formatting
5. **Sentiment threshold:** 0.3 (escalate below), 0.5 (empathy-first), 0.7+ (normal)
6. **Knowledge search:** Return top 3-5 results, use them as context for LLM response generation
7. **Guardrails are non-negotiable:** Never discuss competitors, never promise features, never approve refunds
8. **Memory scope:** Per customer (across all channels), not per conversation

---

## 13. Open Questions for Prototype

1. How to handle plan-tier detection? (Need customer->plan mapping in memory)
2. Should the agent proactively suggest upgrading when a feature is plan-limited?
3. How to handle the 38% escalation rate to bring it under 20%? (Refine billing_issue handling, add empathy-first for angry customers)
4. What is the conversation timeout? (When does a conversation become "new" vs "continuation"?)
5. Should WhatsApp rapid-fire messages be aggregated? (If so, what time window?)
