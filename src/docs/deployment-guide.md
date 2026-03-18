# FlowCRM Customer Success FTE — Deployment Guide

## Prerequisites

- Docker & Docker Compose
- Kubernetes cluster (for production)
- Neon PostgreSQL database with schema applied
- Environment variables configured

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `GEMINI_MODEL` | No | Model name (default: `gemini-2.5-flash`) |
| `POSTGRESQL_DB_LINK` | Yes | Neon PostgreSQL connection string |
| `KAFKA_BOOTSTRAP_SERVERS` | No | Kafka broker address (default: `localhost:9092`) |
| `TWILIO_ACCOUNT_SID` | For WhatsApp | Twilio account SID |
| `TWILIO_AUTH_TOKEN` | For WhatsApp | Twilio auth token |
| `TWILIO_WHATSAPP_NUMBER` | For WhatsApp | Twilio WhatsApp sender number |
| `GMAIL_CREDENTIALS_PATH` | For Email | Path to Gmail OAuth2 credentials JSON |
| `CORS_ORIGINS` | No | Comma-separated allowed origins (default: `*`) |

## Local Development

### 1. Start infrastructure (Kafka)

```bash
cd src
docker compose up kafka kafka-init -d
```

### 2. Run the API

```bash
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Run the worker

```bash
python -m src.workers.message_processor
```

### 4. Run the web form (frontend)

```bash
cd src/web-form
npm install
npm run dev
```

Open http://localhost:3000 to access the support form.

## Docker Compose (Full Stack)

```bash
cd src
docker compose up --build
```

This starts:
- **Kafka** (KRaft mode, port 9092) with 9 topics
- **API** (FastAPI, port 8000)
- **Worker** (Kafka consumer + agent executor)

## Kubernetes Deployment

### 1. Apply manifests

```bash
kubectl apply -f src/k8s/namespace.yaml
kubectl apply -f src/k8s/configmap.yaml
kubectl apply -f src/k8s/secrets.yaml    # Update placeholder values first!
kubectl apply -f src/k8s/deployment-api.yaml
kubectl apply -f src/k8s/deployment-worker.yaml
kubectl apply -f src/k8s/service.yaml
kubectl apply -f src/k8s/ingress.yaml
kubectl apply -f src/k8s/hpa.yaml
```

### 2. Verify

```bash
kubectl -n customer-success-fte get pods
kubectl -n customer-success-fte get svc
kubectl -n customer-success-fte get hpa
```

### 3. Check health

```bash
curl https://support-api.yourdomain.com/health
```

## Database Setup

Apply the schema to your Neon PostgreSQL instance:

```bash
psql $POSTGRESQL_DB_LINK < src/database/schema.sql
```

Then run the specialization migration:

```bash
psql $POSTGRESQL_DB_LINK < src/database/migrations/001_specialization_schema.sql
```

## Running Tests

```bash
# All tests (152 tests)
pytest src/tests/ -v

# By category
pytest src/tests/test_transition.py -v      # 23 transition tests
pytest src/tests/test_kafka_client.py -v     # 12 kafka tests
pytest src/tests/test_channels.py -v         # 31 channel tests
pytest src/tests/test_message_processor.py -v # 32 processor tests
pytest src/tests/test_api.py -v              # 25 API tests
pytest src/tests/test_e2e.py -v              # 29 E2E tests
```

## Load Testing

```bash
pip install locust
locust -f src/tests/load_test.py --host=http://localhost:8000
```

Open http://localhost:8089 to configure and run the load test.

## Architecture

```
Client Request
    |
    v
FastAPI (src/api/main.py)
    |-- /webhooks/gmail      --> Gmail Handler --> Kafka
    |-- /webhooks/whatsapp   --> WhatsApp Handler --> Kafka
    |-- /support/submit      --> Web Form Handler --> Kafka
    |-- /health, /metrics, /conversations, /customers
    |
    v
Kafka (fte.tickets.incoming)
    |
    v
Message Processor (src/workers/message_processor.py)
    |-- Resolve customer identity
    |-- Get/create conversation
    |-- Store inbound message
    |-- Run Agent (Gemini via OpenAI Agents SDK)
    |-- Store outbound message
    |-- Publish metrics --> Kafka (fte.metrics)
    |
    v
Metrics Collector (src/workers/metrics_collector.py)
    |-- Writes to agent_metrics table
```
