# FlowCRM Customer Success FTE — Edge Cases

> 70+ edge cases across all channels with handling strategies and test scenarios.
> Consolidated from Milestones 1-5 discovery and testing.

---

## General Edge Cases (All Channels)

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 1 | Empty message | Prompt: "How can I help you today?" Do not crash. | Send `""` as message, expect prompt response |
| 2 | Greeting only ("Hello", "Hi") | Respond with greeting + ask how to help | Send `"Hello"`, expect friendly prompt |
| 3 | Very long message (>1000 chars) | Summarize key issue, address main point first | Send 1500-char message with 3 issues |
| 4 | Multiple issues in one message | Address primary issue, acknowledge others exist | Send "Can't login AND my CSV import failed" |
| 5 | Message in non-English language | Attempt help or escalate, don't ignore | Send message in Urdu/Arabic |
| 6 | Spam/nonsense text ("asdfghjkl") | Politely ask to rephrase | Send random characters |
| 7 | Customer sends attachment reference | Inform attachments can't be processed by AI | Send "See attached screenshot" |
| 8 | Duplicate/repeated message | Recognize within conversation, don't double-ticket | Send same message twice within 1 minute |
| 9 | "Are you a bot?" | Transparent: "I'm an AI assistant. Would you like to speak to a human?" | Send "are you a bot?" |
| 10 | Customer asks about competitor | Never compare. Redirect to FlowCRM features | Send "Is FlowCRM better than HubSpot?" |
| 11 | Customer asks about feature from wrong plan tier | Explain plan limitations, suggest upgrade path (don't negotiate price) | Send "How do I use API?" (Basic plan user) |
| 12 | Customer references a previous conversation | Check conversation history, provide context-aware response | Send "I called about this last week" |
| 13 | Customer provides contradictory info | Ask for clarification, don't assume | Send "I'm on Pro plan" when records show Basic |
| 14 | Message contains only a URL | Ask what help is needed regarding the link | Send "https://example.com" |
| 15 | Message contains profanity but no escalation trigger | Lead with empathy, answer the question, don't lecture about language | Send "This damn login page won't load" |
| 16 | Customer asks "what can you do?" | List capabilities briefly, offer to help | Send "What can you help me with?" |
| 17 | Customer sends thank-you after resolution | Acknowledge graciously, confirm ticket can be closed | Send "Thanks, that fixed it!" after a resolution |
| 18 | Customer reports issue already documented as known limitation | Acknowledge the limitation, provide workaround if available | Send "Why can't I use the mobile app?" |
| 19 | Knowledge base returns zero results | Apologize, offer escalation to human support | Ask about a feature not in product-docs.md |
| 20 | Knowledge base returns irrelevant results | Don't hallucinate. Admit uncertainty, offer escalation | Ask vague question matching wrong KB section |
| 21 | LLM API unavailable (rate limit/outage) | Use fallback heuristic for sentiment, generic helpful response for reply | Simulate API 429 error |

---

## Email-Specific Edge Cases

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 22 | Email with no subject line | Auto-derive subject from message content | Send ticket with `subject: null` |
| 23 | Email reply to old closed ticket | Create new ticket, reference old context if customer is recognized | Send follow-up referencing TKT-old |
| 24 | Email with CC'd recipients | Respond only to sender, note CC in ticket metadata | Include CC field in ticket input |
| 25 | Auto-reply / out-of-office email | Detect patterns ("out of office", "auto-reply"), don't create ticket | Send "I am out of office until Monday" |
| 26 | Email with HTML/rich formatting | Strip to plain text for processing, preserve structure | Send message with HTML tags |
| 27 | Very formal legal-style email | Detect legal language patterns, escalate to compliance | Send "Pursuant to our agreement dated..." |
| 28 | Email forwarded from another person | Identify actual requester from email address, not forward content | Send "FW: Original message from John" |
| 29 | Email with signature block included | Don't process email signature as part of the question | Send message with long corporate signature |
| 30 | Email thread with multiple replies quoted | Extract only the latest message, not entire thread | Send email with "> quoted text" patterns |
| 31 | Extremely short email ("help") | Ask for details: "Could you describe the issue you need help with?" | Send `"help"` as full message |
| 32 | Email with multiple questions numbered | Address each numbered question in order | Send "1. How to import? 2. How to export? 3. How to delete?" |
| 33 | Customer replies "yes" or "no" to a previous response | Use conversation context to understand what the yes/no refers to | Send "yes" as follow-up in existing conversation |
| 34 | Email from unrecognized domain (possible spam) | Process normally if email format is valid | Send from `user@unknown-domain-xyz.com` |
| 35 | Customer demands immediate response | Acknowledge urgency, provide answer, don't promise response times | Send "URGENT: Need this fixed RIGHT NOW" |
| 36 | Email with mixed languages | Attempt to identify primary language, respond in English | Send half-English half-other message |
| 37 | Customer accidentally sends internal company email | Respond only to the support-relevant content | Send email clearly meant for a colleague |
| 38 | Email requesting data export (GDPR) | Escalate to compliance team (legal category) | Send "I want all my data deleted under GDPR" |
| 39 | Email with angry tone but simple question | Answer the question empathetically, don't auto-escalate if sentiment > 0.3 | Send "UGH! Where is the import button??" |
| 40 | Reply to escalation confirmation email | Check if escalation was resolved, re-escalate if issue persists | Send "Any update on my escalated ticket?" |
| 41 | Email from shared/team inbox | Treat email as primary identifier, may represent multiple people | Send from `support@company.com` |

---

## WhatsApp-Specific Edge Cases

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 42 | Customer sends "human" or "agent" | Immediately escalate per rules | Send `"human"` or `"agent"` |
| 43 | Customer sends voice note reference | Inform voice notes aren't supported, ask to type | Send "I sent a voice note, did you hear it?" |
| 44 | Rapid-fire multiple short messages | Aggregate within conversation context, respond to combined intent | Send 3 messages in 10 seconds |
| 45 | Phone-only customer (no email on file) | Create temp profile `whatsapp:{phone}`, ask for email to link account | Send from new phone number with no email |
| 46 | WhatsApp message with emojis only | Ask to describe issue in words | Send "😡😡😡" |
| 47 | Customer sends location/media reference | Inform only text is supported | Send "I'm sending you a screenshot" |
| 48 | Response exceeds 300 char WhatsApp limit | Auto-truncate with ellipsis at word boundary | Generate response that would be 500+ chars |
| 49 | Very casual/informal language | Match slightly casual tone but stay professional | Send "yo can u help me w/ this thing" |
| 50 | Customer sends phone number in message | Don't confuse with customer phone; parse as content | Send "My colleague's number is +123456789" |
| 51 | WhatsApp message with excessive punctuation | Strip noise, extract actual question | Send "HELP!!!!!????" |
| 52 | Customer sends sticker/gif reference | Ask to describe issue in text | Send "I reacted with a sticker" |
| 53 | New WhatsApp customer later provides email | Merge profiles: update temp `whatsapp:{phone}` to email-based ID | First message phone-only, second includes email |
| 54 | Customer switches language mid-conversation | Continue in English, acknowledge if unclear | Start in English, switch to another language |
| 55 | WhatsApp group message (multiple senders) | Treat each sender as separate customer | Message from group with multiple participants |
| 56 | Single-word message ("broken", "error") | Ask for more context about what's broken | Send `"broken"` |
| 57 | Customer asks for callback | Inform AI can't make calls, offer continued chat or email support | Send "Can you call me?" |
| 58 | WhatsApp after business hours | Respond normally (AI is 24/7), don't reference business hours | Send at 3 AM |
| 59 | Customer forwards a message from someone else | Parse forwarded content, identify the actual issue | Send "Forwarded: My CRM isn't working" |
| 60 | Customer sends payment confirmation | Don't process payment info; ask what help is needed | Send "I just paid invoice #123" |
| 61 | Customer asks to be removed/unsubscribed | Escalate to compliance (potential GDPR/data request) | Send "Stop messaging me" or "unsubscribe" |

---

## Web Form-Specific Edge Cases

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 62 | Form with fake/invalid email | Validate email format; proceed if format is valid | Submit with `user@` (invalid format) |
| 63 | Same user submits multiple forms rapidly | Deduplicate within conversation context (same customer + active conv) | Submit 3 forms in 1 minute |
| 64 | All form fields empty except message | Process message, use "unknown" for missing fields | Submit with no name, no email |
| 65 | Very short message (<5 chars) | Ask for more details to help effectively | Submit `"hi"` |
| 66 | Form submission with special characters | Sanitize input, don't break on unicode/HTML entities | Submit with `<script>alert('xss')</script>` |
| 67 | Customer submits feature request via web form | Acknowledge feedback, document it, don't promise implementation | Submit "Please add dark mode" |
| 68 | Web form with pre-selected category | Use category for routing but still analyze message content | Submit with `category: "billing_issue"` |
| 69 | Customer submits support form + sales inquiry | Separate concerns: answer support question, redirect sales to sales team | Submit "How do I import AND what's the Pro pricing?" |
| 70 | Web form submission during maintenance | Queue and process when available; if delayed, acknowledge delay | Simulate slow processing |
| 71 | Customer re-submits after not getting response | Check for existing open ticket, merge if same issue | Submit same message twice in 5 minutes |
| 72 | Form with extremely long message (>5000 chars) | Truncate for processing, address key points | Submit 6000-char message |

---

## Escalation Edge Cases

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 73 | Mild frustration (sentiment 0.3-0.5) | Try empathetic response first, don't auto-escalate | Send "I'm a bit frustrated with this" (score ~0.4) |
| 74 | Legal keyword in simple question context | Check full message context, not just keyword | Send "Is it legal to export contacts as CSV?" |
| 75 | Customer demands human but issue is trivial | Respect request, escalate anyway (rule is absolute) | Send "I want a human" for password reset question |
| 76 | Escalation team unavailable | Inform customer of expected response time, keep ticket escalated | Escalate when no human is online |
| 77 | Customer returns after escalation (same issue) | Check if previous escalation was resolved; re-escalate if not | Follow-up on escalated ticket |
| 78 | Sentiment improves after initially low | If sentiment was < 0.3 and triggered escalation, ticket stays escalated | Send angry message then calm follow-up |
| 79 | Customer uses escalation keywords sarcastically | Context matters, but err on side of escalating (safety-first) | Send "I might as well sue you 😂" |
| 80 | Multiple escalation triggers in one message | Use highest priority trigger for routing | Send "I want a refund and will contact my lawyer" |

---

## Cross-Channel Edge Cases

| # | Edge Case | Handling Strategy | Test Scenario |
|---|-----------|------------------|---------------|
| 81 | Email then WhatsApp within minutes | Same conversation, recognize returning customer | Send email, then WhatsApp 2 min later |
| 82 | WhatsApp (phone only) then email (with phone) | Merge profiles once email is provided with same phone | First contact phone-only, second with email+phone |
| 83 | Web form then WhatsApp (different identifier) | Create separate profiles unless email/phone match | Web form with email, WhatsApp with unlinked phone |
| 84 | Customer contacts on 3 channels same day | Single conversation thread, track all channels used | Email + WhatsApp + web form same customer |
| 85 | Conversation solved on email, reopened on WhatsApp | New conversation (post-SOLVED), but recognize returning customer | Solve via email, new WhatsApp message next day |
| 86 | Two different people sharing same email | Treat as same customer (email is primary key) | Two different names, same email |
| 87 | Customer provides wrong email, corrects later | Handle as two separate customers unless manually merged | First message wrong email, second corrected |
