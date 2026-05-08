# services/api/queries/postgres.py
# PostgreSQL query functions
# Dependencies: sqlalchemy, asyncpg

import os
import json
from typing import List, Dict, Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, text
import structlog

logger = structlog.get_logger()

# Database URL
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+asyncpg://llmlens:llmlens@postgres:5432/llmlens"
)

_engine = create_async_engine(POSTGRES_URL, echo=False, pool_pre_ping=True)
_async_session_maker = async_sessionmaker(_engine, expire_on_commit=False)


async def test_connection():
    """Test PostgreSQL connection."""
    async with _async_session_maker() as session:
        await session.execute(text("SELECT 1"))


async def get_clusters(
    project_id: str,
    limit: int = 20,
    severity: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Get clusters for a project."""
    async with _async_session_maker() as session:
        query = """
            SELECT cluster_id, label, failure_type, severity, count, avg_quality_score, sample_prompts
            FROM clusters
            WHERE project_id = :project_id
        """
        
        if severity:
            query += " AND severity = :severity"
        
        query += " ORDER BY count DESC LIMIT :limit"
        
        result = await session.execute(
            text(query),
            {"project_id": project_id, "severity": severity, "limit": limit}
        )
        
        clusters = []
        for row in result:
            clusters.append({
                "cluster_id": row[0],
                "label": row[1],
                "failure_type": row[2],
                "severity": row[3],
                "count": row[4],
                "avg_quality_score": float(row[5]) if row[5] else None,
                "sample_prompts": json.loads(row[6]) if row[6] else [],
            })
        
        return clusters


async def get_prompt_versions(
    project_id: str,
) -> List[Dict[str, Any]]:
    """Get prompt versions for a project."""
    async with _async_session_maker() as session:
        result = await session.execute(
            text("""
                SELECT id, version_hash, prompt_text, similarity_to_prev, avg_quality_score, created_at
                FROM prompt_versions
                WHERE project_id = :project_id
                ORDER BY created_at DESC
                LIMIT 50
            """),
            {"project_id": project_id}
        )
        
        versions = []
        for row in result:
            versions.append({
                "id": str(row[0]),
                "version_hash": row[1],
                "prompt_text": row[2][:200] + "..." if row[2] and len(row[2]) > 200 else row[2],
                "similarity_to_prev": float(row[3]) if row[3] else None,
                "avg_quality_score": float(row[4]) if row[4] else None,
                "created_at": row[5].isoformat() if row[5] else None,
            })
        
        return versions


async def get_alert_configs(
    project_id: str,
) -> List[Dict[str, Any]]:
    """Get alert configs for a project."""
    async with _async_session_maker() as session:
        result = await session.execute(
            text("""
                SELECT id, metric, threshold, window_minutes, channel, destination, is_active, created_at
                FROM alert_configs
                WHERE project_id = :project_id
                ORDER BY created_at DESC
            """),
            {"project_id": project_id}
        )
        
        configs = []
        for row in result:
            configs.append({
                "id": str(row[0]),
                "metric": row[1],
                "threshold": float(row[2]),
                "window_minutes": row[3],
                "channel": row[4],
                "destination": row[5],
                "is_active": row[6],
                "created_at": row[7].isoformat() if row[7] else None,
            })
        
        return configs


async def create_alert_config(
    project_id: str,
    metric: str,
    threshold: float,
    window_minutes: int,
    channel: str,
    destination: str,
) -> Dict[str, Any]:
    """Create a new alert config."""
    async with _async_session_maker() as session:
        result = await session.execute(
            text("""
                INSERT INTO alert_configs (project_id, metric, threshold, window_minutes, channel, destination)
                VALUES (:project_id, :metric, :threshold, :window_minutes, :channel, :destination)
                RETURNING id
            """),
            {
                "project_id": project_id,
                "metric": metric,
                "threshold": threshold,
                "window_minutes": window_minutes,
                "channel": channel,
                "destination": destination,
            }
        )
        
        row = result.fetchone()
        await session.commit()
        
        return {"alert_id": str(row[0]) if row else None, "status": "created"}


async def delete_alert_config(
    alert_id: str,
    project_id: str,
) -> bool:
    """Delete (deactivate) an alert config."""
    async with _async_session_maker() as session:
        result = await session.execute(
            text("""
                UPDATE alert_configs
                SET is_active = false
                WHERE id = :alert_id AND project_id = :project_id
            """),
            {"alert_id": alert_id, "project_id": project_id}
        )
        
        await session.commit()
        return True


async def create_prompt_version(
    project_id: str,
    version_hash: str,
    prompt_text: str,
    similarity_to_prev: Optional[float] = None,
) -> str:
    """Create a new prompt version."""
    async with _async_session_maker() as session:
        result = await session.execute(
            text("""
                INSERT INTO prompt_versions (project_id, version_hash, prompt_text, similarity_to_prev)
                VALUES (:project_id, :version_hash, :prompt_text, :similarity_to_prev)
                RETURNING id
            """),
            {
                "project_id": project_id,
                "version_hash": version_hash,
                "prompt_text": prompt_text,
                "similarity_to_prev": similarity_to_prev,
            }
        )
        
        row = result.fetchone()
        await session.commit()
        
        return str(row[0]) if row else None
