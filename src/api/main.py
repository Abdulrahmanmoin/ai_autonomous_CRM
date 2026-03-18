"""
FastAPI Service Layer — API Gateway

HTTP API gateway with webhook endpoints for Gmail, WhatsApp, and web form channels.
Validates requests, normalizes messages, and publishes to Kafka for agent processing.

PDF Reference: Exercise 2.6 (pages 48-51)
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from src.kafka_client import FTEKafkaProducer, TOPICS
from src.database import queries
from src.channels.gmail_handler import GmailHandler
from src.channels.whatsapp_handler import WhatsAppHandler
from src.channels.web_form_handler import router as web_form_router, set_kafka_producer, set_db_queries

load_dotenv()

# Ensure logs are visible when running under uvicorn
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Globals initialized at startup
# ─────────────────────────────────────────────
kafka_producer: FTEKafkaProducer | None = None
gmail_handler: GmailHandler | None = None
whatsapp_handler: WhatsAppHandler | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle for Kafka and channel handlers."""
    global kafka_producer, gmail_handler, whatsapp_handler

    # Startup
    logger.info("Starting FastAPI service layer...")

    kafka_producer = FTEKafkaProducer()
    try:
        await kafka_producer.start()
        logger.info("Kafka producer connected")
    except Exception as e:
        logger.warning("Kafka producer failed to start (will retry on publish): %s", e)

    # Inject Kafka into web form router
    set_kafka_producer(kafka_producer)
    set_db_queries(queries)

    # Initialize channel handlers
    gmail_handler = GmailHandler()
    whatsapp_handler = WhatsAppHandler()

    logger.info("FastAPI service layer started")
    yield

    # Shutdown
    logger.info("Shutting down FastAPI service layer...")
    if kafka_producer:
        await kafka_producer.stop()
    await queries.close_pool()
    logger.info("FastAPI service layer stopped")


# ─────────────────────────────────────────────
# App
# ─────────────────────────────────────────────
app = FastAPI(
    title="FlowCRM Customer Success FTE",
    description="Multi-channel AI customer support gateway",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include web form router
app.include_router(web_form_router)


# ─────────────────────────────────────────────
# Health Check
# ─────────────────────────────────────────────

@app.get("/health")
async def health_check():
    """Health check with channel and dependency status."""
    kafka_ok = kafka_producer is not None and kafka_producer.producer is not None
    db_ok = False
    try:
        pool = await queries.get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_ok = True
    except Exception:
        pass

    status = "healthy" if (kafka_ok and db_ok) else "degraded"
    return {
        "status": status,
        "version": "1.0.0",
        "channels": {
            "email": gmail_handler is not None,
            "whatsapp": whatsapp_handler is not None,
            "web_form": True,
        },
        "dependencies": {
            "kafka": kafka_ok,
            "database": db_ok,
        },
    }


# ─────────────────────────────────────────────
# Gmail Webhook
# ─────────────────────────────────────────────

@app.post("/webhooks/gmail")
async def gmail_webhook(request: Request):
    """
    Gmail Pub/Sub push notification endpoint.

    Google sends a POST with a Pub/Sub message containing the historyId.
    We parse emails from the history and publish each to Kafka.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    logger.info("Gmail webhook received")

    try:
        messages = await gmail_handler.process_notification(body)
        logger.info("Gmail handler returned %d messages", len(messages))
        for msg in messages:
            logger.info("Publishing email from: %s, subject: %s", msg.get("customer_email"), msg.get("subject"))
            await kafka_producer.publish(
                TOPICS["tickets_incoming"], msg, key=msg.get("customer_email")
            )
            logger.info("Gmail message published to Kafka: %s", msg.get("channel_message_id"))
    except Exception as e:
        logger.error("Failed to process Gmail notification: %s", e, exc_info=True)

    return {"status": "accepted"}


# ─────────────────────────────────────────────
# WhatsApp Webhooks
# ─────────────────────────────────────────────

@app.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request):
    """
    Twilio WhatsApp incoming message webhook.

    Validates Twilio signature, parses the message, and publishes to Kafka.
    """
    # Signature validation (skip in dev if no auth token configured)
    if whatsapp_handler.auth_token:
        is_valid = await whatsapp_handler.validate_webhook(request)
        if not is_valid:
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    form_data = await request.form()
    params = dict(form_data)

    try:
        message = await whatsapp_handler.process_webhook(params)
        await kafka_producer.publish(
            TOPICS["tickets_incoming"], message, key=message.get("customer_phone")
        )
        logger.info("WhatsApp message published to Kafka: %s", message.get("channel_message_id"))
    except Exception as e:
        logger.error("Failed to process WhatsApp message: %s", e, exc_info=True)

    # Return TwiML empty response (Twilio expects XML)
    from fastapi.responses import Response
    return Response(
        content='<?xml version="1.0" encoding="UTF-8"?><Response></Response>',
        media_type="application/xml",
    )


@app.post("/webhooks/whatsapp/status")
async def whatsapp_status_callback(request: Request):
    """
    Twilio WhatsApp delivery status callback.

    Updates message delivery status in the database.
    """
    form_data = await request.form()
    message_sid = form_data.get("MessageSid", "")
    status = form_data.get("MessageStatus", "")

    if message_sid and status:
        try:
            await queries.update_delivery_status(message_sid, status)
            logger.info("WhatsApp status update: %s → %s", message_sid, status)
        except Exception as e:
            logger.error("Failed to update delivery status: %s", e)

    return {"status": "ok"}


# ─────────────────────────────────────────────
# Conversation & Customer Endpoints
# ─────────────────────────────────────────────

@app.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get full conversation history by ID."""
    try:
        ctx = await queries.get_conversation_context(conversation_id, max_messages=100)
        if "error" in ctx:
            raise HTTPException(status_code=404, detail=ctx["error"])
        # Serialize datetimes
        for msg in ctx.get("messages", []):
            if "created_at" in msg and msg["created_at"] is not None:
                msg["created_at"] = str(msg["created_at"])
        return ctx
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error fetching conversation %s: %s", conversation_id, e)
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/customers/lookup")
async def customer_lookup(
    email: str | None = Query(default=None, description="Customer email"),
    phone: str | None = Query(default=None, description="Customer phone number"),
):
    """Look up a customer by email or phone."""
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Provide email or phone parameter")

    try:
        customer = await queries.identify_customer(email=email, phone=phone)
        return customer
    except Exception as e:
        logger.error("Customer lookup failed: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/metrics/channels")
async def channel_metrics(
    hours: int = Query(default=24, ge=1, le=720, description="Hours to look back"),
):
    """Get aggregated channel metrics."""
    try:
        metrics = await queries.get_channel_metrics(hours=hours)
        return {"period_hours": hours, "channels": metrics}
    except Exception as e:
        logger.error("Metrics query failed: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
