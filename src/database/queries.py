"""
Database Access Layer — asyncpg

Replaces all in-memory stores from incubation:
  - CustomerStore  → identify_customer, get_customer_history
  - ConversationStore → get_or_create_conversation, add_message
  - KnowledgeBase → search_knowledge_base (keyword fallback + vector)
  - Tickets → create_ticket, update_ticket_status
"""

import os
import asyncpg
from datetime import datetime, timezone, timedelta

_pool: asyncpg.Pool | None = None

CONVERSATION_TIMEOUT_HOURS = 24


async def get_pool() -> asyncpg.Pool:
    """Get or create the global connection pool."""
    global _pool
    if _pool is None:
        dsn = os.getenv("POSTGRESQL_DB_LINK")
        if not dsn:
            raise RuntimeError("POSTGRESQL_DB_LINK not set in environment")
        _pool = await asyncpg.create_pool(dsn, min_size=2, max_size=10, command_timeout=30)
    return _pool


async def close_pool():
    """Close the global connection pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


# ─────────────────────────────────────────────
# Customer operations
# ─────────────────────────────────────────────

async def identify_customer(
    email: str | None = None,
    phone: str | None = None,
    name: str | None = None,
    channel: str = "email",
) -> dict:
    """
    Identify or create a customer. Mirrors CustomerStore.identify().

    Resolution order:
    1. Lookup by email
    2. Lookup by phone via customer_identifiers
    3. Create new customer
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        customer = None

        # 1. Try email lookup
        if email:
            customer = await conn.fetchrow(
                "SELECT * FROM customers WHERE email = $1", email
            )

        # 2. Try phone lookup directly on customers table
        if not customer and phone:
            customer = await conn.fetchrow(
                "SELECT * FROM customers WHERE phone = $1", phone
            )

        # 2b. Try phone lookup via identifiers
        if not customer and phone:
            row = await conn.fetchrow(
                """SELECT c.* FROM customers c
                   JOIN customer_identifiers ci ON c.id = ci.customer_id
                   WHERE ci.identifier_type = 'phone' AND ci.identifier_value = $1""",
                phone,
            )
            if row:
                customer = row

        # 3. Create new customer
        if not customer:
            customer_email = email  # Only use real email, never fabricate one
            customer = await conn.fetchrow(
                """INSERT INTO customers (email, phone, name, metadata)
                   VALUES ($1, $2, $3, $4)
                   RETURNING *""",
                customer_email, phone, name, f'{{"channels": ["{channel}"]}}',
            )

        cid = customer["id"]

        # Ensure identifiers exist
        if email:
            await conn.execute(
                """INSERT INTO customer_identifiers (customer_id, identifier_type, identifier_value)
                   VALUES ($1, 'email', $2)
                   ON CONFLICT (identifier_type, identifier_value) DO NOTHING""",
                cid, email,
            )
        if phone:
            await conn.execute(
                """INSERT INTO customer_identifiers (customer_id, identifier_type, identifier_value)
                   VALUES ($1, 'phone', $2)
                   ON CONFLICT (identifier_type, identifier_value) DO NOTHING""",
                cid, phone,
            )

        # Count interactions
        total = await conn.fetchval(
            "SELECT COUNT(*) FROM messages WHERE conversation_id IN (SELECT id FROM conversations WHERE customer_id = $1)",
            cid,
        )

        # Get channels used
        channels = await conn.fetch(
            "SELECT DISTINCT identifier_type FROM customer_identifiers WHERE customer_id = $1",
            cid,
        )
        channels_used = sorted({r["identifier_type"] for r in channels})

        return {
            "customer_id": cid,
            "email": customer["email"],
            "phone": customer["phone"],
            "name": customer["name"],
            "is_returning": (total or 0) > 0,
            "total_interactions": total or 0,
            "channels_used": channels_used,
        }


