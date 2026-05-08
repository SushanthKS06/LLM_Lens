# services/workers/alert_worker.py
# Alert worker - checks thresholds and fires notifications
# Dependencies: sqlalchemy, httpx, aiosmtp

import os
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, text
import structlog

from services.workers.celery_app import celery_app

logger = structlog.get_logger()

# Database URL
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+asyncpg://llmlens:llmlens@postgres:5432/llmlens"
)

# Notification config
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", "alerts@yourapp.com")

# Prometheus metrics
alert_fires_total = 0


def get_alert_fires_total() -> int:
    """Get total alert fires count."""
    return alert_fires_total


@celery_app.task(bind=True, name="services.workers.alert_worker.check_alerts")
def check_alerts(self) -> Dict[str, Any]:
    """
    Check all active alert configs and fire if thresholds exceeded.
    
    Returns:
        Dict with alert check results
    """
    import asyncio
    
    try:
        # Fetch active alert configs
        alert_configs = asyncio.run(_fetch_alert_configs())
        
        if not alert_configs:
            return {"status": "no_alerts_configured"}
        
        # Check each alert
        fired_count = 0
        results = []
        
        for config in alert_configs:
            try:
                # Get current metric value
                metric_value = asyncio.run(_get_metric_value(config))
                
                if metric_value is None:
                    continue
                
                # Check threshold
                should_fire = _should_fire(config["metric"], metric_value, config["threshold"])
                
                if should_fire:
                    # Fire alert
                    asyncio.run(_fire_alert(config, metric_value))
                    fired_count += 1
                    
                    results.append({
                        "alert_id": str(config["id"]),
                        "metric": config["metric"],
                        "value": metric_value,
                        "threshold": config["threshold"],
                        "fired": True,
                    })
                    
                    # Update Prometheus counter
                    global alert_fires_total
                    alert_fires_total += 1
                else:
                    results.append({
                        "alert_id": str(config["id"]),
                        "metric": config["metric"],
                        "value": metric_value,
                        "threshold": config["threshold"],
                        "fired": False,
                    })
                    
            except Exception as e:
                logger.error(
                    "Error checking alert",
                    alert_id=str(config["id"]),
                    error=str(e),
                )
        
        return {
            "status": "completed",
            "alerts_checked": len(alert_configs),
            "alerts_fired": fired_count,
            "results": results,
        }
        
    except Exception as e:
        logger.error("Alert check failed", error=str(e), error_type=type(e).__name__)
        raise


def _should_fire(metric: str, value: float, threshold: float) -> bool:
    """Determine if alert should fire based on metric type."""
    if metric == "cost_spike":
        # Fire if cost exceeds threshold
        return value > threshold
    elif metric == "error_rate":
        # Fire if error rate exceeds threshold (percentage)
        return value > threshold
    elif metric == "quality_drop":
        # Fire if quality drops below threshold
        return value < threshold
    elif metric == "latency_p99":
        # Fire if p99 latency exceeds threshold (ms)
        return value > threshold
    
    return False


async def _fetch_alert_configs() -> List[Dict[str, Any]]:
    """Fetch active alert configurations."""
    engine = create_async_engine(POSTGRES_URL, echo=False)
    async_session_maker = async_sessionmaker(engine, expire_on_commit=False)
    
    async with async_session_maker() as session:
        result = await session.execute(
            text("""
                SELECT id, project_id, metric, threshold, window_minutes, channel, destination
                FROM alert_configs
                WHERE is_active = true
            """)
        )
        
        rows = result.fetchall()
        
        configs = []
        for row in rows:
            configs.append({
                "id": row[0],
                "project_id": str(row[1]),
                "metric": row[2],
                "threshold": row[3],
                "window_minutes": row[4],
                "channel": row[5],
                "destination": row[6],
            })
        
        return configs


