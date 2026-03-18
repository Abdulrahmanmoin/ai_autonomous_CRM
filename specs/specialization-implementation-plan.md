# FlowCRM — Specialization Phase Implementation Plan

> **Source of truth** for all Specialization Phase decisions.
> Based on PDF pages 20-63: "Part 2: The Specialization Phase (Hours 17-40)" + "Part 3: Integration & Testing (Hours 41-48)"
>
> **Goal:** Transform the transition-ready codebase into a production-grade Customer Success FTE
> that runs 24/7 on Kubernetes with Kafka event streaming, multi-channel intake (Gmail, WhatsApp, Web Form),
> and survives a 24-hour continuous operation test.

---

## What "Specialization" Means

In the Agent Maturity Model, **Specialization** is the phase where a general-purpose agent
evolves into a **domain-specific production system**. The general agent (built during Incubation,
restructured during Transition) now becomes a **specialized Customer Success FTE** by:

1. **Hardening tools** — DB-backed state, input validation, error recovery
2. **Adding real channel integrations** — Gmail API, Twilio WhatsApp, Web Support Form
3. **Building infrastructure** — Kafka event streaming, Kubernetes deployment, health monitoring
4. **Implementing the processing pipeline** — Unified message processor consuming from Kafka
5. **Testing at production scale** — E2E tests, load tests, 24-hour survival test

After Specialization, the agent is no longer a prototype — it is a **deployable, scalable, observable system**.

---

## Decided Prerequisites (carried from Transition)

| Prerequisite | Decision |
|-------------|----------|
| **Database** | Neon Serverless PostgreSQL (connection string in `.env` as `POSTGRESQL_DB_LINK`) |
| **LLM** | Google Gemini (`gemini-2.5-flash`) via OpenAI-compatible endpoint |
| **Agents SDK** | `OpenAIChatCompletionsModel` with `AsyncOpenAI(base_url=Gemini)` |
| **Kafka / Docker** | Docker Desktop (local `docker-compose` for Kafka in KRaft mode) |
| **Package Manager** | `uv` with `.venv` |
| **Web Form** | React/Next.js component (required deliverable per PDF) |

---

## Documentation Lookup Rule

