# services/api/routes/prompt_versions.py
# Prompt versions API routes
# Dependencies: fastapi, sqlalchemy

from fastapi import APIRouter, HTTPException, Query
import structlog

from services.api.queries import postgres

logger = structlog.get_logger()

router = APIRouter()


@router.get("/prompt-versions")
async def get_prompt_versions(
    project_id: str = Query(..., description="Project UUID"),
):
    """
    Get prompt version history for a project.
    
    Returns versions with hashes, similarity scores, and quality scores.
    """
    try:
        versions = await postgres.get_prompt_versions(project_id)
        return {"prompt_versions": versions}
    except Exception as e:
        logger.error("Error getting prompt versions", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get prompt versions")
