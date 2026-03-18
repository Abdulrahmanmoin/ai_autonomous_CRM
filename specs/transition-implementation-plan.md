# FlowCRM — Transition Phase Implementation Plan

> **Source of truth** for all Transition Phase decisions.
> Based on PDF pages 9-20: "The Transition: From General Agent to Custom Agent"
>
> **Goal:** Transform the incubation prototype (in-memory, single-threaded, MCP-based)
> into a production-ready system (PostgreSQL, Kafka, OpenAI Agents SDK, Kubernetes).

---

## Decided Prerequisites

| Prerequisite | Decision |
|-------------|----------|
| **Database** | Neon Serverless PostgreSQL (connection string in `.env` as `POSTGRESQL_DB_LINK`) |
| **LLM** | Google Gemini (`gemini-2.5-flash`) via OpenAI-compatible endpoint |
| **Agents SDK Integration** | `OpenAIChatCompletionsModel` with `AsyncOpenAI(base_url="https://generativelanguage.googleapis.com/v1beta/openai/", api_key=GEMINI_API_KEY)` |
| **Kafka / Docker** | Docker Desktop (local `docker-compose` for Kafka) |
| **Package Manager** | `uv` with `.venv` |

---

## Documentation Lookup Rule

> **IMPORTANT:** Before implementing any library or technology, always fetch the latest
> documentation via the **connected Context7 MCP** server.
>
> Use `resolve-library-id` to find the library, then `query-docs` to get up-to-date
> API references, code examples, and usage patterns.
>
> **Libraries to look up during implementation:**
>
> | Library / Tech | Context7 Library ID | When to Look Up |
> |----------------|---------------------|-----------------|
> | OpenAI Agents SDK | `/openai/openai-agents-python` | Agent definition, `@function_tool`, `Runner`, `OpenAIChatCompletionsModel`, handoffs, guardrails |
> | FastAPI | Resolve at lookup time | API endpoints, webhook handlers, middleware |
> | asyncpg | Resolve at lookup time | PostgreSQL async queries, connection pooling |
> | Kafka (aiokafka) | Resolve at lookup time | Producer/consumer setup, topic management |
> | Pydantic | Resolve at lookup time | BaseModel, Field, validators |
> | Docker Compose | Resolve at lookup time | Service definitions, networking, volumes |
> | Kubernetes | Resolve at lookup time | Deployments, services, ConfigMaps |
>
> **Do NOT rely on memorized APIs.** Always verify against Context7 docs first.

---

## Table of Contents

