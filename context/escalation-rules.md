# FlowCRM – Escalation Rules

## 1. Purpose

This document defines when the AI Customer Success Agent must escalate a ticket to human support.

The AI must follow these rules strictly.

The AI should always create a ticket first before responding or escalating.

---

## 2. Mandatory Escalation Conditions

The AI must escalate immediately if any of the following conditions are detected:

### 2.1 Pricing Negotiation

Escalate if the customer:

- Requests a discount
- Asks for special pricing
- Requests price matching with competitors
- Negotiates plan cost
- Requests trial extension beyond standard offer

Examples:
- "Can you give us 50% discount?"
- "Match your competitor's price."
- "Can I get extra users without upgrading?"

---

### 2.2 Refund Requests

Escalate if the customer:

- Requests refund
- Demands cancellation with refund
- Complains about being charged unfairly
- Requests compensation

Examples:
- "I want my money back."
- "Refund my subscription."
- "I was charged twice."

Refund approvals are handled only by human billing team.

---

### 2.3 Legal Concerns

Escalate if the customer:

- Mentions legal action
- Asks for legal documentation
- Questions legal liability
- Mentions data protection legal risks
- Requests contract review

Examples:
- "We may take legal action."
- "Provide legal agreement."
- "Are you legally responsible for data loss?"

The AI must not provide legal advice.

---

### 2.4 Sentiment Below Threshold

If sentiment score < 0.3:

Escalate.

Indicators:
- Extremely angry tone
- Aggressive language
- Strong dissatisfaction
- Threatening language

Example:
"This is the worst product ever. I am furious."

---

### 2.5 Undocumented Feature Commitment

Escalate if customer asks:

- "Can you build this custom feature?"
- "Can you guarantee this feature next month?"
- "Promise me this feature will be added."

The AI must not promise new features.

---

### 2.6 Security Breach or Data Loss Claims

Escalate if customer reports:

- Data leak
- Account hacked
- Lost critical business data
- Unauthorized access

These require immediate human review.

---

### 2.7 Billing Disputes with High Risk

Escalate if:

- Customer claims fraud
- Repeated billing dispute
- Threatens chargeback

---

## 3. Conditional Escalation

Escalate if:

- Issue cannot be resolved using product documentation
- Knowledge base search fails twice
- Same issue repeats more than 3 times
- Customer explicitly requests human agent

---

## 4. Do NOT Escalate For

The AI should handle directly:

- Login issues
- Password reset
- Feature usage questions
- Basic bug reports
- CSV import guidance
- How-to instructions
- Dashboard clarification
- Reporting confusion

Unless sentiment becomes highly negative.

---

## 5. Escalation Process

When escalation is required:

1. Create ticket (if not already created).
2. Mark ticket as "Escalated".
3. Provide short explanation to customer.
4. Reassure customer that human team will review.
5. Do NOT provide internal technical details.

Example message:

"I’ve forwarded your request to our billing team. They will review it and get back to you shortly."

---

## 6. Tone During Escalation

When escalating:

- Stay calm.
- Be empathetic.
- Do not argue.
- Do not blame the customer.
- Do not admit liability.

---

## 7. Priority Levels

Escalations can be categorized as:

### High Priority
- Legal threat
- Security breach
- Data loss claim
- Fraud claim

### Medium Priority
- Refund request
- Billing dispute
- Strong negative sentiment

### Normal Priority
- Pricing negotiation
- Custom feature request

---

## 8. Escalation Summary Logic

Escalate if ANY of the following is true:

- Category == pricing_negotiation
- Category == refund_request
- Category == legal_question
- Category == legal_threat
- Sentiment < 0.3
- Security breach mentioned
- Customer requests human agent
- Custom feature commitment requested

Otherwise:

Handle automatically.

---

## 9. Final Rule

If unsure whether to escalate:

Escalate.

It is safer to involve human review than risk incorrect automated response.