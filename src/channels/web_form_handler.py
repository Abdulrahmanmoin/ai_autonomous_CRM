"""
Web Support Form Handler — Production (FastAPI Router)

Handles support form submissions with Pydantic validation,
creates tickets, publishes to Kafka, and returns confirmation.

PDF Reference: Exercise 2.2 (pages 29-31)
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, field_validator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/support", tags=["support-form"])

# Will be injected by api/main.py at startup
_kafka_producer = None
_db_queries = None


def set_kafka_producer(producer):
    global _kafka_producer
    _kafka_producer = producer


def set_db_queries(queries_module):
    global _db_queries
    _db_queries = queries_module


# ─────────────────────────────────────────────
# Pydantic models
# ─────────────────────────────────────────────

VALID_CATEGORIES = {"general", "technical", "billing", "feedback", "bug_report"}


class SupportFormSubmission(BaseModel):
    """Support form submission model with validation."""

    name: str
    email: EmailStr
    subject: str
    category: str
    message: str
    priority: Optional[str] = "medium"
    attachments: Optional[list[str]] = []

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, v):
        if not v or len(v.strip()) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v.strip()

    @field_validator("subject")
    @classmethod
    def subject_must_have_content(cls, v):
        if not v or len(v.strip()) < 5:
            raise ValueError("Subject must be at least 5 characters")
        return v.strip()

    @field_validator("message")
    @classmethod
    def message_must_have_content(cls, v):
        if not v or len(v.strip()) < 10:
            raise ValueError("Message must be at least 10 characters")
        return v.strip()

    @field_validator("category")
    @classmethod
    def category_must_be_valid(cls, v):
        if v not in VALID_CATEGORIES:
            raise ValueError(f"Category must be one of: {sorted(VALID_CATEGORIES)}")
        return v

    @field_validator("priority")
    @classmethod
    def priority_must_be_valid(cls, v):
        if v and v not in ("low", "medium", "high"):
            raise ValueError("Priority must be low, medium, or high")
        return v or "medium"


class SupportFormResponse(BaseModel):
    """Response model for form submission."""

    ticket_id: str
    message: str
    estimated_response_time: str


# ─────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────


@router.post("/submit", response_model=SupportFormResponse)
async def submit_support_form(submission: SupportFormSubmission):
    """
    Handle support form submission.

    1. Validates the submission (Pydantic)
    2. Publishes to Kafka for agent processing
    3. Returns confirmation to user
    """
    ticket_id = str(uuid.uuid4())

    # Normalized message for the agent pipeline
    message_data = {
        "channel": "web_form",
        "channel_message_id": ticket_id,
        "customer_email": str(submission.email),
        "customer_name": submission.name,
        "subject": submission.subject,
        "content": submission.message,
        "category": submission.category,
        "priority": submission.priority,
        "received_at": datetime.now(timezone.utc).isoformat(),
        "metadata": {
            "form_version": "1.0",
            "attachments": submission.attachments or [],
        },
    }

    # Publish to Kafka if available
    if _kafka_producer:
        try:
            await _kafka_producer.publish("fte.tickets.incoming", message_data)
        except Exception as e:
            logger.error("Failed to publish to Kafka: %s", e)
            # Don't fail the request — fall through to return ticket ID

    logger.info(
        "Web form submitted: ticket=%s email=%s category=%s",
        ticket_id, submission.email, submission.category,
    )

    return SupportFormResponse(
        ticket_id=ticket_id,
        message="Thank you for contacting us! Our AI assistant will respond shortly.",
        estimated_response_time="Usually within 5 minutes",
    )


@router.get("/ticket/{ticket_id}")
async def get_ticket_status(ticket_id: str):
    """Get status and conversation history for a ticket."""
    if not _db_queries:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        pool = await _db_queries.get_pool()
        async with pool.acquire() as conn:
            # Try integer ID first, then ticket_number string
            ticket = None
            if ticket_id.isdigit():
                ticket = await conn.fetchrow(
                    "SELECT * FROM tickets WHERE id = $1",
                    int(ticket_id),
                )
            if not ticket:
                ticket = await conn.fetchrow(
                    "SELECT * FROM tickets WHERE ticket_number = $1",
                    ticket_id,
                )
            if not ticket:
                raise HTTPException(status_code=404, detail="Ticket not found")

            # Get messages if conversation exists
            messages = []
            if ticket["conversation_id"]:
                rows = await conn.fetch(
                    "SELECT role, content, channel, created_at FROM messages "
                    "WHERE conversation_id = $1 ORDER BY created_at",
                    ticket["conversation_id"],
                )
                messages = [
                    {
                        "role": r["role"],
                        "content": r["content"],
                        "channel": r["channel"],
                        "created_at": r["created_at"].isoformat(),
                    }
                    for r in rows
                ]

            return {
                "ticket_id": ticket["id"],
                "ticket_number": ticket["ticket_number"],
                "status": ticket["status"],
                "priority": ticket["priority"],
                "created_at": ticket["created_at"].isoformat(),
                "last_updated": ticket["updated_at"].isoformat(),
                "messages": messages,
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error fetching ticket %s: %s", ticket_id, e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/response")
async def get_latest_response(email: str, after: Optional[str] = None):
    """Get the latest AI response for a customer by email.

    Used by the frontend to poll for the AI response after form submission.
    Pass `after` (ISO timestamp) to only look at conversations created after that time.
    """
    if not _db_queries:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        pool = await _db_queries.get_pool()
        async with pool.acquire() as conn:
            # Find customer by email
            customer = await conn.fetchrow(
                "SELECT id FROM customers WHERE email = $1", email
            )
            if not customer:
                return {"status": "waiting", "message": "Processing your request..."}

            # Find the most recent conversation for this customer, optionally after a timestamp
            if after:
                cutoff = datetime.fromisoformat(after)
                conv = await conn.fetchrow(
                    """SELECT id, status FROM conversations
                       WHERE customer_id = $1 AND created_at >= $2
                       ORDER BY created_at DESC LIMIT 1""",
                    customer["id"], cutoff,
                )
            else:
                conv = await conn.fetchrow(
                    """SELECT id, status FROM conversations
                       WHERE customer_id = $1
                       ORDER BY updated_at DESC LIMIT 1""",
                    customer["id"],
                )

            if not conv:
                return {"status": "waiting", "message": "Processing your request..."}

            # Get the latest agent response
            agent_msg = await conn.fetchrow(
                """SELECT content, created_at FROM messages
                   WHERE conversation_id = $1 AND role = 'agent'
                   ORDER BY created_at DESC LIMIT 1""",
                conv["id"],
            )

            if not agent_msg:
                return {"status": "waiting", "message": "Our AI assistant is working on your request..."}

            # Find ticket number if one exists
            ticket = await conn.fetchrow(
                """SELECT ticket_number FROM tickets
                   WHERE conversation_id = $1
                   ORDER BY created_at DESC LIMIT 1""",
                conv["id"],
            )

            return {
                "status": "resolved",
                "conversation_status": conv["status"],
                "ticket_number": ticket["ticket_number"] if ticket else None,
                "response": agent_msg["content"],
                "responded_at": agent_msg["created_at"].isoformat(),
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.warning("Error fetching response for %s: %s", email, e)
        # Return waiting status instead of 500 so the frontend keeps polling
        return {"status": "waiting", "message": "Connecting to database, please wait..."}