async def get_customer_history(customer_id: int | str) -> dict:
    """Get full interaction history for a customer across all channels."""
    customer_id = int(customer_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        customer = await conn.fetchrow("SELECT * FROM customers WHERE id = $1", customer_id)
        if not customer:
            return {"error": f"Customer not found: {customer_id}", "conversations": []}

        convs = await conn.fetch(
            """SELECT id, status, initial_channel, channels_used, created_at, updated_at
               FROM conversations WHERE customer_id = $1
               ORDER BY created_at DESC""",
            customer_id,
        )

        conversations = []
        for c in convs:
            msgs = await conn.fetch(
                "SELECT role, content, channel, sentiment_score, created_at FROM messages WHERE conversation_id = $1 ORDER BY created_at",
                c["id"],
            )
            conversations.append({
                "conversation_id": c["id"],
                "status": c["status"],
                "channel": c["initial_channel"],
                "channels_used": c["channels_used"] or [],
                "messages": [dict(m) for m in msgs],
            })

        return {
            "customer_id": customer["id"],
            "email": customer["email"],
            "name": customer["name"],
            "total_conversations": len(conversations),
            "conversations": conversations,
        }


# ─────────────────────────────────────────────
# Conversation operations
# ─────────────────────────────────────────────

async def get_or_create_conversation(customer_id: int | str, channel: str) -> dict:
    """Get active conversation or create a new one. 24h timeout."""
    customer_id = int(customer_id)
    pool = await get_pool()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=CONVERSATION_TIMEOUT_HOURS)

    async with pool.acquire() as conn:
        # Find active (non-solved, non-escalated) conversation within timeout
        conv = await conn.fetchrow(
            """SELECT * FROM conversations
               WHERE customer_id = $1 AND status NOT IN ('solved', 'escalated')
               AND updated_at > $2
               ORDER BY updated_at DESC LIMIT 1""",
            customer_id, cutoff,
        )

        if conv:
            # Add channel if not already tracked
            current_channels = conv["channels_used"] or []
            if channel not in current_channels:
                new_channels = sorted(set(current_channels) | {channel})
                await conn.execute(
                    "UPDATE conversations SET channels_used = $1, updated_at = NOW() WHERE id = $2",
                    new_channels, conv["id"],
                )
            return {"conversation_id": conv["id"], "status": conv["status"], "is_new": False}

        # Create new conversation
        conv = await conn.fetchrow(
            """INSERT INTO conversations (customer_id, status, initial_channel, channels_used)
               VALUES ($1, 'new', $2, $3) RETURNING *""",
            customer_id, channel, [channel],
        )
        return {"conversation_id": conv["id"], "status": "new", "is_new": True}


async def add_message(
    conversation_id: int | str,
    role: str,
    content: str,
    channel: str,
    sentiment_score: float | None = None,
    topics: list[str] | None = None,
    direction: str | None = None,
    tokens_used: int | None = None,
    latency_ms: int | None = None,
    tool_calls: list | None = None,
    channel_message_id: str | None = None,
    delivery_status: str = "pending",
) -> int:
    """Add a message to a conversation. Returns message ID."""
    conversation_id = int(conversation_id)
    if direction is None:
        direction = "inbound" if role == "customer" else "outbound"

    pool = await get_pool()
    async with pool.acquire() as conn:
        msg_id = await conn.fetchval(
            """INSERT INTO messages (conversation_id, role, content, channel,
                   sentiment_score, topics, direction, tokens_used, latency_ms,
                   tool_calls, channel_message_id, delivery_status)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11, $12)
               RETURNING id""",
            conversation_id, role, content, channel,
            sentiment_score, topics or [], direction, tokens_used, latency_ms,
            __import__("json").dumps(tool_calls or []), channel_message_id, delivery_status,
        )
        # Update conversation timestamp and status
        await conn.execute(
            "UPDATE conversations SET updated_at = NOW(), status = 'in_progress' WHERE id = $1 AND status = 'new'",
            conversation_id,
        )
        return msg_id


async def update_conversation_status(conversation_id: int | str, status: str, reason: str | None = None) -> None:
    """Update conversation status."""
    conversation_id = int(conversation_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE conversations SET status = $1, updated_at = NOW() WHERE id = $2",
            status, conversation_id,
        )


