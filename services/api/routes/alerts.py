# services/api/routes/alerts.py
# Alerts API routes
# Dependencies: fastapi, sqlalchemy

from typing import Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException, Query, Depends
import structlog

from services.api.queries import postgres

logger = structlog.get_logger()

router = APIRouter()


class CreateAlertRequest(BaseModel):
    """Request body for creating an alert."""
    project_id: str
    metric: str = Field(..., description="Metric: cost_spike | error_rate | quality_drop | latency_p99")
    threshold: float = Field(..., description="Threshold value")
    window_minutes: int = Field(default=60, ge=1, le=1440, description="Window in minutes")
    channel: str = Field(..., description="Channel: slack | email")
    destination: str = Field(..., description="Webhook URL or email address")


class AlertResponse(BaseModel):
    """Response for alert operations."""
    alert_id: str
    status: str


@router.post("/alerts", response_model=AlertResponse)
async def create_alert(
    request: CreateAlertRequest,
):
    """
    Create a new alert configuration.
    """
    valid_metrics = ["cost_spike", "error_rate", "quality_drop", "latency_p99"]
    valid_channels = ["slack", "email"]
    
    if request.metric not in valid_metrics:
        raise HTTPException(status_code=400, detail=f"Invalid metric. Must be one of: {valid_metrics}")
    
    if request.channel not in valid_channels:
        raise HTTPException(status_code=400, detail=f"Invalid channel. Must be one of: {valid_channels}")
    
    try:
        result = await postgres.create_alert_config(
            project_id=request.project_id,
            metric=request.metric,
            threshold=request.threshold,
            window_minutes=request.window_minutes,
            channel=request.channel,
            destination=request.destination,
        )
        return AlertResponse(**result)
    except Exception as e:
        logger.error("Error creating alert", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to create alert")


@router.get("/alerts")
async def get_alerts(
    project_id: str = Query(..., description="Project UUID"),
):
    """
    Get all alert configurations for a project.
    """
    try:
        configs = await postgres.get_alert_configs(project_id)
        return {"alerts": configs}
    except Exception as e:
        logger.error("Error getting alerts", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get alerts")


@router.delete("/alerts/{alert_id}")
async def delete_alert(
    alert_id: str,
    project_id: str = Query(..., description="Project UUID"),
):
    """
    Delete (deactivate) an alert configuration.
    """
    try:
        await postgres.delete_alert_config(alert_id, project_id)
        return {"status": "deleted"}
    except Exception as e:
        logger.error("Error deleting alert", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to delete alert")
