# services/api/queries/clickhouse.py
# ClickHouse query functions
# Dependencies: clickhouse-driver, sqlalchemy

import os
from typing import List, Dict, Any, Optional
from datetime import datetime

from clickhouse_driver import Client
import structlog

logger = structlog.get_logger()

# ClickHouse connection
def get_client() -> Client:
    """Get ClickHouse client."""
    return Client(
        host=os.getenv("CLICKHOUSE_HOST", "clickhouse"),
        port=int(os.getenv("CLICKHOUSE_PORT", "9000")),
        database=os.getenv("CLICKHOUSE_DB", "llmlens"),
        user=os.getenv("CLICKHOUSE_USER", "llmlens"),
        password=os.getenv("CLICKHOUSE_PASSWORD", "llmlens"),
    )


async def test_connection():
    """Test ClickHouse connection."""
    client = get_client()
    client.execute("SELECT 1")


def get_summary(
    project_id: str,
    start_ts: int,
    end_ts: int,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Get summary metrics for a project.
    
    Args:
        project_id: Project UUID
        start_ts: Start timestamp (unix)
        end_ts: End timestamp (unix)
        model: Optional model filter
    
    Returns:
        Summary metrics dict
    """
    client = get_client()
    
    # Build query
    where_clause = "project_id = %(project_id)s AND created_at >= %(start_ts)s AND created_at <= %(end_ts)s"
    params = {
        "project_id": project_id,
        "start_ts": datetime.fromtimestamp(start_ts),
        "end_ts": datetime.fromtimestamp(end_ts),
    }
    
    if model:
        where_clause += " AND model_name = %(model)s"
        params["model"] = model
    
    # Total cost
    cost_result = client.execute(
        f"SELECT sum(cost_usd) FROM llm_events WHERE {where_clause}",
        params
    )
    total_cost = float(cost_result[0][0]) if cost_result and cost_result[0][0] else 0.0
    
    # Total requests
    count_result = client.execute(
        f"SELECT count() FROM llm_events WHERE {where_clause}",
        params
    )
    total_requests = count_result[0][0] if count_result else 0
    
    # Error rate
    error_result = client.execute(
        f"SELECT countIf(error_type IS NOT NULL) FROM llm_events WHERE {where_clause}",
        params
    )
    error_count = error_result[0][0] if error_result else 0
    error_rate = (error_count / total_requests * 100) if total_requests > 0 else 0.0
    
    # Latency percentiles
    latency_result = client.execute(
        f"SELECT avg(latency_ms), quantile(0.50)(latency_ms), quantile(0.95)(latency_ms), quantile(0.99)(latency_ms) FROM llm_events WHERE {where_clause}",
        params
    )
    if latency_result and latency_result[0][0]:
        avg_latency = float(latency_result[0][0])
        p50_latency = float(latency_result[0][1])
        p95_latency = float(latency_result[0][2])
        p99_latency = float(latency_result[0][3])
    else:
        avg_latency = p50_latency = p95_latency = p99_latency = 0.0
    
    # Quality score
    quality_result = client.execute(
        f"SELECT avg(quality_score) FROM llm_events WHERE {where_clause} AND quality_score IS NOT NULL",
        params
    )
    avg_quality = float(quality_result[0][0]) if quality_result and quality_result[0][0] else None
    
    # Tokens
    tokens_result = client.execute(
        f"SELECT sum(tokens_in), sum(tokens_out) FROM llm_events WHERE {where_clause}",
        params
    )
    total_tokens_in = tokens_result[0][0] if tokens_result and tokens_result[0][0] else 0
    total_tokens_out = tokens_result[0][1] if tokens_result and tokens_result[0][1] else 0
    
    return {
        "total_cost_usd": round(total_cost, 2),
        "total_requests": total_requests,
        "error_rate_pct": round(error_rate, 1),
        "avg_latency_ms": int(avg_latency),
        "p50_latency_ms": int(p50_latency),
        "p95_latency_ms": int(p95_latency),
        "p99_latency_ms": int(p99_latency),
        "avg_quality_score": round(avg_quality, 1) if avg_quality else None,
        "total_tokens_in": total_tokens_in,
        "total_tokens_out": total_tokens_out,
    }


def get_timeseries(
    project_id: str,
    metric: str,
    granularity: str,
    start_ts: int,
    end_ts: int,
) -> List[Dict[str, Any]]:
    """
    Get time series data for a metric.
    
    Args:
        project_id: Project UUID
        metric: Metric name (cost|latency|errors|quality)
        granularity: Granularity (5m|1h|1d)
        start_ts: Start timestamp (unix)
        end_ts: End timestamp (unix)
    
    Returns:
        List of time series data points
    """
    client = get_client()
    
    # Map granularity to interval
    interval_map = {
        "5m": "5 MINUTE",
        "1h": "1 HOUR",
        "1d": "1 DAY",
    }
    interval = interval_map.get(granularity, "1 HOUR")
    
    # Map metric to aggregation
    metric_map = {
        "cost": "sum(cost_usd)",
        "latency": "avg(latency_ms)",
        "errors": "countIf(error_type IS NOT NULL)",
        "quality": "avg(quality_score)",
    }
    aggregation = metric_map.get(metric, "sum(cost_usd)")
    
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    query = f"""
        SELECT toUnixTimestamp(toStartOfInterval(created_at, INTERVAL {interval})) as ts,
               {aggregation} as value
        FROM llm_events
        WHERE project_id = %(project_id)s
          AND created_at >= %(start_ts)s
          AND created_at <= %(end_ts)s
        GROUP BY toStartOfInterval(created_at, INTERVAL {interval})
        ORDER BY ts
    """
    
    result = client.execute(
        query,
        {
            "project_id": project_id,
            "start_ts": start_dt,
            "end_ts": end_dt,
        }
    )
    
    return [{"ts": int(row[0]), "value": float(row[1]) if row[1] else 0.0} for row in result]


def get_recent_events(
    project_id: str,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Get recent events for a project."""
    client = get_client()
    
    result = client.execute(
        """
        SELECT event_id, model_name, latency_ms, cost_usd, quality_score, error_type, created_at
        FROM llm_events
        WHERE project_id = %(project_id)s
        ORDER BY created_at DESC
        LIMIT %(limit)s
        """,
        {"project_id": project_id, "limit": limit}
    )
    
    events = []
    for row in result:
        events.append({
            "event_id": str(row[0]),
            "model": row[1],
            "latency_ms": row[2],
            "cost_usd": float(row[3]) if row[3] else 0.0,
            "quality_score": float(row[4]) if row[4] else None,
            "error_type": row[5],
            "created_at": row[6].isoformat() if row[6] else None,
        })
    
    return events