async def get_conversation_context(conversation_id: int | str, max_messages: int = 10) -> dict:
    """Get conversation thread with recent messages."""
    conversation_id = int(conversation_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        conv = await conn.fetchrow("SELECT * FROM conversations WHERE id = $1", conversation_id)
        if not conv:
            return {"error": f"Conversation not found: {conversation_id}"}

        msgs = await conn.fetch(
            """SELECT role, content, channel, sentiment_score, created_at
               FROM messages WHERE conversation_id = $1
               ORDER BY created_at DESC LIMIT $2""",
            conversation_id, max_messages,
        )
        msgs = list(reversed(msgs))  # chronological

        return {
            "conversation_id": conv["id"],
            "status": conv["status"],
            "channels_used": conv["channels_used"] or [],
            "messages": [dict(m) for m in msgs],
            "message_count": len(msgs),
        }


# ─────────────────────────────────────────────
# Ticket operations
# ─────────────────────────────────────────────

_ticket_counter = 0


async def create_ticket(
    customer_id: int | str,
    conversation_id: int | str,
    subject: str | None,
    priority: str,
    channel: str,
    category: str | None = None,
) -> dict:
    """Create a new support ticket."""
    customer_id = int(customer_id)
    conversation_id = int(conversation_id)
    global _ticket_counter
    _ticket_counter += 1
    ticket_number = f"TKT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{_ticket_counter:04d}"

    pool = await get_pool()
    async with pool.acquire() as conn:
        ticket = await conn.fetchrow(
            """INSERT INTO tickets (ticket_number, conversation_id, customer_id, subject, priority, status, category, source_channel)
               VALUES ($1, $2, $3, $4, $5, 'open', $6, $7) RETURNING *""",
            ticket_number, conversation_id, customer_id, subject, priority, category, channel,
        )
        return {
            "ticket_id": ticket["id"],
            "ticket_number": ticket["ticket_number"],
            "status": "open",
        }


async def update_ticket_status(ticket_id: int | str, status: str, escalation_reason: str | None = None) -> dict:
    """Update ticket status. Valid: open, in_progress, solved, pending, escalated."""
    ticket_id = int(ticket_id)
    valid = {"open", "in_progress", "solved", "pending", "escalated"}
    if status not in valid:
        return {"error": f"Invalid status: {status}. Must be one of {valid}"}

    pool = await get_pool()
    async with pool.acquire() as conn:
        if escalation_reason:
            await conn.execute(
                "UPDATE tickets SET status = $1, escalation_reason = $2, updated_at = NOW() WHERE id = $3",
                status, escalation_reason, ticket_id,
            )
        else:
            await conn.execute(
                "UPDATE tickets SET status = $1, updated_at = NOW() WHERE id = $2",
                status, ticket_id,
            )
        return {"ticket_id": ticket_id, "status": status}


# ─────────────────────────────────────────────
# Knowledge base operations
# ─────────────────────────────────────────────

async def search_knowledge_base_keyword(query: str, max_results: int = 5) -> list[dict]:
    """Keyword-based KB search (fallback when embeddings not available)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        # Simple ILIKE search across title and content
        words = query.lower().split()
        if not words:
            return []

        conditions = " OR ".join(
            [f"LOWER(title) LIKE '%' || ${i+1} || '%' OR LOWER(content) LIKE '%' || ${i+1} || '%'"
             for i in range(len(words))]
        )
        limit_param = len(words) + 1
        sql = f"SELECT id, title, content, category FROM knowledge_base WHERE {conditions} LIMIT ${limit_param}"
        rows = await conn.fetch(sql, *words, max_results)
        return [
            {"title": r["title"], "content": r["content"][:500], "category": r["category"]}
            for r in rows
        ]


# ─────────────────────────────────────────────
# Channel config operations
# ─────────────────────────────────────────────

async def get_channel_config(channel: str) -> dict | None:
    """Get configuration for a channel."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM channel_configs WHERE channel = $1", channel
        )
        if not row:
            return None
        return dict(row)


# ─────────────────────────────────────────────
# Metrics operations
# ─────────────────────────────────────────────

async def record_metric(
    metric_name: str,
    metric_value: float,
    channel: str | None = None,
    dimensions: dict | None = None,
) -> str:
    """Record an agent performance metric."""
    import json as _json
    pool = await get_pool()
    async with pool.acquire() as conn:
        metric_id = await conn.fetchval(
            """INSERT INTO agent_metrics (metric_name, metric_value, channel, dimensions)
               VALUES ($1, $2, $3, $4::jsonb) RETURNING id""",
            metric_name, metric_value, channel, _json.dumps(dimensions or {}),
        )
        return metric_id


async def get_channel_metrics(hours: int = 24) -> list[dict]:
    """Get aggregated channel metrics for the last N hours."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT
                   initial_channel as channel,
                   COUNT(*) as total_conversations,
                   AVG(sentiment_score) as avg_sentiment,
                   COUNT(*) FILTER (WHERE status = 'escalated') as escalations
               FROM conversations
               WHERE created_at > NOW() - make_interval(hours => $1)
               GROUP BY initial_channel""",
            hours,
        )
        return [dict(r) for r in rows]


async def update_delivery_status(channel_message_id: str, status: str) -> None:
    """Update the delivery status of a message by its external channel ID."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE messages SET delivery_status = $1 WHERE channel_message_id = $2",
            status, channel_message_id,
        )


# ─────────────────────────────────────────────
# Knowledge base operations
# ─────────────────────────────────────────────

async def search_knowledge_base_vector(embedding: list[float], max_results: int = 5, category: str | None = None) -> list[dict]:
    """Vector similarity KB search using pgvector."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        if category:
            rows = await conn.fetch(
                """SELECT title, content, category,
                          1 - (embedding <=> $1::vector) as similarity
                   FROM knowledge_base
                   WHERE category = $2
                   ORDER BY embedding <=> $1::vector LIMIT $3""",
                str(embedding), category, max_results,
            )
        else:
            rows = await conn.fetch(
                """SELECT title, content, category,
                          1 - (embedding <=> $1::vector) as similarity
                   FROM knowledge_base
                   ORDER BY embedding <=> $1::vector LIMIT $2""",
                str(embedding), max_results,
            )
        return [
            {"title": r["title"], "content": r["content"][:500], "category": r["category"], "similarity": float(r["similarity"])}
            for r in rows
        ]
