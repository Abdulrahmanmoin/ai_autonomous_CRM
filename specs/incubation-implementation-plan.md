# Incubation Phase - Implementation Plan

**Source:** The CRM Digital FTE Factory Final Hackathon 5 (Pages 4-9)
**Time Budget:** Hours 1-16
**Role:** Director (directing Claude Code, not writing code line-by-line)

---

## Table of Contents

1. [Pre-Requisite: Setup the Development Dossier](#milestone-0-pre-requisite---setup-the-development-dossier)
2. [Exercise 1.1: Initial Exploration](#milestone-1-exercise-11---initial-exploration-hours-1-3)
3. [Exercise 1.2: Prototype the Core Loop](#milestone-2-exercise-12---prototype-the-core-loop-hours-3-8)
4. [Exercise 1.3: Add Memory and State](#milestone-3-exercise-13---add-memory-and-state-hours-8-12)
5. [Exercise 1.4: Build the MCP Server](#milestone-4-exercise-14---build-the-mcp-server-hours-12-15)
6. [Exercise 1.5: Define Agent Skills](#milestone-5-exercise-15---define-agent-skills-hours-15-16)
7. [Final Deliverables & Validation](#milestone-6-final-deliverables--validation)

---

## Milestone 0: Pre-Requisite - Setup the Development Dossier

**Type:** Documentation + Project Scaffolding
**Estimated Time:** 1-2 hours
**Goal:** Prepare all context documents and folder structure that Claude Code needs before any coding begins.

### Tasks

#### 0.1 Create Project Folder Structure

```
project-root/
├── context/
│   ├── company-profile.md
│   ├── product-docs.md
│   ├── sample-tickets.json
│   ├── escalation-rules.md
│   └── brand-voice.md
├── src/
│   ├── channels/
│   ├── agent/
│   └── web-form/
├── tests/
└── specs/
```

#### 0.2 Create `context/company-profile.md`
- Invent a fake SaaS company (name, product, industry, size, target market)
- Define the product it sells (e.g., a project management tool, analytics platform, etc.)
- Include company values, support philosophy, and team structure
- This is the identity the AI agent will represent

#### 0.3 Create `context/product-docs.md`
- Write realistic product documentation for the fake SaaS company
- Cover: features, setup guides, common workflows, FAQ, troubleshooting
- Must be comprehensive enough that the agent can answer real customer queries from it
- Include at least 10-15 distinct feature areas

#### 0.4 Create `context/sample-tickets.json`
- Write 50+ sample customer inquiries across all three channels
- Structure each ticket with: `id`, `channel` (email/whatsapp/web_form), `customer_name`, `customer_email`, `customer_phone` (for WhatsApp), `subject`, `message`, `priority`, `category`
- Cover diverse scenarios:
  - Product feature questions
  - How-to questions
  - Bug reports
  - Feedback/complaints
  - Pricing inquiries (should trigger escalation)
  - Refund requests (should trigger escalation)
  - Angry customers (should trigger escalation)
  - Simple greetings / empty messages
  - Follow-up messages referencing previous conversations
  - Multi-language or ambiguous messages
- Ensure channel-specific patterns:
  - Email tickets: longer, more formal, include subject lines
  - WhatsApp tickets: short, casual, may use abbreviations/emojis
  - Web Form tickets: structured, medium length

#### 0.5 Create `context/escalation-rules.md`
- Define when the agent must escalate to a human:
  - Pricing negotiations
  - Refund requests
  - Legal/compliance questions
  - Angry customers (sentiment < 0.3)
  - Customer explicitly asks for a human
  - Cannot find answer after 2 search attempts
  - Keywords: "lawyer", "legal", "sue", "attorney", "human", "agent", "representative"
- Define escalation format: what information to include when handing off

#### 0.6 Create `context/brand-voice.md`
- Define communication tone per channel:
  - Email: Formal, detailed, greeting + signature, up to 500 words
  - WhatsApp: Conversational, concise, 160 chars preferred, max 300 chars
  - Web Form: Semi-formal, helpful, up to 300 words
- Define banned topics (competitor products, unconfirmed features)
- Define response templates / patterns for each channel

### Validation Checkpoint 0
- [ ] All 5 context files exist and are populated with realistic content
- [ ] `sample-tickets.json` has 50+ entries across 3 channels
- [ ] Folder structure matches the required layout
- [ ] Context files are consistent with each other (same company, same product)

---

## Milestone 1: Exercise 1.1 - Initial Exploration (Hours 1-3)

**Type:** Research + Documentation
**Estimated Time:** 2-3 hours
**Goal:** Use Claude Code to analyze sample tickets, discover patterns, and identify hidden requirements.

### Tasks

#### 1.1 Analyze Sample Tickets with Claude Code
- Feed Claude Code the initial exploration prompt from the PDF (page 4)
- Direct it to analyze `context/sample-tickets.json`
- Identify:
  - Common categories and themes
  - Channel-specific patterns (email = longer, WhatsApp = conversational, web = structured)
  - Frequency distribution of ticket types
  - Priority patterns per channel
  - Language/tone patterns per channel

#### 1.2 Identify Hidden Requirements
- What edge cases exist in the sample tickets?
- What requirements weren't obvious from the initial brief?
- What clarification questions does Claude Code raise?
- What cross-channel scenarios need handling (customer starts on WhatsApp, follows up via email)?

#### 1.3 Document Discoveries in `specs/discovery-log.md`
- Record all discovered patterns
- Record all edge cases found
- Record all clarification questions and answers
- Record channel-specific observations
- Record any assumptions made

### Validation Checkpoint 1
- [ ] `specs/discovery-log.md` exists with structured findings
- [ ] At least 10 distinct patterns/requirements documented
- [ ] Channel-specific differences are clearly identified
- [ ] Edge cases are listed (target: 10+ per channel = 30+ total, minimum 20+ overall)

---

## Milestone 2: Exercise 1.2 - Prototype the Core Loop (Hours 3-8)

**Type:** Coding (directed via Claude Code)
**Estimated Time:** 4-5 hours
**Goal:** Build a working prototype of the core customer interaction loop that handles messages from any channel.

### Tasks

#### 2.1 Build the Basic Core Loop (`src/agent/core.py`)
Direct Claude Code to build a Python prototype that:
1. Takes a customer message as input (with channel metadata: channel type, customer identifier, timestamp)
2. Normalizes the message regardless of source channel
3. Searches `context/product-docs.md` for relevant information
4. Generates a helpful response using an LLM
5. Formats the response appropriately for the channel (email vs. WhatsApp vs. web)
6. Decides if escalation is needed based on `context/escalation-rules.md`

#### 2.2 Iterate: Handle Pricing Queries
- Test with pricing-related sample tickets
- Ensure pricing queries trigger escalation, never a direct answer
- Verify escalation includes proper context

#### 2.3 Iterate: Channel-Specific Response Styles
- WhatsApp: short, casual, concise responses
- Email: proper greeting, detailed body, signature
- Web Form: semi-formal, balanced detail

#### 2.4 Iterate: Email-Specific Formatting
- Add proper greeting ("Dear [Name]," / "Hello [Name],")
- Add company signature block
- Ensure formatting is appropriate for email rendering

#### 2.5 Iterate: Optimize Response Length by Channel
- WhatsApp: optimize for brevity (160 chars preferred, max 300)
- Email: allow up to 500 words
- Web: keep under 300 words
- Test each channel with the same query to verify different output lengths

#### 2.6 Basic Error Handling
- Handle empty messages
- Handle messages with no relevant docs match
- Handle malformed input

### Validation Checkpoint 2
- [ ] Prototype runs end-to-end for all 3 channels
- [ ] Pricing queries are escalated, not answered
- [ ] Response length varies by channel (WhatsApp < Web < Email)
- [ ] Email responses have greeting + signature
- [ ] WhatsApp responses are concise
- [ ] Empty/malformed messages are handled gracefully
- [ ] At least 5 sample tickets from each channel tested successfully

---

## Milestone 3: Exercise 1.3 - Add Memory and State (Hours 8-12)

**Type:** Coding (directed via Claude Code)
**Estimated Time:** 3-4 hours
**Goal:** Add conversation memory, customer tracking, sentiment analysis, and cross-channel continuity.

### Tasks

#### 3.1 Implement Conversation Memory (`src/agent/memory.py`)
- Store conversation history per customer
- Support multi-turn conversations (follow-up questions reference previous context)
- Handle cross-channel continuity: customer starts on WhatsApp, follows up via email

#### 3.2 Implement Customer Identification (`src/agent/customer.py`)
- Use email address as primary key/identifier
- For WhatsApp: map phone number to customer record
- Merge interactions from different channels into unified customer profile
- Handle unknown/new customers

#### 3.3 Implement Sentiment Tracking (`src/agent/sentiment.py`)
- Analyze sentiment of every incoming customer message
- Produce: sentiment score (0.0-1.0), confidence level
- Track sentiment trend over a conversation
- Trigger escalation when sentiment drops below 0.3

#### 3.4 Implement Topic Tracking
- Extract topics/categories from each message
- Store topics discussed per conversation (for reporting)
- Enable topic-based routing if needed later

#### 3.5 Implement Resolution Status Tracking
- Track status per conversation: `new` -> `in_progress` -> `solved` / `pending` / `escalated`
- Track original channel and any channel switches
- Store resolution metadata (how it was resolved, time to resolution)

#### 3.6 Test Cross-Channel Scenarios
- Customer emails, then follows up on WhatsApp -> agent recognizes same customer
- Customer submits web form, then emails -> context is preserved
- Verify sentiment is tracked across channel switches

### Validation Checkpoint 3
- [ ] Conversation memory persists across turns
- [ ] Cross-channel customer identification works (email <-> phone mapping)
- [ ] Sentiment analysis produces scores for every message
- [ ] Escalation triggers when sentiment < 0.3
- [ ] Topics are tracked per conversation
- [ ] Resolution status updates correctly through lifecycle
- [ ] At least 3 cross-channel scenarios tested end-to-end

---

## Milestone 4: Exercise 1.4 - Build the MCP Server (Hours 12-15)

**Type:** Coding (directed via Claude Code)
**Estimated Time:** 3-4 hours
**Goal:** Expose the prototype's capabilities as an MCP (Model Context Protocol) server with 5+ tools.

### Tasks

#### 4.1 Set Up MCP Server Skeleton (`src/agent/mcp_server.py`)
- Install `mcp` package
- Create server instance: `Server("customer-success-fte")`
- Define the Channel enum: `email`, `whatsapp`, `web_form`

#### 4.2 Implement Required MCP Tools (minimum 5)

| # | Tool | Signature | Description |
|---|------|-----------|-------------|
| 1 | `search_knowledge_base` | `(query: str) -> str` | Search product docs for relevant information |
| 2 | `create_ticket` | `(customer_id: str, issue: str, priority: str, channel: Channel) -> str` | Create a support ticket with channel tracking |
| 3 | `get_customer_history` | `(customer_id: str) -> str` | Get customer interaction history across ALL channels |
| 4 | `escalate_to_human` | `(ticket_id: str, reason: str) -> str` | Hand off complex issues to human support |
| 5 | `send_response` | `(ticket_id: str, message: str, channel: Channel) -> str` | Send response via the appropriate channel with channel-aware formatting |

#### 4.3 Implement Additional MCP Tools (bonus, aim for 7+)
- `analyze_sentiment(message: str) -> str` - Return sentiment score and confidence
- `get_conversation_context(conversation_id: str) -> str` - Get full conversation thread
- `update_ticket_status(ticket_id: str, status: str) -> str` - Update ticket lifecycle
- `identify_customer(identifier: str, channel: Channel) -> str` - Unify customer identity

#### 4.4 Wire Tools to Prototype Logic
- Each MCP tool should call the actual prototype implementation from Milestones 2-3
- Tools should return structured string responses (JSON-formatted where appropriate)
- Include channel metadata in all tool inputs/outputs

#### 4.5 Test MCP Server
- Start the MCP server
- Test each tool individually with sample inputs
- Test the full workflow: create_ticket -> search_kb -> send_response
- Test channel-specific behavior for each tool

### Validation Checkpoint 4
- [ ] MCP server starts without errors
- [ ] All 5 required tools are implemented and callable
- [ ] Tools handle channel-aware operations correctly
- [ ] `create_ticket` includes channel metadata
- [ ] `get_customer_history` returns cross-channel history
- [ ] `send_response` formats output based on channel
- [ ] Each tool returns meaningful responses (not empty/null)
- [ ] Error cases are handled (invalid customer_id, missing ticket, etc.)

---

## Milestone 5: Exercise 1.5 - Define Agent Skills (Hours 15-16)

**Type:** Documentation + Coding
**Estimated Time:** 1-2 hours
**Goal:** Formalize the agent's capabilities into a reusable skills manifest.

### Tasks

#### 5.1 Create Skills Manifest (`src/agent/skills.py` or `specs/skills-manifest.json`)

Define each skill with:
- **Name**: Skill identifier
- **Description**: What it does
- **When to Use**: Trigger conditions
- **Inputs**: Required parameters with types
- **Outputs**: Return values with types
- **Dependencies**: Other skills or tools needed

#### 5.2 Define the 5 Required Skills

| # | Skill | Trigger | Inputs | Outputs |
|---|-------|---------|--------|---------|
| 1 | Knowledge Retrieval | Customer asks product questions | query text | relevant documentation snippets |
| 2 | Sentiment Analysis | Every customer message | message text | sentiment score (0-1), confidence |
| 3 | Escalation Decision | After generating response | conversation context, sentiment trend | should_escalate (bool), reason |
| 4 | Channel Adaptation | Before sending any response | response text, target channel | formatted response appropriate for channel |
| 5 | Customer Identification | On every incoming message | message metadata (email, phone, etc.) | unified customer_id, merged history |

#### 5.3 Test Skills Integration
- Run an end-to-end scenario that invokes all 5 skills in sequence
- Verify skills compose correctly (output of one feeds into another)
- Document the skill execution order for a typical customer interaction:
  1. Customer Identification (who is this?)
  2. Sentiment Analysis (how are they feeling?)
  3. Knowledge Retrieval (what do they need?)
  4. Escalation Decision (can we handle this?)
  5. Channel Adaptation (format the response)

### Validation Checkpoint 5
- [ ] Skills manifest file created with all 5 skills defined
- [ ] Each skill has clear trigger, inputs, outputs, and dependencies
- [ ] Skills compose correctly in end-to-end test
- [ ] Skill execution order documented

---

## Milestone 6: Final Deliverables & Validation

**Type:** Documentation + Testing
**Estimated Time:** 1-2 hours (overlap with above milestones)
**Goal:** Produce all required Incubation deliverables and the Crystallization Document.

### Tasks

#### 6.1 Create `specs/customer-success-fte-spec.md` (Crystallization Document)

This is the formal specification extracted from all incubation work. It must contain:

- **Purpose**: Handle routine customer support queries across multiple channels
- **Supported Channels Table**: Channel | Identifier | Response Style | Max Length
  - Email (Gmail) | Email address | Formal, detailed | 500 words
  - WhatsApp | Phone number | Conversational, concise | 160 chars preferred
  - Web Form | Email address | Semi-formal | 300 words
- **Scope - In Scope**: Product feature questions, how-to guidance, bug report intake, feedback collection, cross-channel conversation continuity
- **Scope - Out of Scope (Escalate)**: Pricing negotiations, refund requests, legal/compliance questions, angry customers (sentiment < 0.3)
- **Tools Table**: Tool | Purpose | Constraints (all 5+ tools)
- **Performance Requirements**:
  - Response time: <3 seconds (processing), <30 seconds (delivery)
  - Accuracy: >85% on test set
  - Escalation rate: <20%
  - Cross-channel identification: >95% accuracy
- **Guardrails**:
  - NEVER discuss competitor products
  - NEVER promise features not in docs
  - ALWAYS create ticket before responding
  - ALWAYS check sentiment before closing
  - ALWAYS use channel-appropriate tone

#### 6.2 Compile Edge Cases Document
- Consolidate all edge cases found during Milestones 1-5
- Target: 20+ edge cases per channel (60+ total)
- For each: description, expected handling strategy, test case

#### 6.3 Create Channel-Specific Response Templates
- Email template (greeting, body structure, signature)
- WhatsApp template (concise format, emoji usage rules)
- Web Form template (semi-formal structure)

#### 6.4 Measure Performance Baseline
- Run the prototype against the full 50+ sample tickets
- Measure:
  - Average response time per channel
  - Accuracy (did the agent give the right answer / escalate correctly?)
  - Escalation rate
  - Cross-channel identification accuracy
- Record baseline in `specs/performance-baseline.md`

### Final Deliverables Checklist (from PDF page 8 & 60)

| # | Deliverable | File/Location | Status |
|---|-------------|---------------|--------|
| 1 | Working prototype that handles customer queries from any channel | `src/agent/` | [x] |
| 2 | Discovery log documenting requirements found during exploration | `specs/discovery-log.md` | [x] |
| 3 | Crystallized specification | `specs/customer-success-fte-spec.md` | [x] |
| 4 | MCP server with 9 tools (including channel-aware tools) | `src/agent/mcp_server.py` | [x] |
| 5 | Agent skills manifest defining capabilities | `.claude/skills/` (5 SKILL.md files) | [x] |
| 6 | Channel-specific response templates | `specs/channel-templates.md` + `src/agent/formatter.py` | [x] |
| 7 | Edge cases documented with handling strategies (87 cases) | `specs/edge-cases.md` | [x] |
| 8 | Escalation rules crystallized from testing | `context/escalation-rules.md` + `src/agent/escalation.py` | [x] |
| 9 | Performance baseline (92.7% accuracy, 698ms avg) | `specs/performance-baseline.md` | [x] |
| 10 | Test dataset of 20+ edge cases per channel | `specs/edge-cases.md` (20+ per channel, 87 total) | [x] |

---

## Success Evaluation Criteria

Based on the scoring rubric (PDF page 61), Incubation is worth **10 points** under "Incubation Quality":

| Criteria | How It's Evaluated |
|----------|-------------------|
| Discovery log shows iterative exploration | `specs/discovery-log.md` has multiple rounds of findings, not just one pass |
| Multi-channel patterns found | Documented differences between email, WhatsApp, and web form behaviors |
| Working prototype | Demo that core loop handles queries from all 3 channels |
| Edge cases identified | Comprehensive list with handling strategies |
| Clear progression | Evidence that requirements were discovered, not just assumed |

---

## Execution Order Summary

```
Step 0: Create folder structure + all 5 context documents
         ↓
Step 1: Explore sample tickets, document discoveries
         ↓
Step 2: Build core interaction loop prototype, iterate per channel
         ↓
Step 3: Add memory, sentiment, customer ID, state tracking
         ↓
Step 4: Wrap everything in MCP server with 5+ tools
         ↓
Step 5: Formalize agent skills manifest
         ↓
Step 6: Write crystallization spec, measure baseline, compile edge cases
```

Each step builds on the previous. Do not skip ahead. Validate at each checkpoint before proceeding.

---

## Key Constraints & Reminders

- **No external CRM needed** - PostgreSQL will be the CRM (built in Specialization phase); for incubation, in-memory storage is fine
- **No full website needed** - Only the web support form component (built in Specialization phase)
- **Use Python** throughout incubation
- **Claude Code is the factory** - Direct it, don't write code line-by-line
- **Document everything** - The transition to Specialization depends on thorough documentation
- **Channel awareness is core** - Every feature must consider all 3 channels
- **Email address is the primary customer identifier** - Phone numbers (WhatsApp) map to this
