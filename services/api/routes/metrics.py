# services/api/routes/metrics.py
# Metrics API routes
# Dependencies: fastapi, clickhouse-driver

from typing import Optional
from fastapi import APIRouter, HTTPException, Query
import structlog

from services.api.queries import clickhouse

logger = structlog.get_logger()

router = APIRouter()


@router.get("/metrics/summary")
async def get_metrics_summary(
    project_id: str = Query(..., description="Project UUID"),
    start_ts: int = Query(..., description="Start timestamp (unix)"),
    end_ts: int = Query(..., description="End timestamp (unix)"),
    model: Optional[str] = Query(None, description="Optional model filter"),
):
    """
    Get summary metrics for a project.
    
    Returns total cost, requests, error rate, latency percentiles, quality score, and token counts.
    """
    try:
        result = clickhouse.get_summary(
            project_id=project_id,
            start_ts=start_ts,
            end_ts=end_ts,
            model=model,
        )
        return result
    except Exception as e:
        logger.error("Error getting metrics summary", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get metrics")


@router.get("/metrics/timeseries")
async def get_metrics_timeseries(
    project_id: str = Query(..., description="Project UUID"),
    metric: str = Query(..., description="Metric (cost|latency|errors|quality)"),
    granularity: str = Query(..., description="Granularity (5m|1h|1d)"),
    start_ts: int = Query(..., description="Start timestamp (unix)"),
    end_ts: int = Query(..., description="End timestamp (unix)"),
):
    """
    Get time series data for a metric.
    
    Returns data points at the specified granularity.
    """
    valid_metrics = ["cost", "latency", "errors", "quality"]
    valid_granularities = ["5m", "1h", "1d"]
    
    if metric not in valid_metrics:
        raise HTTPException(status_code=400, detail=f"Invalid metric. Must be one of: {valid_metrics}")
    
    if granularity not in valid_granularities:
        raise HTTPException(status_code=400, detail=f"Invalid granularity. Must be one of: {valid_granularities}")
    
    try:
        result = clickhouse.get_timeseries(
            project_id=project_id,
            metric=metric,
            granularity=granularity,
            start_ts=start_ts,
            end_ts=end_ts,
        )
        return {"data": result}
    except Exception as e:
        logger.error("Error getting timeseries", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get timeseries data")
