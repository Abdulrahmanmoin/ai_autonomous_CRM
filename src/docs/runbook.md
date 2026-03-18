# FlowCRM Customer Success FTE — Runbook

## Health Monitoring

### Health Check

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "healthy",        // or "degraded"
  "version": "1.0.0",
  "channels": { "email": true, "whatsapp": true, "web_form": true },
  "dependencies": { "kafka": true, "database": true }
}
```

**Action on `degraded`:** Check which dependency is `false` and investigate.

### Metrics

```bash
curl http://localhost:8000/metrics/channels?hours=1
```

## Common Issues & Resolution

### 1. Kafka Connection Failure

**Symptom:** Health check shows `"kafka": false`

**Check:**
```bash
# Docker
docker logs flowcrm-kafka

# K8s
kubectl -n customer-success-fte logs -l app=fte-api --tail=50
```

**Resolution:**
- Verify Kafka is running: `docker compose ps kafka`
- Check `KAFKA_BOOTSTRAP_SERVERS` env var
- Restart Kafka: `docker compose restart kafka`

### 2. Database Connection Failure

**Symptom:** Health check shows `"database": false`, 500 errors on ticket/customer endpoints

**Check:**
```bash
psql $POSTGRESQL_DB_LINK -c "SELECT 1"
```

**Resolution:**
- Verify `POSTGRESQL_DB_LINK` env var is set and valid
- Check Neon dashboard for connection limits
- Restart API service to reset connection pool

### 3. Agent Not Responding (High Latency)

**Symptom:** P95 latency > 3 seconds, messages pile up in Kafka

**Check:**
```bash
# Check worker logs
docker logs flowcrm-worker --tail=100

# Check Kafka consumer lag
docker exec flowcrm-kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 \
  --describe --group fte-message-processor
```

**Resolution:**
- Verify `GEMINI_API_KEY` is valid and has quota
- Check Gemini API status
- Scale workers: increase `replicas` in deployment-worker.yaml or let HPA handle it

### 4. WhatsApp Webhook 403 Errors

**Symptom:** Twilio webhooks rejected with 403

**Resolution:**
- Verify `TWILIO_AUTH_TOKEN` matches the token in Twilio dashboard
- Check webhook URL is correct in Twilio console
- Ensure the API service URL is publicly accessible

### 5. Gmail Notifications Not Arriving

**Symptom:** No emails being processed

**Resolution:**
- Verify Gmail Pub/Sub watch is active (expires every 7 days)
- Re-register: call `gmail_handler.setup_push_notifications(topic_name)`
- Check Google Cloud Pub/Sub subscription status
- Verify `GMAIL_CREDENTIALS_PATH` points to valid OAuth2 credentials

### 6. High Escalation Rate (> 25%)

**Symptom:** Too many tickets being escalated to humans

**Check:**
```sql
SELECT
  COUNT(*) FILTER (WHERE status = 'escalated') * 100.0 / COUNT(*) AS escalation_pct
FROM tickets
WHERE created_at > NOW() - INTERVAL '24 hours';
```

**Resolution:**
- Review agent prompts in `src/agent/prompts.py`
- Check knowledge base coverage — add missing articles
- Review escalation thresholds in `src/agent/tools.py`

### 7. Message Loss

**Symptom:** Messages published to Kafka but not processed

**Check:**
```bash
# Check DLQ topic
docker exec flowcrm-kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic fte.dlq --from-beginning --max-messages 10
```

**Resolution:**
- Check worker is running and consuming from `fte.tickets.incoming`
- Review DLQ messages for error patterns
- Restart worker if consumer group is stuck

## Scaling

### Horizontal Pod Autoscaler

The HPA automatically scales based on CPU:
- **API:** 3-20 replicas, target 70% CPU
- **Worker:** 3-30 replicas, target 70% CPU

Monitor:
```bash
kubectl -n customer-success-fte get hpa
```

### Manual Scaling

```bash
kubectl -n customer-success-fte scale deployment fte-api --replicas=5
kubectl -n customer-success-fte scale deployment fte-message-processor --replicas=10
```

## 24-Hour Survival Criteria

| Metric | Target | How to Verify |
|--------|--------|---------------|
| Uptime | > 99.9% | Health check monitoring |
| P95 Latency | < 3s | Locust load test or metrics |
| Web Form Traffic | 100+ submissions | `SELECT COUNT(*) FROM tickets WHERE source_channel='web_form' AND created_at > NOW() - INTERVAL '24h'` |
| Email Traffic | 50+ messages | `SELECT COUNT(*) FROM messages WHERE channel='email' AND created_at > NOW() - INTERVAL '24h'` |
| WhatsApp Traffic | 50+ messages | `SELECT COUNT(*) FROM messages WHERE channel='whatsapp' AND created_at > NOW() - INTERVAL '24h'` |
| Cross-Channel | 10+ customers | `SELECT COUNT(*) FROM conversations WHERE array_length(channels_used, 1) > 1 AND created_at > NOW() - INTERVAL '24h'` |
| Escalation Rate | < 25% | See query in issue #6 above |
| Message Loss | 0 | DLQ topic should be empty |
