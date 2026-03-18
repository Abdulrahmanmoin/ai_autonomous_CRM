"""Verify migration 001 applied correctly."""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv("D:/Hackathon-5/.env")
import asyncpg


async def verify():
    dsn = os.getenv("POSTGRESQL_DB_LINK")
    conn = await asyncpg.connect(dsn)

    # 1. List all tables
    tables = await conn.fetch(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name"
    )
    print("Tables:", [t["table_name"] for t in tables])

    # 2. Check conversations columns
    cols = await conn.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'conversations' ORDER BY ordinal_position"
    )
    print("\nconversations:", [c["column_name"] for c in cols])

    # 3. Check messages columns
    cols = await conn.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'messages' ORDER BY ordinal_position"
    )
    print("\nmessages:", [c["column_name"] for c in cols])

    # 4. Check tickets columns
    cols = await conn.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'tickets' ORDER BY ordinal_position"
    )
    print("\ntickets:", [c["column_name"] for c in cols])

    # 5. Check channel_configs
    configs = await conn.fetch("SELECT channel, enabled, max_response_length FROM channel_configs")
    print("\nchannel_configs:", [dict(r) for r in configs])

    # 6. Check agent_metrics exists
    exists = await conn.fetchval(
        "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'agent_metrics')"
    )
    print(f"\nagent_metrics exists: {exists}")

    # 7. Check indexes
    indexes = await conn.fetch(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname"
    )
    print(f"\nIndexes ({len(indexes)}):", [i["indexname"] for i in indexes])

    await conn.close()


asyncio.run(verify())