async def _get_metric_value(config: Dict[str, Any]) -> Optional[float]:
    """Get current metric value from ClickHouse."""
    from clickhouse_driver import Client
    
    clickhouse_host = os.getenv("CLICKHOUSE_HOST", "clickhouse")
    clickhouse_port = int(os.getenv("CLICKHOUSE_PORT", "9000"))
    clickhouse_db = os.getenv("CLICKHOUSE_DB", "llmlens")
    clickhouse_user = os.getenv("CLICKHOUSE_USER", "llmlens")
    clickhouse_password = os.getenv("CLICKHOUSE_PASSWORD", "llmlens")
    
    client = Client(
        host=clickhouse_host,
        port=clickhouse_port,
        database=clickhouse_db,
        user=clickhouse_user,
        password=clickhouse_password,
    )
    
    project_id = config["project_id"]
    window_minutes = config["window_minutes"]
    metric = config["metric"]
    
    if metric == "cost_spike":
        result = client.execute("""
            SELECT sum(cost_usd)
            FROM llm_events
            WHERE project_id = %(project_id)s
              AND created_at >= now() - INTERVAL %(window)s MINUTE
        """, {"project_id": project_id, "window": window_minutes})
        return float(result[0][0]) if result and result[0][0] else 0.0
    
    elif metric == "error_rate":
        result = client.execute("""
            SELECT countIf(error_type IS NOT NULL) / count() * 100
            FROM llm_events
            WHERE project_id = %(project_id)s
              AND created_at >= now() - INTERVAL %(window)s MINUTE
        """, {"project_id": project_id, "window": window_minutes})
        return float(result[0][0]) if result and result[0][0] else 0.0
    
    elif metric == "quality_drop":
        result = client.execute("""
            SELECT avg(quality_score)
            FROM llm_events
            WHERE project_id = %(project_id)s
              AND created_at >= now() - INTERVAL %(window)s MINUTE
              AND quality_score IS NOT NULL
        """, {"project_id": project_id, "window": window_minutes})
        return float(result[0][0]) if result and result[0][0] else None
    
    elif metric == "latency_p99":
        result = client.execute("""
            SELECT quantile(0.99)(latency_ms)
            FROM llm_events
            WHERE project_id = %(project_id)s
              AND created_at >= now() - INTERVAL %(window)s MINUTE
        """, {"project_id": project_id, "window": window_minutes})
        return float(result[0][0]) if result and result[0][0] else None
    
    return None


async def _fire_alert(config: Dict[str, Any], current_value: float):
    """Fire alert notification."""
    channel = config["channel"]
    destination = config["destination"]
    
    message = _format_alert_message(config, current_value)
    
    if channel == "slack":
        await _send_slack_alert(destination, message)
    elif channel == "email":
        await _send_email_alert(destination, message)
    
    logger.info(
        "Alert fired",
        alert_id=str(config["id"]),
        metric=config["metric"],
        value=current_value,
        threshold=config["threshold"],
    )


def _format_alert_message(config: Dict[str, Any], current_value: float) -> str:
    """Format alert message."""
    metric = config["metric"]
    threshold = config["threshold"]
    
    if metric == "cost_spike":
        return f"🚨 Cost Alert: ${current_value:.2f} spent in last {config['window_minutes']}min (threshold: ${threshold})"
    elif metric == "error_rate":
        return f"🚨 Error Rate Alert: {current_value:.1f}% errors in last {config['window_minutes']}min (threshold: {threshold}%)"
    elif metric == "quality_drop":
        return f"🚨 Quality Alert: Avg quality score {current_value:.1f} in last {config['window_minutes']}min (threshold: {threshold})"
    elif metric == "latency_p99":
        return f"🚨 Latency Alert: P99 latency {current_value:.0f}ms in last {config['window_minutes']}min (threshold: {threshold}ms)"
    
    return f"🚨 Alert: {metric} = {current_value} (threshold: {threshold})"


async def _send_slack_alert(webhook_url: str, message: str):
    """Send Slack webhook alert."""
    import httpx
    
    if not webhook_url:
        return
    
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                webhook_url,
                json={"text": message},
                timeout=10.0,
            )
    except Exception as e:
        logger.error("Failed to send Slack alert", error=str(e))


async def _send_email_alert(destination: str, message: str):
    """Send email alert."""
    # In production, use aiosmtplib or similar
    logger.info("Email alert would be sent", to=destination, message=message)