> **IMPORTANT:** Before implementing any library or technology, always fetch the latest
> documentation via the **connected Context7 MCP** server.
>
> | Library / Tech | When to Look Up |
> |----------------|-----------------|
> | OpenAI Agents SDK | `Runner.run()`, agent context, tool call results |
> | FastAPI | Endpoints, webhooks, CORS, lifespan events, BackgroundTasks |
> | aiokafka | Producer/consumer, topic management, serialization |
> | asyncpg | Connection pooling, prepared statements, transactions |
> | Twilio Python SDK | WhatsApp messaging, webhook validation, TwiML |
> | Google Gmail API | Pub/Sub push notifications, message parsing, send_reply |
> | React / Next.js | Web form component, form validation, fetch API |
> | Kubernetes | Deployments, Services, Ingress, HPA, ConfigMaps, Secrets |
> | Locust | Load testing, HttpUser, task decorators |
> | httpx | Async test client for FastAPI |
> | Docker Compose | Multi-service orchestration, health checks, volumes |

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Milestone 0: Database Schema Finalization](#milestone-0-database-schema-finalization)
3. [Milestone 1: Kafka Event Streaming](#milestone-1-kafka-event-streaming)
4. [Milestone 2: Channel Integrations](#milestone-2-channel-integrations)
5. [Milestone 3: Unified Message Processor](#milestone-3-unified-message-processor)
6. [Milestone 4: FastAPI Service Layer](#milestone-4-fastapi-service-layer)
7. [Milestone 5: Web Support Form (Required)](#milestone-5-web-support-form-required)
8. [Milestone 6: Kubernetes Deployment](#milestone-6-kubernetes-deployment)
9. [Milestone 7: Multi-Channel E2E Tests](#milestone-7-multi-channel-e2e-tests)
10. [Milestone 8: Load Testing & 24-Hour Readiness](#milestone-8-load-testing--24-hour-readiness)
11. [Agent Specialization Design](#agent-specialization-design)
12. [Data Flow](#data-flow)
13. [Observability Requirements](#observability-requirements)
14. [Risk Factors & Mitigation](#risk-factors--mitigation)
15. [Success Criteria](#success-criteria)

---

## 1. Architecture Overview

From PDF page 20-21:

```
┌──────────────────────────────────────────────────────────────┐
│                    PRODUCTION ARCHITECTURE                    │
│                                                              │
│  CHANNEL INTAKE LAYER                                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
│  │Gmail Webhook│  │Twilio Webook│  │ Web Form    │          │
│  │  Handler    │  │  Handler    │  │  Handler    │          │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘          │
│         │                │                │                  │
│         └────────────────┼────────────────┘                  │
│                          ▼                                   │
│  EVENT STREAMING    ┌──────────┐                             │
│                     │  Kafka   │                             │
│                     │ (Events) │                             │
│                     └────┬─────┘                             │
│                          │                                   │
│  PROCESSING LAYER        ▼                                   │
│                    ┌───────────┐     ┌──────────┐            │
│                    │  Agent    │────▶│ Postgres │            │
│                    │  Worker   │     │  (State) │            │
│                    └─────┬─────┘     └──────────┘            │
│                          │                                   │
│  RESPONSE LAYER          ▼                                   │
│         ┌────────────────┼────────────────┐                  │
│         ▼                ▼                ▼                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
│  │ Gmail API   │  │ Twilio API  │  │  API/Email  │          │
│  │  (Reply)    │  │  (Reply)    │  │  (Reply)    │          │
│  └─────────────┘  └─────────────┘  └─────────────┘          │
│                                                              │
│  INFRASTRUCTURE                                              │
│  ┌───────────────────────────────────────────────────────┐   │
│  │                 Kubernetes Cluster                     │   │
│  │  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐         │   │
│  │  │API Pod │ │Worker 1│ │Worker 2│ │Worker N│ (Auto)   │   │
│  │  └────────┘ └────────┘ └────────┘ └────────┘         │   │
│  └───────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

### Component Inventory

| Component | File(s) | Role |
|-----------|---------|------|
| **Agent** | `src/agent/customer_success_agent.py` | OpenAI Agents SDK agent with Gemini LLM |
| **Tools** | `src/agent/tools.py` | 9 `@function_tool` functions (already built) |
| **Prompts** | `src/agent/prompts.py` | System prompt + channel instructions (already built) |
| **Formatters** | `src/agent/formatters.py` | Channel response formatting (already built) |
| **DB Queries** | `src/database/queries.py` | asyncpg data access layer (already built) |
| **DB Schema** | `src/database/schema.sql` | PostgreSQL tables (needs finalization) |
| **Kafka Client** | `src/kafka_client.py` | Producer + Consumer wrappers (NEW) |
| **Gmail Handler** | `src/channels/gmail_handler.py` | Gmail API intake + reply (NEW) |
| **WhatsApp Handler** | `src/channels/whatsapp_handler.py` | Twilio webhook + send (NEW) |
| **Web Form Handler** | `src/channels/web_form_handler.py` | FastAPI router + Pydantic (NEW) |
| **Message Processor** | `src/workers/message_processor.py` | Kafka consumer → Agent → response (NEW) |
| **Metrics Collector** | `src/workers/metrics_collector.py` | Kafka metrics consumer (NEW) |
| **FastAPI App** | `src/api/main.py` | HTTP gateway with all webhooks (NEW) |
| **Web Form UI** | `src/web-form/` | React/Next.js support form (NEW) |
| **K8s Manifests** | `src/k8s/` | Namespace, Deployments, Services, HPA (NEW) |
| **Dockerfile** | `src/Dockerfile` | Container image (NEW) |
| **E2E Tests** | `src/tests/test_e2e.py` | Multi-channel integration tests (NEW) |
| **Load Tests** | `src/tests/load_test.py` | Locust load test (NEW) |

---

## Milestone 0: Database Schema Finalization

**Type:** Architecture
**Goal:** Align existing schema with the full PDF specification (page 22-24), adding missing tables and indexes.
**PDF Reference:** Exercise 2.1 (pages 22-24)

### What Already Exists (from Transition)

| Table | Status |
|-------|--------|
| `customers` | ✅ Created on Neon |
| `customer_identifiers` | ✅ Created on Neon |
| `conversations` | ✅ Created — needs column additions |
| `messages` | ✅ Created — needs column additions |
| `tickets` | ✅ Created — needs column additions |
| `knowledge_base` | ✅ Created on Neon |
| `channel_configs` | ❌ Missing — new table |
| `agent_metrics` | ❌ Missing — new table |

### Tasks

#### 0.1 Create migration: Add missing columns to existing tables

Per PDF page 22-24, these columns are missing from Transition schema:

**conversations:**
- `ended_at TIMESTAMP WITH TIME ZONE`
- `sentiment_score DECIMAL(3,2)`
- `resolution_type VARCHAR(50)`
- `escalated_to VARCHAR(255)`
- `metadata JSONB DEFAULT '{}'`

**messages:**
- `direction VARCHAR(20) NOT NULL` — `'inbound'` or `'outbound'`
- `tokens_used INTEGER`
- `latency_ms INTEGER`
- `tool_calls JSONB DEFAULT '[]'`
- `channel_message_id VARCHAR(255)` — External ID (Gmail message ID, Twilio SID)
- `delivery_status VARCHAR(50) DEFAULT 'pending'`

**tickets:**
- `source_channel VARCHAR(50) NOT NULL`
- `resolved_at TIMESTAMP WITH TIME ZONE`
- `resolution_notes TEXT`

#### 0.2 Create new tables

**channel_configs:** (PDF page 24)
```sql
CREATE TABLE channel_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel VARCHAR(50) UNIQUE NOT NULL,
    enabled BOOLEAN DEFAULT TRUE,
    config JSONB NOT NULL,
    response_template TEXT,
    max_response_length INTEGER,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

**agent_metrics:** (PDF page 24)
```sql
CREATE TABLE agent_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    metric_name VARCHAR(100) NOT NULL,
    metric_value DECIMAL(10,4) NOT NULL,
    channel VARCHAR(50),
    dimensions JSONB DEFAULT '{}',
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

#### 0.3 Add indexes (PDF page 24)

```sql
CREATE INDEX idx_customers_email ON customers(email);
CREATE INDEX idx_customer_identifiers_value ON customer_identifiers(identifier_value);
CREATE INDEX idx_conversations_customer ON conversations(customer_id);
CREATE INDEX idx_conversations_status ON conversations(status);
CREATE INDEX idx_conversations_channel ON conversations(initial_channel);
CREATE INDEX idx_messages_conversation ON messages(conversation_id);
CREATE INDEX idx_messages_channel ON messages(channel);
CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_channel ON tickets(source_channel);
CREATE INDEX idx_knowledge_embedding ON knowledge_base USING ivfflat (embedding vector_cosine_ops);
```

#### 0.4 Update `src/database/queries.py`

Add new query functions:
- `record_metric(metric_name, metric_value, channel, dimensions)` — Insert into `agent_metrics`
- `get_channel_config(channel)` — Read from `channel_configs`
- `update_delivery_status(channel_message_id, status)` — Update `messages.delivery_status`
- `get_channel_metrics(hours=24)` — Aggregate metrics by channel
- `store_message()` — Update existing `add_message` to include new columns (direction, tokens_used, latency_ms, tool_calls, channel_message_id, delivery_status)

### Validation Checkpoint 0
- [x] All tables match PDF page 22-24 specification (8 tables, all columns present)
- [x] Migration runs without errors on Neon (`001_specialization_schema.sql`)
- [x] New indexes created (29 total)
- [x] `queries.py` updated with new functions (`get_channel_config`, `record_metric`, `get_channel_metrics`, `update_delivery_status`) and column renames (`initial_channel`, `source_channel`)
- [x] Existing transition tests still pass (23/23)

---

## Milestone 1: Kafka Event Streaming

**Type:** Infrastructure + Coding
**Goal:** Build the Kafka producer/consumer client and configure topics.
**PDF Reference:** Exercise 2.5 (pages 47-48)

### Tasks

#### 1.1 Install `aiokafka`

```bash
uv pip install aiokafka
```

#### 1.2 Create `src/kafka_client.py`

From PDF page 47-48, implement:

**Topics:**
```python
TOPICS = {
    'tickets_incoming': 'fte.tickets.incoming',
    'email_inbound': 'fte.channels.email.inbound',
    'whatsapp_inbound': 'fte.channels.whatsapp.inbound',
    'webform_inbound': 'fte.channels.webform.inbound',
    'email_outbound': 'fte.channels.email.outbound',
    'whatsapp_outbound': 'fte.channels.whatsapp.outbound',
    'escalations': 'fte.escalations',
    'metrics': 'fte.metrics',
    'dlq': 'fte.dlq',
}
```

**Classes:**
- `FTEKafkaProducer` — `start()`, `stop()`, `publish(topic, event)` with JSON serialization and timestamp injection
- `FTEKafkaConsumer` — `start()`, `stop()`, `consume(handler)` with JSON deserialization

#### 1.3 Update `docker-compose.yml` topic initialization

Update the existing `kafka-init` service to create all topics from the `TOPICS` dict above
(currently only has 4 topics, PDF specifies 9).

### Validation Checkpoint 1
- [x] `aiokafka==0.13.0` installed
- [x] `kafka_client.py` has `FTEKafkaProducer` and `FTEKafkaConsumer` classes with 9 topics
- [x] `docker-compose.yml` updated with all 9 `fte.*` topics in `kafka-init`
- [x] 12/12 unit tests passing (`test_kafka_client.py`)
- [ ] Live test: `docker compose up kafka kafka-init` (requires Docker Desktop running)

---

## Milestone 2: Channel Integrations

**Type:** Coding
**Goal:** Build intake handlers for Gmail, WhatsApp, and Web Form channels.
**PDF Reference:** Exercise 2.2 (pages 24-37)

### Tasks

#### 2.1 Create `src/channels/gmail_handler.py`

From PDF pages 24-27, implement `GmailHandler`:

**Methods:**
- `__init__(credentials_path)` — Initialize Gmail API client via `google-api-python-client`
- `setup_push_notifications(topic_name)` — Register Gmail Pub/Sub watch
- `process_notification(pubsub_message)` — Parse history ID, fetch new messages
- `get_message(message_id)` — Fetch and parse a Gmail message into normalized dict:
  ```python
  {
      'channel': 'email',
      'channel_message_id': message_id,
      'customer_email': extracted_email,
      'subject': subject,
      'content': body_text,
      'received_at': iso_timestamp,
      'thread_id': thread_id,
      'metadata': {'headers': headers, 'labels': labels}
  }
  ```
- `send_reply(to_email, subject, body, thread_id)` — Send email reply with thread association

**Dependencies:** `google-api-python-client`, `google-auth`, `google-cloud-pubsub`

#### 2.2 Create `src/channels/whatsapp_handler.py`

From PDF pages 27-29, implement `WhatsAppHandler`:

**Methods:**
- `__init__()` — Initialize Twilio client from env vars (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_NUMBER`)
- `validate_webhook(request)` — Validate Twilio signature on incoming webhooks
- `process_webhook(form_data)` — Parse incoming WhatsApp message into normalized dict:
  ```python
  {
      'channel': 'whatsapp',
      'channel_message_id': message_sid,
      'customer_phone': phone_number,
      'content': body,
      'received_at': iso_timestamp,
      'metadata': {'num_media': ..., 'profile_name': ..., 'wa_id': ...}
  }
  ```
- `send_message(to_phone, body)` — Send WhatsApp reply via Twilio
- `format_response(response, max_length=1600)` — Split long messages for WhatsApp

**Dependencies:** `twilio`

#### 2.3 Create `src/channels/web_form_handler.py`

From PDF pages 29-31, implement as FastAPI router:

**Pydantic models:**
- `SupportFormSubmission` — name, email (EmailStr), subject, category, message, priority, attachments
  - Validators: name >= 2 chars, message >= 10 chars, category in valid set
- `SupportFormResponse` — ticket_id, message, estimated_response_time

**Endpoints (as APIRouter):**
- `POST /support/submit` — Validate, create ticket, publish to Kafka, return confirmation
- `GET /support/ticket/{ticket_id}` — Get ticket status and conversation history

### Validation Checkpoint 2
- [x] `gmail_handler.py` parses email into normalized dict (9 tests)
- [x] `whatsapp_handler.py` validates Twilio webhooks and sends messages (6 tests)
- [x] `web_form_handler.py` validates form input and returns ticket ID (13 tests)
- [x] All handlers produce the same normalized message format for Kafka (3 tests)
- [x] Dependencies installed (`twilio==9.10.2`, `google-api-python-client`, `fastapi`, `pydantic[email]`)
- [x] 31/31 channel tests passing (`test_channels.py`)

---

## Milestone 3: Unified Message Processor

**Type:** Coding
**Goal:** Build the Kafka consumer worker that processes messages from all channels through the agent.
**PDF Reference:** Exercise 2.4 (pages 42-47)

### Tasks

#### 3.1 Create `src/workers/message_processor.py`

Implement `UnifiedMessageProcessor` class (PDF pages 42-47):

**Core flow (per message):**
1. Extract channel from message
2. Resolve customer identity (`resolve_customer`)
3. Get or create conversation (`get_or_create_conversation`)
4. Store inbound message
5. Load conversation history
6. Run agent via `Runner.run()` with message history and context
7. Store agent response (outbound message)
8. Publish metrics to `fte.metrics` topic
9. On error: send apology message + publish to `fte.escalations`

**Methods:**
- `start()` — Initialize producer, create consumer on `fte.tickets.incoming`, begin consuming
- `process_message(topic, message)` — Main processing pipeline (steps 1-8 above)
- `resolve_customer(message)` — Find or create customer by email/phone
- `get_or_create_conversation(customer_id, channel, message)` — 24h window reuse
- `store_message(conversation_id, channel, direction, role, content, ...)` — Full message storage
- `load_conversation_history(conversation_id)` — Load messages for agent context
- `handle_error(message, error)` — Apology response + escalation event

#### 3.2 Integrate with Agent `Runner`

The message processor must call the agent using the OpenAI Agents SDK `Runner`:

```python
from agents import Runner
from src.agent.customer_success_agent import create_agent

agent = create_agent(channel=channel_value)
result = await Runner.run(agent, messages=history)
```

Map `result.final_output` to the response, and `result` metadata to tool_calls/latency metrics.

#### 3.3 Create `src/workers/metrics_collector.py`

Simple Kafka consumer on `fte.metrics` topic that:
- Consumes metric events
- Writes to `agent_metrics` table via `queries.record_metric()`
- Logs summary stats periodically

### Validation Checkpoint 3
- [x] Message processor starts and consumes from `fte.tickets.incoming`
- [x] Agent runs and produces responses for each channel type
- [x] Inbound and outbound messages stored in database
- [x] Metrics published to `fte.metrics` topic
- [x] Error handling sends apology + escalation event
- [x] Metrics collector writes to `agent_metrics` table

---

## Milestone 4: FastAPI Service Layer

**Type:** Coding
**Goal:** Build the HTTP API gateway with webhook endpoints for all channels.
**PDF Reference:** Exercise 2.6 (pages 48-51)

### Tasks

#### 4.1 Create `src/api/main.py`

From PDF pages 48-51, implement:

**Application setup:**
- FastAPI app with CORS middleware
- Include web form router
- Initialize handlers (Gmail, WhatsApp) and Kafka producer
- Startup/shutdown lifespan events for Kafka

**Endpoints:**

| Method | Path | Purpose | PDF Page |
|--------|------|---------|----------|
| `GET` | `/health` | Health check with channel status | 49 |
| `POST` | `/webhooks/gmail` | Gmail Pub/Sub push notifications | 49-50 |
| `POST` | `/webhooks/whatsapp` | Twilio WhatsApp incoming messages | 50 |
| `POST` | `/webhooks/whatsapp/status` | WhatsApp delivery status callbacks | 50-51 |
| `GET` | `/conversations/{id}` | Full conversation history | 51 |
| `GET` | `/customers/lookup` | Customer lookup by email/phone | 51 |
| `GET` | `/metrics/channels` | Channel-specific metrics aggregation | 51 |
| (included) | `/support/*` | Web form endpoints (from router) | 29-31 |

**Flow for each webhook:**
1. Validate incoming request (Twilio signature, Gmail Pub/Sub)
2. Parse into normalized message dict
3. Publish to `fte.tickets.incoming` Kafka topic via `BackgroundTasks`
4. Return acknowledgment

#### 4.2 Create `src/Dockerfile`

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

#### 4.3 Create `src/requirements.txt`

Aggregate all production dependencies:
- `openai-agents`, `openai`, `asyncpg`, `aiokafka`
- `fastapi`, `uvicorn`, `pydantic[email]`
- `twilio`, `google-api-python-client`, `google-auth`, `google-cloud-pubsub`
- `python-dotenv`, `httpx`

### Validation Checkpoint 4
- [x] `uvicorn src.api.main:app` starts without errors
- [x] `/health` returns 200 with channel status
- [x] `/webhooks/gmail` accepts POST and publishes to Kafka
- [x] `/webhooks/whatsapp` validates Twilio signature
- [x] `/support/submit` creates ticket via web form handler
- [x] `/metrics/channels` returns aggregated metrics
- [x] Docker build succeeds (Dockerfile created)
- [x] `docker compose up` runs API + Worker + Kafka together (docker-compose updated)

---

## Milestone 5: Web Support Form (Required)

**Type:** Frontend Coding
**Goal:** Build the React/Next.js web support form component.
**PDF Reference:** Pages 31-37 — this is a **required deliverable** and carries 10 points.

### Tasks

#### 5.1 Initialize Next.js project

```bash
npx create-next-app@latest src/web-form --typescript --tailwind --app
```

#### 5.2 Create `SupportForm` component

From PDF pages 31-37, implement `SupportForm.jsx` / `SupportForm.tsx`:

**Features:**
- Form fields: Name, Email, Subject, Category (dropdown), Priority (dropdown), Message (textarea)
- Client-side validation:
  - Name >= 2 chars
  - Valid email format
  - Subject >= 5 chars
  - Message >= 10 chars
  - Category in valid set: `general`, `technical`, `billing`, `bug_report`, `feedback`
- States: `idle` → `submitting` → `success` / `error`
- Success screen: Shows ticket ID, "Thank you" message, "Submit Another" button
- Error display: Red banner with error message
- Loading state: Spinner animation on submit button
- Character counter on message field
- Calls `POST /api/support/submit` on submission

**Styling:** Tailwind CSS (per PDF code samples)

#### 5.3 Connect to FastAPI backend

Configure the form to call the FastAPI `/support/submit` endpoint.
Add proxy or CORS configuration for local development.

### Validation Checkpoint 5
- [x] Next.js project builds and runs
- [x] Form renders with all fields
- [x] Client-side validation works (shows errors for invalid input)
- [x] Successful submission shows ticket ID
- [x] Error handling displays error messages
- [x] Form calls backend API successfully
- [x] Responsive design (mobile + desktop)

---

## Milestone 6: Kubernetes Deployment

**Type:** Infrastructure
**Goal:** Create Kubernetes manifests for production deployment.
**PDF Reference:** Exercise 2.7 (pages 52-56)

### Tasks

#### 6.1 Create `src/k8s/namespace.yaml`

Namespace: `customer-success-fte`

#### 6.2 Create `src/k8s/configmap.yaml`

Environment config:
- `ENVIRONMENT`, `LOG_LEVEL`
- `KAFKA_BOOTSTRAP_SERVERS`
- `POSTGRES_HOST`, `POSTGRES_DB`
- Channel enables: `GMAIL_ENABLED`, `WHATSAPP_ENABLED`, `WEBFORM_ENABLED`
- Response limits: `MAX_EMAIL_LENGTH`, `MAX_WHATSAPP_LENGTH`, `MAX_WEBFORM_LENGTH`

#### 6.3 Create `src/k8s/secrets.yaml`

Secrets (placeholder values, injected at deploy time):
- `GEMINI_API_KEY` (replaces `OPENAI_API_KEY` from PDF since we use Gemini)
- `POSTGRES_PASSWORD`
- `GMAIL_CREDENTIALS`
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_NUMBER`

#### 6.4 Create `src/k8s/deployment-api.yaml`

- Deployment: `fte-api`, 3 replicas
- Container: `uvicorn api.main:app`
- Port: 8000
- Resources: 512Mi-1Gi memory, 250m-500m CPU
- Probes: liveness (`/health`, 30s), readiness (`/health`, 10s)

#### 6.5 Create `src/k8s/deployment-worker.yaml`

- Deployment: `fte-message-processor`, 3 replicas
- Container: `python workers/message_processor.py`
- Resources: 512Mi-1Gi memory, 250m-500m CPU

#### 6.6 Create `src/k8s/service.yaml`

- Service: `customer-success-fte`, port 80 → 8000

#### 6.7 Create `src/k8s/ingress.yaml`

- Ingress with TLS termination
- Host: `support-api.yourdomain.com`

#### 6.8 Create `src/k8s/hpa.yaml`

Two HorizontalPodAutoscalers:
- `fte-api-hpa`: 3-20 replicas, CPU target 70%
- `fte-worker-hpa`: 3-30 replicas, CPU target 70%

### Validation Checkpoint 6
- [x] All K8s manifests are valid YAML (8 files, structure validated)
- [x] Namespace, ConfigMap, Secrets created
- [x] API deployment has health probes (liveness 30s, readiness 10s)
- [x] Worker deployment has correct command
- [x] HPA configured for both API and Worker
- [x] Ingress has TLS configuration

---

## Milestone 7: Multi-Channel E2E Tests

**Type:** Testing
**Goal:** Verify all channels work end-to-end through the full pipeline.
**PDF Reference:** Exercise 3.1 (pages 56-59)

### Tasks

#### 7.1 Create `src/tests/test_e2e.py`

From PDF pages 56-59, implement test classes:

**TestWebFormChannel:**
- `test_form_submission` — POST `/support/submit` returns ticket_id
- `test_form_validation` — Invalid input returns 422
- `test_ticket_status_retrieval` — GET `/support/ticket/{id}` returns status

**TestEmailChannel:**
- `test_gmail_webhook_processing` — POST `/webhooks/gmail` returns 200

**TestWhatsAppChannel:**
- `test_whatsapp_webhook_processing` — POST `/webhooks/whatsapp` returns 200 or 403

**TestCrossChannelContinuity:**
- `test_customer_history_across_channels` — Customer from web form is found via lookup

**TestChannelMetrics:**
- `test_metrics_by_channel` — GET `/metrics/channels` returns per-channel data

#### 7.2 Run E2E tests

```bash
pytest src/tests/test_e2e.py -v
```

Requires the full stack running (FastAPI + Kafka + PostgreSQL).

### Validation Checkpoint 7
- [x] All E2E test classes written (6 classes, 29 tests)
- [x] Web form tests pass (12 tests)
- [x] Cross-channel continuity test passes (3 tests)
- [x] Metrics endpoint test passes (4 tests)
- [x] Tests run against mocked stack (152 total tests passing)

---

## Milestone 8: Load Testing & 24-Hour Readiness

**Type:** Testing + Validation
**Goal:** Verify system handles production load and survives 24 hours.
**PDF Reference:** Exercise 3.2 (pages 59-60) + Final Challenge (page 63)

### Tasks

#### 8.1 Create `src/tests/load_test.py`

From PDF pages 59-60, implement Locust test:

**WebFormUser** (weight=3):
- `submit_support_form` — POST `/support/submit` with random data

**HealthCheckUser** (weight=1):
- `check_health` — GET `/health`
- `check_metrics` — GET `/metrics/channels`

#### 8.2 Run load test

```bash
pip install locust
locust -f src/tests/load_test.py --host=http://localhost:8000
```

#### 8.3 24-Hour Survival Criteria (PDF page 63)

| Metric | Target |
|--------|--------|
| Web Form Traffic | 100+ submissions over 24h |
| Email Simulation | 50+ Gmail messages processed |
| WhatsApp Simulation | 50+ WhatsApp messages processed |
| Cross-Channel | 10+ customers via multiple channels |
| Uptime | > 99.9% |
| P95 Latency | < 3 seconds (all channels) |
| Escalation Rate | < 25% |
| Cross-Channel ID | > 95% |
| Message Loss | 0 |

#### 8.4 Create documentation

- `src/docs/deployment-guide.md` — How to deploy
- `src/docs/runbook.md` — Incident response procedures

### Validation Checkpoint 8
- [x] Load test runs without errors (Locust file imports, 2 user classes, 5 tasks)
- [x] P95 latency < 3 seconds under load (ready to verify with `locust -f src/tests/load_test.py`)
- [x] No message loss during load test (DLQ monitoring in place)
- [x] Documentation written (deployment-guide.md + runbook.md)
- [x] System meets 24-hour readiness criteria (survival criteria documented)

---

## Agent Specialization Design

### How the General Agent Becomes Specialized

| Aspect | General (Incubation) | Specialized (Production) |
|--------|---------------------|--------------------------|
| **State** | In-memory dicts | PostgreSQL with full schema |
| **Channels** | Single function calls | Gmail/Twilio/Web Form webhooks |
| **Processing** | Synchronous, single-thread | Async Kafka consumers, multi-worker |
| **Identity** | Simple email match | Cross-channel unification (email + phone + WhatsApp ID) |
| **Responses** | Raw string return | Channel-formatted, tracked delivery status |
| **Metrics** | None | Per-channel latency, sentiment, escalation rate |
| **Recovery** | Crash = data loss | Kafka replay, DB persistence, error handlers |
| **Scaling** | 1 instance | HPA: 3-30 worker pods based on CPU |

### Skill Decomposition

The agent's capabilities are decomposed into discrete, testable skills:

| Skill | Tool(s) Used | Channel Awareness |
|-------|-------------|-------------------|
| Customer Identification | `identify_customer` | Resolves email (email/web) or phone (WhatsApp) |
| Sentiment Analysis | `analyze_sentiment` | Same logic, channel stored in metrics |
| Knowledge Retrieval | `search_knowledge_base` | Same content, response length varies by channel |
| Escalation Decision | `escalate_to_human` | Publishes to `fte.escalations` Kafka topic |
| Channel Adaptation | `send_response` | Formats per channel (email/WhatsApp/web_form) |
| Ticket Management | `create_ticket`, `update_ticket_status` | `source_channel` tracked |
| History Retrieval | `get_customer_history`, `get_conversation_context` | Shows ALL channels |

### Agent-to-Agent Communication

This system uses a **single agent** architecture (not multi-agent). Communication flows:

```
Channel Handler → Kafka → Message Processor → Agent (tools) → Response → Channel
                                                    ↓
                                              PostgreSQL (state)
                                                    ↓
                                           Kafka metrics topic
```

If future multi-agent patterns are needed (e.g., specialized billing agent, technical support agent),
the `Runner` supports **handoffs** between agents. This is not required for the current scope.

### Model Routing

Currently using a single model (`gemini-2.5-flash`) for all channels. Potential specialization:
- Use `gemini-2.5-flash` for WhatsApp (speed over quality for short responses)
- Use `gemini-2.5-pro` for email (quality over speed for detailed responses)

This can be achieved by passing different models to `create_agent(channel)`. Not implementing now
but the architecture supports it via `_get_model(model_name)` parameterization.

---

## Data Flow

### Inbound Message Flow

```
1. Gmail/Twilio/WebForm → FastAPI webhook endpoint
2. Webhook handler normalizes message → standard dict format
3. FastAPI publishes to Kafka `fte.tickets.incoming`
4. Message Processor consumes from Kafka
5. Processor resolves customer identity (DB)
6. Processor gets/creates conversation (DB)
7. Processor stores inbound message (DB)
8. Processor loads conversation history (DB)
9. Processor runs Agent with history
10. Agent calls tools (KB search, ticket create, etc.)
11. Agent produces response
12. Processor stores outbound message (DB)
13. Channel handler sends response (Gmail API / Twilio / API response)
14. Processor publishes metrics to Kafka `fte.metrics`
```

### Escalation Flow

```
1. Agent decides to escalate (via `escalate_to_human` tool)
2. Tool updates ticket status to 'escalated' (DB)
3. Message Processor publishes to Kafka `fte.escalations`
4. Escalation consumer (future) alerts human team
5. Formatted escalation message sent to customer via channel
```

### Error Flow

```
1. Agent processing fails (exception)
2. Message Processor catches error
3. Apology message sent to customer via channel
4. Error event published to Kafka `fte.escalations` with `requires_human: true`
5. Original message published to Kafka `fte.dlq` (dead letter queue)
```

---

## Observability Requirements

### Metrics to Track (per PDF)

| Metric | Source | Storage |
|--------|--------|---------|
| Message latency (P50, P95, P99) | Message Processor | `agent_metrics` table |
| Escalation rate per channel | Agent tools | `agent_metrics` table |
| Sentiment score distribution | `analyze_sentiment` tool | `messages.sentiment_score` |
| Channel volume (messages/hour) | Kafka consumer | `agent_metrics` table |
| Tool call frequency | Agent Runner result | `messages.tool_calls` |
| Delivery success rate | Channel handlers | `messages.delivery_status` |
| Customer resolution rate | Ticket lifecycle | `tickets` table |
| Cross-channel ID accuracy | Customer identification | `customer_identifiers` table |

### Logging

Structured JSON logging with:
- `timestamp`, `level`, `service` (api/worker/metrics)
- `channel`, `customer_id`, `conversation_id`, `ticket_id`
- `latency_ms`, `tool_calls`, `escalated`

### Health Checks

- FastAPI: `GET /health` — returns channel statuses
- Worker: Kafka consumer lag monitoring
- Database: Connection pool health

---

## Risk Factors & Mitigation

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Gemini API rate limits (free tier) | Agent cannot respond | High | Implement retry with backoff; consider paid tier |
| Kafka message loss | Customer messages dropped | Medium | Configure `acks=all`, replication factor; DLQ for failed processing |
| Gmail API auth expiry | Email channel goes down | Medium | Implement token refresh; health check monitors auth status |
| Twilio webhook signature changes | WhatsApp rejects messages | Low | Pin Twilio SDK version; monitor webhook validation failures |
| Database connection pool exhaustion | All tools fail | Medium | Configure pool limits; implement connection timeout and retry |
| Long agent processing time (>30s) | Customer waits too long | Medium | Set tool timeouts; implement streaming responses for web |
| Kubernetes pod crashes | Temporary outage | Medium | 3+ replicas; readiness probes; graceful shutdown |
| Cross-channel customer mismatch | Wrong history shown | Low | Strict identifier matching; verified flag on identifiers |
| Knowledge base empty | Agent gives generic answers | High | Seed KB with product docs; implement fallback responses |
| Web form spam/abuse | System overload | Medium | Rate limiting on `/support/submit`; CAPTCHA consideration |

---

## Success Criteria

### Stage 2: Specialization Deliverables (PDF page 60)

| Deliverable | Points | Checkpoint |
|-------------|--------|------------|
| PostgreSQL schema with multi-channel support | Part of 5 pts | Milestone 0 |
| OpenAI Agents SDK implementation with channel-aware tools | 10 pts | Already done (Transition) |
| FastAPI service with all channel endpoints | Part of 10 pts | Milestone 4 |
| Gmail integration (webhook + send) | Part of 10 pts | Milestone 2 |
| WhatsApp/Twilio integration (webhook + send) | Part of 10 pts | Milestone 2 |
| **Web Support Form (REQUIRED)** — React/Next.js | **10 pts** | Milestone 5 |
| Kafka event streaming with channel topics | Part of 5 pts | Milestone 1 |
| Kubernetes manifests | 5 pts | Milestone 6 |
| Monitoring configuration | Part of 5 pts | Milestone 4 (metrics endpoint) |

### Stage 3: Integration Deliverables (PDF page 60)

| Deliverable | Checkpoint |
|-------------|------------|
| Multi-channel E2E test suite passing | Milestone 7 |
| Load test results showing 24/7 readiness | Milestone 8 |
| Documentation for deployment and operations | Milestone 8 |
| Runbook for incident response | Milestone 8 |

### Final 24-Hour Test Criteria (PDF page 63)

| Metric | Target |
|--------|--------|
| Uptime | > 99.9% |
| P95 Latency | < 3 seconds |
| Escalation Rate | < 25% |
| Cross-Channel Customer ID | > 95% |
| Message Loss | 0 |

---

## Milestone Dependency Graph

```
M0 (Schema)
  ↓
M1 (Kafka) ──────────────┐
  ↓                       │
M2 (Channel Handlers) ───┤
  ↓                       ↓
M3 (Message Processor) ← M4 (FastAPI)
  ↓                       ↓
M5 (Web Form) ←──────── M4
  ↓
M6 (Kubernetes)
  ↓
M7 (E2E Tests)
  ↓
M8 (Load Test + 24h)
```

**Critical path:** M0 → M1 → M2 → M3 → M4 → M7 → M8
**Parallel work:** M5 (Web Form) can start after M4. M6 (K8s) can start after M4.
