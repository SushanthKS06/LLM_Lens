# services/workers/embedding_worker.py
# Embedding worker - computes embeddings for LLM responses
# Dependencies: sentence-transformers, sqlalchemy, pgvector

import os
import logging
from typing import Optional, List, Dict, Any
from concurrent.futures import ProcessPoolExecutor
import hashlib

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

# Embedding model
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# Embedding dimension for the model
EMBEDDING_DIMENSION = 384

# Global model cache
_model = None
_executor = None


def _get_model():
    """Get or load the sentence-transformers model."""
    global _model
    
    if _model is None:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model", model=EMBEDDING_MODEL)
        _model = SentenceTransformer(EMBEDDING_MODEL)
        logger.info("Embedding model loaded")
    
    return _model


def _compute_embedding(text: str) -> List[float]:
    """Compute embedding for text using the model."""
    model = _get_model()
    
    # Truncate text if too long (model has max token limit)
    max_chars = 8000
    if len(text) > max_chars:
        text = text[:max_chars]
    
    embedding = model.encode(text, convert_to_numpy=True)
    return embedding.tolist()


def _get_executor():
    """Get or create ProcessPoolExecutor."""
    global _executor
    
    if _executor is None:
        _executor = ProcessPoolExecutor(max_workers=2)
    
    return _executor


@celery_app.task(bind=True, name="services.workers.embedding_worker.embed_response")
def embed_response(
    self,
    event_id: str,
    response_text: str,
    project_id: str,
) -> Dict[str, Any]:
    """
    Compute embedding for an LLM response and store in pgvector.
    
    Args:
        event_id: UUID of the LLM event
        response_text: The LLM response text
        project_id: UUID of the project
    
    Returns:
        Dict with status and embedding_id
    """
    try:
        # Compute embedding
        embedding = _compute_embedding(response_text)
        
        # Store in database
        import asyncio
        result = asyncio.run(_store_embedding(event_id, project_id, embedding))
        
        logger.info(
            "Embedding computed and stored",
            event_id=event_id,
            project_id=project_id,
            embedding_dim=len(embedding),
        )
        
        return {
            "status": "success",
            "event_id": event_id,
            "embedding_id": result.get("id"),
        }
        
    except Exception as e:
        logger.error(
            "Failed to compute embedding",
            event_id=event_id,
            error=str(e),
            error_type=type(e).__name__,
        )
        raise


async def _store_embedding(
    event_id: str,
    project_id: str,
    embedding: List[float],
) -> Dict[str, Any]:
    """Store embedding in PostgreSQL with pgvector."""
    engine = create_async_engine(POSTGRES_URL, echo=False)
    async_session_maker = async_sessionmaker(engine, expire_on_commit=False)
    
    async with async_session_maker() as session:
        # Convert embedding to vector format for pgvector
        embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"
        
        result = await session.execute(
            text("""
                INSERT INTO response_embeddings (event_id, project_id, embedding)
                VALUES (:event_id, :project_id, :embedding::vector)
                RETURNING id
            """),
            {
                "event_id": event_id,
                "project_id": project_id,
                "embedding": embedding_str,
            }
        )
        
        row = result.fetchone()
        await session.commit()
        
        return {"id": str(row[0]) if row else None}


@celery_app.task(bind=True, name="services.workers.embedding_worker.embed_batch")
def embed_batch(
    self,
    events: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compute embeddings for a batch of events.
    
    Args:
        events: List of dicts with event_id, response_text, project_id
    
    Returns:
        Dict with success count
    """
    success_count = 0
    failed_count = 0
    
    for event in events:
        try:
            result = embed_response(
                event["event_id"],
                event["response_text"],
                event["project_id"],
            )
            if result.get("status") == "success":
                success_count += 1
            else:
                failed_count += 1
        except Exception:
            failed_count += 1
    
    return {
        "status": "completed",
        "success_count": success_count,
        "failed_count": failed_count,
    }


def get_embedding_dimension() -> int:
    """Get the embedding dimension for the configured model."""
    return EMBEDDING_DIMENSION
