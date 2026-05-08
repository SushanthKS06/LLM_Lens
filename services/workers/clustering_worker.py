# services/workers/clustering_worker.py
# Clustering worker - UMAP + HDBSCAN for failure clustering
# Dependencies: umap-learn, hdbscan, numpy, sqlalchemy

import os
import json
import logging
import random
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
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

# Clustering parameters
UMAP_PARAMS = {
    "n_neighbors": 15,
    "n_components": 2,
    "metric": "cosine",
    "random_state": 42,
}

HDBSCAN_PARAMS = {
    "min_cluster_size": 10,
    "min_samples": 5,
    "metric": "euclidean",
}

MAX_EMBEDDINGS = 10000

# Cluster labeling prompt
CLUSTER_LABEL_PROMPT = """You are an expert at pattern recognition in AI system failures. Return JSON only.

Here are {n} LLM responses that were automatically grouped together by semantic similarity.
Sample responses (up to 5):
{sample_responses}

Return ONLY:
{{
  "label": <10 words or less describing what these responses have in common>,
  "failure_type": <'refusal' | 'hallucination' | 'off_topic' | 'low_quality' | 'good_responses' | 'error'>,
  "severity": <'critical' | 'warning' | 'info'>
}}"""


@celery_app.task(bind=True, name="services.workers.clustering_worker.run_clustering")
def run_clustering(
    self,
    project_id: str,
) -> Dict[str, Any]:
    """
    Run clustering job for a project.
    
    Args:
        project_id: UUID of the project
    
    Returns:
        Dict with clustering results
    """
    import asyncio
    
    try:
        # Fetch embeddings
        embeddings, event_ids = asyncio.run(_fetch_embeddings(project_id))
        
        if len(embeddings) < HDBSCAN_PARAMS["min_cluster_size"]:
            logger.info(
                "Not enough embeddings for clustering",
                project_id=project_id,
                count=len(embeddings),
            )
            return {"status": "skipped", "reason": "insufficient_data"}
        
        # Run UMAP
        logger.info("Running UMAP dimensionality reduction", count=len(embeddings))
        embedding_array = np.array(embeddings)
        umap_model = _get_umap_model()
        coords = umap_model.fit_transform(embedding_array)
        
        # Run HDBSCAN
        logger.info("Running HDBSCAN clustering")
        clusterer = _get_clusterer()
        labels = clusterer.fit_predict(coords)
        
        # Get unique clusters (excluding noise -1)
        unique_clusters = set(labels) - {-1}
        
        logger.info(
            "Clustering complete",
            project_id=project_id,
            total_points=len(labels),
            num_clusters=len(unique_clusters),
            noise_points=sum(1 for l in labels if l == -1),
        )
        
        # Process each cluster
        results = []
        for cluster_id in unique_clusters:
            cluster_mask = labels == cluster_id
            cluster_event_ids = [event_ids[i] for i in range(len(event_ids)) if labels[i] == cluster_id]
            
            # Get sample responses for labeling
            sample_responses = asyncio.run(_get_sample_responses(cluster_event_ids[:5]))
            
            # Call LLM to label cluster
            label_result = _label_cluster(sample_responses)
            
            if label_result:
                # Store cluster metadata
                asyncio.run(_store_cluster(
                    project_id,
                    cluster_id,
                    label_result["label"],
                    label_result["failure_type"],
                    label_result["severity"],
                    len(cluster_event_ids),
                ))
                
                # Update embeddings with cluster_id
                asyncio.run(_update_embeddings_cluster(cluster_event_ids, cluster_id))
                
                results.append({
                    "cluster_id": cluster_id,
                    "label": label_result["label"],
                    "failure_type": label_result["failure_type"],
                    "severity": label_result["severity"],
                    "count": len(cluster_event_ids),
                })
        
        return {
            "status": "success",
            "project_id": project_id,
            "total_embeddings": len(embeddings),
            "num_clusters": len(unique_clusters),
            "clusters": results,
        }
        
    except Exception as e:
        logger.error(
            "Clustering failed",
            project_id=project_id,
            error=str(e),
            error_type=type(e).__name__,
        )
        raise


def _get_umap_model():
    """Get UMAP model."""
    import umap
    return umap.UMAP(**UMAP_PARAMS)


def _get_clusterer():
    """Get HDBSCAN clusterer."""
    import hdbscan
    return hdbscan.HDBSCAN(**HDBSCAN_PARAMS)


