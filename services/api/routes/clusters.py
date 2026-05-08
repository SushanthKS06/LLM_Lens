# services/api/routes/clusters.py
# Clusters API routes
# Dependencies: fastapi, sqlalchemy

from typing import Optional
from fastapi import APIRouter, HTTPException, Query
import structlog

from services.api.queries import postgres

logger = structlog.get_logger()

router = APIRouter()


@router.get("/clusters")
async def get_clusters(
    project_id: str = Query(..., description="Project UUID"),
    limit: int = Query(20, ge=1, le=100, description="Max clusters to return"),
    severity: Optional[str] = Query(None, description="Filter by severity (critical|warning|info)"),
):
    """
    Get failure clusters for a project.
    
    Returns clusters with labels, failure types, severity, counts, and sample prompts.
    """
    valid_severities = ["critical", "warning", "info"]
    
    if severity and severity not in valid_severities:
        raise HTTPException(status_code=400, detail=f"Invalid severity. Must be one of: {valid_severities}")
    
    try:
        clusters = await postgres.get_clusters(
            project_id=project_id,
            limit=limit,
            severity=severity,
        )
        
        # Get sample prompts for each cluster
        for cluster in clusters:
            # In a real implementation, we'd fetch actual sample prompts
            cluster["sample_prompts"] = cluster.get("sample_prompts", [])
        
        return {"clusters": clusters}
    except Exception as e:
        logger.error("Error getting clusters", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get clusters")
