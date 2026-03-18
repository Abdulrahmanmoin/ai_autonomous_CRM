-- =============================================================================
-- Migration 001: Specialization Phase Schema Finalization
-- Aligns schema with PDF pages 22-24 specification.
-- Adds missing columns to conversations/messages/tickets,
-- creates channel_configs and agent_metrics tables, adds indexes.
-- =============================================================================

-- ─────────────────────────────────────────────
-- conversations: add missing columns
-- ─────────────────────────────────────────────
ALTER TABLE conversations
    ADD COLUMN IF NOT EXISTS ended_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS sentiment_score DECIMAL(3,2),
    ADD COLUMN IF NOT EXISTS resolution_type VARCHAR(50),
    ADD COLUMN IF NOT EXISTS escalated_to VARCHAR(255),
    ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}';

-- Rename 'channel' to 'initial_channel' to match PDF spec
-- (only if column exists as 'channel')
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'conversations' AND column_name = 'channel'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'conversations' AND column_name = 'initial_channel'
    ) THEN
        ALTER TABLE conversations RENAME COLUMN channel TO initial_channel;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_conversations_channel ON conversations(initial_channel);

-- ─────────────────────────────────────────────
-- messages: add missing columns
-- ─────────────────────────────────────────────
ALTER TABLE messages
    ADD COLUMN IF NOT EXISTS direction VARCHAR(20) DEFAULT 'inbound',
    ADD COLUMN IF NOT EXISTS tokens_used INTEGER,
    ADD COLUMN IF NOT EXISTS latency_ms INTEGER,
    ADD COLUMN IF NOT EXISTS tool_calls JSONB DEFAULT '[]',
    ADD COLUMN IF NOT EXISTS channel_message_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS delivery_status VARCHAR(50) DEFAULT 'pending';

CREATE INDEX IF NOT EXISTS idx_messages_channel ON messages(channel);

-- ─────────────────────────────────────────────
-- tickets: add missing columns
-- ─────────────────────────────────────────────
ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS resolution_notes TEXT;

-- Rename 'channel' to 'source_channel' to match PDF spec
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'tickets' AND column_name = 'channel'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'tickets' AND column_name = 'source_channel'
    ) THEN
        ALTER TABLE tickets RENAME COLUMN channel TO source_channel;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_tickets_channel ON tickets(source_channel);

-- ─────────────────────────────────────────────
-- knowledge_base: add updated_at, change embedding to 1536
-- ─────────────────────────────────────────────
ALTER TABLE knowledge_base
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

-- ─────────────────────────────────────────────
-- NEW: channel_configs table (PDF page 24)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS channel_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel VARCHAR(50) UNIQUE NOT NULL,
    enabled BOOLEAN DEFAULT TRUE,
    config JSONB NOT NULL DEFAULT '{}',
    response_template TEXT,
    max_response_length INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Seed default channel configs
INSERT INTO channel_configs (channel, enabled, config, max_response_length)
VALUES
    ('email', TRUE, '{"provider": "gmail"}', 2000),
    ('whatsapp', TRUE, '{"provider": "twilio"}', 1600),
    ('web_form', TRUE, '{"provider": "internal"}', 1000)
ON CONFLICT (channel) DO NOTHING;

-- ─────────────────────────────────────────────
-- NEW: agent_metrics table (PDF page 24)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS agent_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    metric_name VARCHAR(100) NOT NULL,
    metric_value DECIMAL(10,4) NOT NULL,
    channel VARCHAR(50),
    dimensions JSONB DEFAULT '{}',
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_metrics_name ON agent_metrics(metric_name);
CREATE INDEX IF NOT EXISTS idx_metrics_recorded ON agent_metrics(recorded_at);

-- ─────────────────────────────────────────────
-- Additional indexes from PDF page 24
-- ─────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_customers_email ON customers(email);
CREATE INDEX IF NOT EXISTS idx_customer_identifiers_value ON customer_identifiers(identifier_value);