async def _fetch_embeddings(project_id: str) -> Tuple[List[List[float]], List[str]]:
    """Fetch embeddings from pgvector."""
    engine = create_async_engine(POSTGRES_URL, echo=False)
    async_session_maker = async_sessionmaker(engine, expire_on_commit=False)
    
    async with async_session_maker() as session:
        result = await session.execute(
            text("""
                SELECT event_id, embedding::text
                FROM response_embeddings
                WHERE project_id = :project_id
                ORDER BY created_at DESC
                LIMIT :limit
            """),
            {"project_id": project_id, "limit": MAX_EMBEDDINGS}
        )
        
        rows = result.fetchall()
        
        embeddings = []
        event_ids = []
        
        for row in rows:
            # Parse vector string "[x,y,z,...]"
            vector_str = row[1].strip("[]")
            vector = [float(x) for x in vector_str.split(",")]
            
            embeddings.append(vector)
            event_ids.append(str(row[0]))
        
        return embeddings, event_ids


async def _get_sample_responses(event_ids: List[str]) -> List[str]:
    """Get sample responses for cluster labeling."""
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
    
    placeholders = ",".join([f"'{eid}'" for eid in event_ids])
    
    result = client.execute(f"""
        SELECT response_text
        FROM llm_events
        WHERE event_id IN ({placeholders})
        LIMIT 5
    """)
    
    return [row[0][:500] for row in result if row[0]]


def _label_cluster(sample_responses: List[str]) -> Optional[Dict[str, Any]]:
    """Call LLM to label a cluster."""
    import os
    import json
    
    if not sample_responses:
        return None
    
    openai_api_key = os.getenv("OPENAI_API_KEY", "")
    if not openai_api_key:
        logger.warning("No OpenAI API key for cluster labeling")
        return None
    
    try:
        from openai import AsyncOpenAI
        
        prompt = CLUSTER_LABEL_PROMPT.format(
            n=len(sample_responses),
            sample_responses="\n---\n".join(sample_responses),
        )
        
        client = AsyncOpenAI(api_key=openai_api_key)
        
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": "You are an expert at pattern recognition in AI system failures. Return JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
            max_tokens=200,
            response_format={"type": "json_object"},
        )
        
        content = response.choices[0].message.content
        return json.loads(content)
        
    except Exception as e:
        logger.error("Cluster labeling failed", error=str(e))
        return None


async def _store_cluster(
    project_id: str,
    cluster_id: int,
    label: str,
    failure_type: str,
    severity: str,
    count: int,
):
    """Store cluster metadata in PostgreSQL."""
    engine = create_async_engine(POSTGRES_URL, echo=False)
    async_session_maker = async_sessionmaker(engine, expire_on_commit=False)
    
    async with async_session_maker() as session:
        # Check if cluster exists
        result = await session.execute(
            text("""
                SELECT cluster_id FROM clusters
                WHERE project_id = :project_id AND cluster_id = :cluster_id
            """),
            {"project_id": project_id, "cluster_id": cluster_id}
        )
        
        existing = result.fetchone()
        
        if existing:
            # Update
            await session.execute(
                text("""
                    UPDATE clusters
                    SET label = :label, failure_type = :failure_type,
                        severity = :severity, count = :count
                    WHERE project_id = :project_id AND cluster_id = :cluster_id
                """),
                {
                    "project_id": project_id,
                    "cluster_id": cluster_id,
                    "label": label,
                    "failure_type": failure_type,
                    "severity": severity,
                    "count": count,
                }
            )
        else:
            # Insert
            await session.execute(
                text("""
                    INSERT INTO clusters (project_id, cluster_id, label, failure_type, severity, count)
                    VALUES (:project_id, :cluster_id, :label, :failure_type, :severity, :count)
                """),
                {
                    "project_id": project_id,
                    "cluster_id": cluster_id,
                    "label": label,
                    "failure_type": failure_type,
                    "severity": severity,
                    "count": count,
                }
            )
        
        await session.commit()


async def _update_embeddings_cluster(event_ids: List[str], cluster_id: int):
    """Update cluster_id for embeddings."""
    engine = create_async_engine(POSTGRES_URL, echo=False)
    async_session_maker = async_sessionmaker(engine, expire_on_commit=False)
    
    async with async_session_maker() as session:
        for event_id in event_ids:
            await session.execute(
                text("""
                    UPDATE response_embeddings
                    SET cluster_id = :cluster_id
                    WHERE event_id = :event_id
                """),
                {"event_id": event_id, "cluster_id": cluster_id}
            )
        
        await session.commit()