1. [Overview & Architecture](#1-overview--architecture)
2. [Infrastructure Requirements](#2-infrastructure-requirements)
3. [Data Flow Diagrams](#3-data-flow-diagrams)
4. [Milestone 0: Extract & Document Discoveries](#milestone-0-extract--document-discoveries)
5. [Milestone 1: Production Folder Structure & Code Mapping](#milestone-1-production-folder-structure--code-mapping)
6. [Milestone 2: Transform MCP Tools to OpenAI Agents SDK](#milestone-2-transform-mcp-tools-to-openai-agents-sdk)
7. [Milestone 3: Production System Prompt](#milestone-3-production-system-prompt)
8. [Milestone 4: Database Schema & Persistence](#milestone-4-database-schema--persistence)
9. [Milestone 5: Transition Test Suite](#milestone-5-transition-test-suite)
10. [Milestone 6: Transition Validation & Checklist](#milestone-6-transition-validation--checklist)
11. [Scaling Strategy](#scaling-strategy)
12. [Risks & Mitigation](#risks--mitigation)
13. [Success Criteria](#success-criteria)

---

## 1. Overview & Architecture

The Transition Phase bridges Incubation (prototype) and Specialization (production deployment).

### What Changes

| Aspect | Incubation (Current) | Production (Target) |
|--------|---------------------|---------------------|
| Agent framework | MCP Server (FastMCP) | OpenAI Agents SDK (`@function_tool`) |
| State storage | In-memory dicts | PostgreSQL |
| Message queue | None | Kafka |
| Channel intake | Direct function calls | Gmail Webhook, Twilio Webhook, Web Form API |
| Response delivery | Return string | Gmail API, Twilio API, API/Email reply |
| Execution model | Single-threaded, sync | Async workers on Kubernetes |
| Search | Keyword matching | Vector similarity (pgvector) |
| Configuration | `.env` file + hardcoded | Environment variables + ConfigMaps |
| Error handling | Basic try/catch | Structured logging + retry logic + fallbacks |
| Input validation | Loose | Pydantic BaseModel schemas |
| Testing | Manual + ad-hoc scripts | pytest test suite with async support |
| Deployment | Local Python | Docker + Kubernetes (auto-scaling) |

### Target Architecture (from PDF page 20-21)

```
┌──────────────────────────────────────────────────────────────────┐
│                    PRODUCTION ARCHITECTURE                        │
│                                                                  │
│  CHANNEL INTAKE LAYER                                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │Gmail Webhook│  │Twilio Webhook│  │ Web Form    │              │
│  │  Handler    │  │  Handler     │  │  Handler    │              │
│  └──────┬──────┘  └──────┬───────┘  └──────┬──────┘              │
│         │                │                  │                     │
│         └────────────────┼──────────────────┘                     │
│                          ▼                                        │
│  EVENT STREAMING    ┌──────────┐                                  │
│                     │  Kafka   │                                  │
│                     │ (Events) │                                  │
│                     └────┬─────┘                                  │
│                          │                                        │
│  PROCESSING LAYER        ▼                                        │
│                    ┌───────────┐     ┌──────────┐                 │
│                    │  Agent    │────▶│ Postgres │                 │
│                    │  Worker   │     │  (State) │                 │
│                    └─────┬─────┘     └──────────┘                 │
│                          │                                        │
│  RESPONSE LAYER          ▼                                        │
│         ┌────────────────┼────────────────┐                       │
│         ▼                ▼                ▼                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │
│  │ Gmail API   │  │ Twilio API  │  │  API/Email  │               │
│  │  (Reply)    │  │  (Reply)    │  │  (Reply)    │               │
│  └─────────────┘  └─────────────┘  └─────────────┘               │
│                                                                   │
│  INFRASTRUCTURE                                                   │
│  ┌───────────────────────────────────────────────────────────┐    │
│  │                    Kubernetes Cluster                       │    │
│  │  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐              │    │
│  │  │API Pod │ │Worker 1│ │Worker 2│ │Worker N│ (Auto-Scale) │    │
│  │  └────────┘ └────────┘ └────────┘ └────────┘              │    │
│  └───────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

---

## 2. Infrastructure Requirements

### Required Services

| Service | Purpose | Local Dev | Production |
|---------|---------|-----------|------------|
| **PostgreSQL** | Customer, conversation, ticket, KB state | Docker container | Managed/K8s StatefulSet |
| **pgvector** | Vector similarity search for KB | PostgreSQL extension | Same |
| **Kafka** | Event streaming between channels and workers | Docker (KRaft mode) | Managed/K8s |
| **FastAPI** | HTTP API for webhooks and web form | Local uvicorn | K8s Deployment |
| **OpenAI Agents SDK** | Agent framework replacing MCP | pip install | Same |
| **Redis** (optional) | Caching, rate limiting | Docker container | Managed/K8s |
| **Docker** | Containerization | Docker Desktop | K8s runtime |
| **Kubernetes** | Orchestration, auto-scaling | minikube / kind | Cloud K8s |

### Kafka Topics

| Topic | Producer | Consumer | Purpose |
|-------|----------|----------|---------|
| `incoming-messages` | Channel handlers (Gmail, Twilio, Web) | Agent Worker | New customer messages |
| `outgoing-responses` | Agent Worker | Channel handlers | Agent responses to send |
| `escalation-events` | Agent Worker | Escalation handler | Tickets needing human review |
| `agent-metrics` | Agent Worker | Metrics collector | Performance telemetry |

### PostgreSQL Tables (from PDF page 22)

| Table | Purpose |
|-------|---------|
| `customers` | Unified customer profiles (email, phone, name, metadata) |
| `customer_identifiers` | Cross-channel identity mapping (email, phone, whatsapp) |
| `conversations` | Conversation threads with status and channel tracking |
| `messages` | Individual messages with sentiment, role, channel |
| `tickets` | Support tickets with priority, status, category |
| `knowledge_base` | Product docs with embeddings for vector search |

---

## 3. Data Flow Diagrams

### Incoming Message Flow

```
Customer sends message
       │
       ▼
Channel Handler (Gmail/Twilio/WebForm)
       │
       ├─ Parse & normalize message
       ├─ Extract sender identity (email/phone)
       ├─ Validate input
       │
       ▼
Kafka topic: incoming-messages
  {message, channel, sender_id, timestamp, metadata}
       │
       ▼
Agent Worker (Kafka consumer)
       │
       ├─ 1. Identify customer  ──────► PostgreSQL: customers, customer_identifiers
       ├─ 2. Create/get ticket  ──────► PostgreSQL: tickets
       ├─ 3. Get conversation   ──────► PostgreSQL: conversations, messages
       ├─ 4. Analyze sentiment  ──────► LLM (OpenAI/Gemini)
       ├─ 5. Check escalation   ──────► Rules engine
       │      ├─ If escalate ──────────► Kafka: escalation-events → STOP
       │      └─ If handle → continue
       ├─ 6. Search KB          ──────► PostgreSQL: knowledge_base (pgvector)
       ├─ 7. Generate response  ──────► LLM via OpenAI Agents SDK
       ├─ 8. Format for channel ──────► Channel formatter
       ├─ 9. Store messages     ──────► PostgreSQL: messages
       │
       ▼
Kafka topic: outgoing-responses
  {ticket_id, response, channel, recipient}
       │
       ▼
Channel Handler (response delivery)
       │
       ├─ Gmail API (email reply)
       ├─ Twilio API (WhatsApp reply)
       └─ API response (web form)
```

### Escalation Flow

```
Agent Worker detects escalation trigger
       │
       ▼
Kafka topic: escalation-events
  {ticket_id, customer_id, reason, priority, context}
       │
       ▼
Escalation Handler
       ├─ Update ticket status → "escalated" (PostgreSQL)
       ├─ Send customer acknowledgment via outgoing-responses
       └─ Notify human team (email/Slack/dashboard)
```

---

## Milestone 0: Extract & Document Discoveries

**Type:** Documentation
**Estimated Time:** 30 minutes
**Goal:** Create `specs/transition-checklist.md` documenting all incubation discoveries.
**PDF Reference:** Page 10-11 (Step 1)

### Tasks

#### 0.1 Create `specs/transition-checklist.md`

Consolidate from existing incubation artifacts:

| Section | Source |
|---------|--------|
| Discovered Requirements | `specs/discovery-log.md` sections 8, 12 |
| Working Prompts | `src/agent/core.py` → `SYSTEM_PROMPT`, `CHANNEL_INSTRUCTIONS` |
| Edge Cases Found | `specs/edge-cases.md` (87 cases) |
| Response Patterns | `specs/channel-templates.md` |
| Escalation Rules (Finalized) | `context/escalation-rules.md` + `src/agent/escalation.py` |
| Performance Baseline | `specs/performance-baseline.md` (92.7% accuracy, 698ms avg) |

#### 0.2 Review and confirm all items are complete

Cross-reference against PDF page 19 pre-transition checklist:
- [x] Working prototype that handles basic queries
- [x] Documented edge cases (87, target was 10+)
- [x] Working system prompt
- [x] MCP tools defined and tested (9 tools)
- [x] Channel-specific response patterns identified
- [x] Escalation rules finalized
- [x] Performance baseline measured

### Validation Checkpoint 0
- [x] `specs/transition-checklist.md` exists with all 6 sections populated
- [x] Every section references the incubation source file
- [x] No blank/TODO items remain

---

## Milestone 1: Production Folder Structure & Code Mapping

**Type:** Architecture + Setup
**Estimated Time:** 1 hour
**Goal:** Create the production directory structure and map incubation code to production components.
**PDF Reference:** Page 12-13 (Step 2)

### Tasks

#### 1.1 Create Production Folder Structure

```
src/
├── agent/
│   ├── __init__.py
│   ├── customer_success_agent.py    # Agent definition (OpenAI Agents SDK)
│   ├── tools.py                      # All @function_tool definitions
│   ├── prompts.py                    # System prompts (from prototype)
│   └── formatters.py                 # Channel-specific response formatting
├── channels/
│   ├── __init__.py
│   ├── gmail_handler.py              # Gmail webhook + reply
│   ├── whatsapp_handler.py           # Twilio WhatsApp webhook + reply
│   └── web_form_handler.py           # Web form API endpoint
├── workers/
│   ├── __init__.py
│   ├── message_processor.py          # Kafka consumer + agent runner
│   └── metrics_collector.py          # Background metrics aggregation
├── api/
│   ├── __init__.py
│   └── main.py                       # FastAPI application
├── database/
│   ├── schema.sql                    # PostgreSQL schema
│   ├── migrations/                   # Database migrations
│   └── queries.py                    # Database access layer (asyncpg)
├── tests/
│   ├── test_agent.py
│   ├── test_channels.py
│   └── test_e2e.py
├── k8s/                              # Kubernetes manifests
├── Dockerfile
├── docker-compose.yml                # Local development stack
└── requirements.txt
```

#### 1.2 Create Code Mapping Document

Map each incubation module to its production destination:

| Incubation File | Production File | Migration Notes |
|----------------|-----------------|-----------------|
| `src/agent/core.py` | `src/agent/customer_success_agent.py` | Convert to OpenAI Agents SDK Agent class |
| `src/agent/core.py` → `SYSTEM_PROMPT` | `src/agent/prompts.py` | Extract and formalize with constraints |
| `src/agent/knowledge_base.py` | `src/agent/tools.py` → `search_knowledge_base` | Replace keyword search with pgvector |
| `src/agent/escalation.py` | `src/agent/tools.py` → `escalate_to_human` | Add Pydantic input, DB persistence |
| `src/agent/formatter.py` | `src/agent/formatters.py` | Keep logic, add async support |
| `src/agent/customer.py` | `src/database/queries.py` | Replace in-memory with PostgreSQL |
| `src/agent/memory.py` | `src/database/queries.py` | Replace in-memory with PostgreSQL |
| `src/agent/sentiment.py` | `src/agent/tools.py` → `analyze_sentiment` | Keep LLM + fallback, add DB logging |
| `src/agent/mcp_server.py` | `src/agent/tools.py` | Convert `@server.tool` → `@function_tool` |

### Validation Checkpoint 1
- [x] All directories created with `__init__.py` where needed
- [x] Code mapping document reviewed
- [x] No incubation code copied yet (just structure)

---

## Milestone 2: Transform MCP Tools to OpenAI Agents SDK

**Type:** Coding
**Estimated Time:** 2 hours
**Goal:** Convert all 9 MCP tools to `@function_tool` functions with Pydantic schemas.
**PDF Reference:** Pages 13-15 (Step 3)

### Tasks

#### 2.1 Install OpenAI Agents SDK

```bash
uv pip install openai-agents pydantic asyncpg
```

#### 2.2 Define Pydantic Input Models

Create `src/agent/tools.py` with input schemas for each tool:

| Tool | Input Model | Key Fields |
|------|-------------|------------|
| `search_knowledge_base` | `KnowledgeSearchInput` | query: str, max_results: int, category: str? |
| `create_ticket` | `CreateTicketInput` | customer_id: str, issue: str, priority: str, channel: str |
| `get_customer_history` | `CustomerHistoryInput` | customer_id: str |
| `escalate_to_human` | `EscalateInput` | ticket_id: str, reason: str |
| `send_response` | `SendResponseInput` | ticket_id: str, message: str, channel: str |
| `analyze_sentiment` | `SentimentInput` | message: str |
| `get_conversation_context` | `ConversationContextInput` | conversation_id: str |
| `update_ticket_status` | `UpdateTicketInput` | ticket_id: str, status: str |
| `identify_customer` | `IdentifyCustomerInput` | identifier: str, channel: str, name: str? |

#### 2.3 Implement Each Tool with Production Patterns

For each tool, apply these production requirements (PDF page 14-15):

1. **Pydantic BaseModel** for input validation
2. **try/except** with structured logging on failure
3. **asyncpg** database calls instead of in-memory lookups
4. **Detailed docstrings** (the LLM reads these to decide when to call the tool)
5. **Graceful fallback messages** on error (never crash)

#### 2.4 Knowledge Base: Keyword Search → Vector Search (pgvector)

- Generate embeddings for product docs sections
- Store in `knowledge_base` table with `embedding` column (vector type)
- Query: `ORDER BY embedding <=> $1::vector LIMIT $N`
- Fallback: keyword search if embedding generation fails

### Validation Checkpoint 2
- [x] All 9 tools converted to `@function_tool`
- [x] Every tool has Pydantic Annotated + Field validation
- [x] Every tool has error handling with graceful fallbacks
- [x] Every tool has a detailed docstring
- [x] Knowledge search uses keyword fallback (pgvector ready in queries.py)

---

## Milestone 3: Production System Prompt

**Type:** Documentation + Coding
**Estimated Time:** 30 minutes
**Goal:** Formalize the working incubation prompt into a production prompt with explicit constraints.
**PDF Reference:** Pages 15-16 (Step 4)

### Tasks

#### 3.1 Create `src/agent/prompts.py`

Extract from `src/agent/core.py` → `SYSTEM_PROMPT` and harden:

| Section | Content |
|---------|---------|
| Purpose | Handle routine customer support queries across email, WhatsApp, web form |
| Channel Awareness | Adapt style per channel (formal/concise/semi-formal) |
| Required Workflow | 1. create_ticket → 2. get_customer_history → 3. search_knowledge_base → 4. send_response |
| Hard Constraints | NEVER: discuss pricing, promise features, process refunds, share internals, skip send_response |
| Escalation Triggers | Legal keywords, profanity/sentiment<0.3, 2 failed searches, human request |
| Response Standards | Concise, accurate, empathetic, actionable |
| Context Variables | `{{customer_id}}`, `{{conversation_id}}`, `{{channel}}`, `{{ticket_subject}}` |

#### 3.2 Define Agent with OpenAI Agents SDK

```python
from agents import Agent
agent = Agent(
    name="customer-success-fte",
    instructions=CUSTOMER_SUCCESS_SYSTEM_PROMPT,
    tools=[search_knowledge_base, create_ticket, ...],
)
```

### Validation Checkpoint 3
- [x] `prompts.py` contains the full production prompt
- [x] All NEVER/ALWAYS constraints from incubation are preserved
- [x] Channel-specific instructions are included
- [x] Workflow order is explicitly stated
- [x] Agent object is defined with tools wired (`customer_success_agent.py`)

---

## Milestone 4: Database Schema & Persistence

**Type:** Architecture + Coding
**Estimated Time:** 2 hours
**Goal:** Design PostgreSQL schema and implement the database access layer.
**PDF Reference:** Page 22 (Exercise 2.1 preview — schema provided in Specialization but needed here for persistence)

### Tasks

#### 4.1 Create `src/database/schema.sql`

Tables from PDF page 22 + additions:

```sql
-- Core tables
customers              (id, email, phone, name, created_at, metadata)
customer_identifiers   (id, customer_id, identifier_type, identifier_value, verified)
conversations          (id, customer_id, status, channel, created_at, updated_at)
messages               (id, conversation_id, role, content, channel, sentiment_score, created_at)
tickets                (id, conversation_id, customer_id, subject, priority, status, category, created_at)
knowledge_base         (id, title, content, category, embedding vector(768), created_at)
```

#### 4.2 Create `src/database/queries.py`

Async database access functions using `asyncpg`:

| Function | Replaces (Incubation) |
|----------|-----------------------|
| `identify_customer(email, phone, name, channel)` | `CustomerStore.identify()` |
| `get_or_create_conversation(customer_id, channel)` | `ConversationStore.get_or_create_conversation()` |
| `add_message(conversation_id, role, content, channel, sentiment)` | `ConversationStore.add_message()` |
| `search_knowledge_base(embedding, category, limit)` | `KnowledgeBase.search()` |
| `create_ticket(conversation_id, customer_id, subject, priority, channel)` | In-memory dict |
| `update_ticket_status(ticket_id, status)` | In-memory dict |
| `get_customer_history(customer_id)` | `CustomerStore` + `ConversationStore` |

#### 4.3 Create `docker-compose.yml` for Local Development

Services:
- `postgres` (with pgvector extension)
- `kafka` (KRaft mode, no Zookeeper)
- `api` (FastAPI)
- `worker` (Kafka consumer)

### Validation Checkpoint 4
- [x] `schema.sql` creates all tables without errors (executed on Neon)
- [x] `queries.py` has async functions for all CRUD operations
- [x] `docker-compose.yml` defines PostgreSQL + Kafka services
- [x] Tables created and verified on Neon PostgreSQL

---

## Milestone 5: Transition Test Suite

**Type:** Testing
**Estimated Time:** 1 hour
**Goal:** Verify agent behavior matches incubation discoveries before building infrastructure.
**PDF Reference:** Pages 16-18 (Step 5)

### Tasks

#### 5.1 Create `src/tests/test_transition.py`

Test classes from PDF page 16-18:

**TestTransitionFromIncubation** (edge cases from incubation):
| Test | What It Validates |
|------|-------------------|
| `test_edge_case_empty_message` | Empty messages prompt for clarification |
| `test_edge_case_pricing_escalation` | Pricing questions always escalate |
| `test_edge_case_angry_customer` | Angry customers get empathy or escalation |
| `test_channel_response_length_email` | Email has greeting + signature |
| `test_channel_response_length_whatsapp` | WhatsApp responses are concise (<500 chars) |
| `test_tool_execution_order` | create_ticket is first, send_response is last |

**TestToolMigration** (tools work same as MCP versions):
| Test | What It Validates |
|------|-------------------|
| `test_knowledge_search_returns_results` | KB search returns relevant results |
| `test_knowledge_search_handles_no_results` | No results → helpful message, no crash |
| `test_create_ticket_validates_input` | Invalid priority/channel rejected |
| `test_identify_customer_cross_channel` | Phone→email mapping works |
| `test_escalation_keywords_detected` | Legal/refund/pricing keywords trigger escalation |

#### 5.2 Run Tests Against Production Tools

```bash
pytest src/tests/test_transition.py -v
```

### Validation Checkpoint 5
- [x] All transition tests written (23 tests in 2 test classes)
- [x] All transition tests passing (23/23)
- [x] Edge cases from incubation are covered (11 tests)
- [x] Tool migration tests confirm parity with MCP versions (12 tests)

---

## Milestone 6: Transition Validation & Checklist

**Type:** Validation
**Estimated Time:** 30 minutes
**Goal:** Confirm all transition criteria are met before proceeding to Specialization.
**PDF Reference:** Pages 18-20 (Step 6, Transition Complete Criteria)

### Tasks

#### 6.1 Complete Transition Checklist (PDF page 19)

**Pre-Transition (from Incubation):**
- [x] Working prototype that handles basic queries
- [x] Documented edge cases (87 cases)
- [x] Working system prompt
- [x] MCP tools defined and tested (9 tools)
- [x] Channel-specific response patterns identified
- [x] Escalation rules finalized
- [x] Performance baseline measured

**Transition Steps:**
- [x] Created production folder structure
- [x] Extracted prompts to `prompts.py`
- [x] Converted MCP tools to `@function_tool` (9 tools in `src/agent/tools.py`)
- [x] Added Pydantic input validation to all tools (Annotated + Field)
- [x] Added error handling to all tools (try/except with JSON error returns)
- [x] Created transition test suite (23 tests in `src/tests/test_transition.py`)
- [x] All transition tests passing (23/23)

**Ready for Production Build:**
- [x] Database schema designed (`src/database/schema.sql` — 6 tables on Neon)
- [x] Kafka topics defined (`docker-compose.yml` — 4 topics)
- [x] Channel handlers outlined (`src/channels/` — placeholder files)
- [x] Kubernetes resource requirements estimated (scaling strategy in this doc)
- [x] API endpoints listed (FastAPI in `src/api/`)

#### 6.2 Transition Complete Criteria (PDF page 20)

All 6 must be true:
1. [x] All transition tests pass (23/23 — pytest src/tests/test_transition.py)
2. [x] Prompts are extracted and documented (`src/agent/prompts.py`)
3. [x] Tools have proper input validation (Pydantic Annotated + Field on all params)
4. [x] Error handling exists for all tools (try/except in every DB-touching tool)
5. [x] Edge cases are documented with test cases (`specs/edge-cases.md` + 23 tests)
6. [x] Production folder structure is created (`src/` with all subdirectories)

### Validation Checkpoint 6
- [x] All checkboxes above are checked
- [x] No TODO items remain in production code
- [x] Ready to proceed to Specialization Phase

---

## Scaling Strategy

### Horizontal Scaling

| Component | Scaling Trigger | Min Pods | Max Pods |
|-----------|----------------|----------|----------|
| API (FastAPI) | CPU > 70% or request queue > 100 | 2 | 10 |
| Agent Worker | Kafka consumer lag > 1000 messages | 2 | N (auto) |
| Metrics Collector | Fixed | 1 | 1 |
| PostgreSQL | N/A (vertical or read replicas) | 1 | 1 |
| Kafka | Partition count | 3 brokers | 3 brokers |

### Kafka Partitioning Strategy

- `incoming-messages`: 6 partitions (2 per channel), keyed by `customer_id` for ordering
- `outgoing-responses`: 3 partitions (1 per channel), keyed by `channel`
- `escalation-events`: 1 partition (low volume, ordering matters)
- `agent-metrics`: 3 partitions (best effort, no ordering needed)

### Database Connection Pooling

- Use `asyncpg` connection pool: min=5, max=20 per worker
- Read replicas for `get_customer_history` and `search_knowledge_base` (read-heavy)
- Write to primary for `create_ticket`, `add_message`, `update_ticket_status`

---

## Risks & Mitigation

| # | Risk | Impact | Likelihood | Mitigation |
|---|------|--------|------------|------------|
| 1 | **LLM rate limits** (Gemini free tier: 20 req/day) | Agent can't generate responses | High | Keyword fallback for sentiment, template responses for common questions, consider paid tier or OpenAI |
| 2 | **OpenAI Agents SDK learning curve** | Slow tool migration | Medium | Start with 2-3 tools, iterate; PDF provides code examples |
| 3 | **pgvector setup complexity** | KB search not working | Medium | Fall back to keyword search (LIKE/tsvector) if pgvector unavailable |
| 4 | **Kafka configuration errors** | Messages lost or duplicated | Medium | Use `docker-compose` for local dev; test consumer groups before K8s |
| 5 | **Cross-channel identity merge bugs** | Customer gets wrong history | Medium | Extensive test coverage; use DB transactions for identity merges |
| 6 | **Docker/K8s unfamiliarity** | Deployment delays | Medium | Use `docker-compose` first; K8s can be deferred to Specialization |
| 7 | **Time pressure** (3 hours for Transition per PDF) | Incomplete transition | High | Prioritize: folder structure → tools → tests → DB schema; skip K8s if needed |
| 8 | **SDK version mismatch** | Code doesn't run | Low | Pin versions in `requirements.txt`, test immediately after install |

### Priority Order (if time-constrained)

If the 3-hour window is tight, complete in this order:

1. **Must-have:** Folder structure + prompts extraction + tool conversion (Milestones 0-3)
2. **Should-have:** Database schema + transition tests (Milestones 4-5)
3. **Nice-to-have:** Full Kafka setup + K8s manifests (defer to Specialization)

---

## Success Criteria

| Criteria | Measurement | Target |
|----------|-------------|--------|
| All transition tests pass | `pytest` exit code | 0 (all pass) |
| Tools migrated to `@function_tool` | Count of converted tools | 9/9 |
| Pydantic input validation on all tools | Manual review | 9/9 tools validated |
| Error handling on all tools | Manual review | No unhandled exceptions |
| Production prompt formalized | `prompts.py` exists with all constraints | All NEVER/ALWAYS rules present |
| Database schema ready | `psql -f schema.sql` succeeds | All tables created |
| Folder structure matches PDF spec | `tree src/` output | Matches page 12-13 |
| Edge cases covered in tests | Test count | 10+ tests minimum |
| Code mapping documented | Mapping table complete | All 9 incubation files mapped |

---

## Execution Order Summary

```
Milestone 0: Extract discoveries → specs/transition-checklist.md
     ↓
Milestone 1: Create src/ folder structure + code mapping
     ↓
Milestone 2: Convert 9 MCP tools → @function_tool with Pydantic
     ↓
Milestone 3: Formalize system prompt → src/agent/prompts.py
     ↓
Milestone 4: PostgreSQL schema + database access layer
     ↓
Milestone 5: Transition test suite (edge cases + tool parity)
     ↓
Milestone 6: Validate checklist → Ready for Specialization
```

---

## Appendix: Key PDF References

| Topic | PDF Page |
|-------|----------|
| Transition overview | 9 |
| What changes (General → Custom) | 10 |
| Step 1: Extract discoveries | 10-11 |
| Step 2: Production folder structure | 12-13 |
| Step 3: MCP → OpenAI Agents SDK tools | 13-15 |
| Step 4: Production system prompt | 15-16 |
| Step 5: Transition test suite | 16-18 |
| Step 6: Transition checklist | 18-19 |
| Transition complete criteria | 19-20 |
| Production architecture diagram | 20-21 |
| Database schema (Specialization preview) | 22 |
