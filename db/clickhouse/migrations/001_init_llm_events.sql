-- db/clickhouse/migrations/001_init_llm_events.sql
-- ClickHouse table for LLM events
-- Dependencies: None (raw SQL)

CREATE TABLE IF NOT EXISTS llm_events (
    event_id UUID DEFAULT generateUUIDv4(),
    project_id String,
    model_name LowCardinality(String),
    prompt_hash String,
    response_hash String,
    tokens_in UInt32,
    tokens_out UInt32,
    latency_ms UInt32,
    cost_usd Float32,
    quality_score Nullable(Float32),
    error_type LowCardinality(Nullable(String)),
    user_id Nullable(String),
    session_id Nullable(String),
    cluster_id Nullable(Int32),
    created_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(created_at)
ORDER BY (project_id, model_name, created_at)
SETTINGS index_granularity = 8192;

-- Index for efficient queries by project and time range
ALTER TABLE llm_events ADD INDEX idx_project_time project_id, created_at TYPE minmax GRANULARITY 4;

-- Index for error queries
ALTER TABLE llm_events ADD INDEX idx_error_type error_type TYPE set(100) GRANULARITY 4;
