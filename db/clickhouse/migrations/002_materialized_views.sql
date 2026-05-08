-- db/clickhouse/migrations/002_materialized_views.sql
-- Materialized views for hourly aggregates
-- Dependencies: 001_init_llm_events.sql

-- Cost by model per hour
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_cost_by_model_hourly
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (project_id, model_name, hour)
AS SELECT
    project_id,
    model_name,
    toStartOfHour(created_at) AS hour,
    sum(cost_usd) AS total_cost_usd,
    sum(tokens_in) AS total_tokens_in,
    sum(tokens_out) AS total_tokens_out,
    count() AS request_count
FROM llm_events
GROUP BY project_id, model_name, toStartOfHour(created_at);

-- Latency percentiles per hour
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_latency_percentiles_hourly
ENGINE = MergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (project_id, model_name, hour)
AS SELECT
    project_id,
    model_name,
    toStartOfHour(created_at) AS hour,
    quantile(0.50)(latency_ms) AS p50_latency_ms,
    quantile(0.95)(latency_ms) AS p95_latency_ms,
    quantile(0.99)(latency_ms) AS p99_latency_ms,
    avg(latency_ms) AS avg_latency_ms,
    count() AS request_count
FROM llm_events
GROUP BY project_id, model_name, toStartOfHour(created_at);

-- Error rate per hour
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_error_rate_hourly
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (project_id, model_name, hour)
AS SELECT
    project_id,
    model_name,
    toStartOfHour(created_at) AS hour,
    countIf(error_type IS NOT NULL) AS error_count,
    count() AS total_count,
    countIf(error_type IS NOT NULL) / count() * 100 AS error_rate_pct
FROM llm_events
GROUP BY project_id, model_name, toStartOfHour(created_at);

-- Quality score per hour
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_quality_score_hourly
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (project_id, model_name, hour)
AS SELECT
    project_id,
    model_name,
    toStartOfHour(created_at) AS hour,
    sum(quality_score) / countIf(quality_score IS NOT NULL) AS avg_quality_score,
    countIf(quality_score IS NOT NULL) AS scored_count,
    count() AS total_count
FROM llm_events
WHERE quality_score IS NOT NULL
GROUP BY project_id, model_name, toStartOfHour(created_at);
