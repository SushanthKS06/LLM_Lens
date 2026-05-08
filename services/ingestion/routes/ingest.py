# services/ingestion/routes/ingest.py
# Ingest API routes
# Dependencies: fastapi, pydantic, sqlalchemy

import uuid
import time
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from services.ingestion.auth import get_project_from_key, get_db
from services.ingestion.schemas import (
    IngestPayload,
    IngestBatchPayload,
    IngestResponse,
    IngestBatchResponse,
    ErrorResponse,
)
from services.ingestion.kafka_producer import send_event, send_batch
from services.ingestion.main import (
    EVENTS_RECEIVED,
    EVENTS_PRODUCED,
    REQUEST_COUNT,
)
from db.postgres.models import Project

logger = structlog.get_logger()

router = APIRouter()


def _enrich_event(
    event: IngestPayload,
    project: Project,
) -> dict:
    """Enrich event with server-side data."""
    # Generate event_id if not provided
    event_id = event.event_id or str(uuid.uuid4())
    
    # Compute hashes
    prompt_hash, response_hash = event.compute_hashes()
    
    # Use server timestamp if not provided
    created_at = event.created_at or datetime.utcnow()
    
    # Calculate cost if not provided
    cost_usd = event.cost_usd
    if cost_usd is None:
        from llm_lens.cost import calculate_cost
        cost_usd = calculate_cost(event.model_name, event.tokens_in, event.tokens_out) or 0.0
    
    return {
        "event_id": event_id,
        "project_id": str(project.id),
        "model_name": event.model_name,
        "prompt_hash": prompt_hash,
        "response_hash": response_hash,
        "prompt_text": event.prompt_text,
        "response_text": event.response_text,
        "tokens_in": event.tokens_in,
        "tokens_out": event.tokens_out,
        "latency_ms": event.latency_ms,
        "cost_usd": cost_usd,
        "quality_score": None,
        "error_type": event.error_type,
        "user_id": event.user_id,
        "session_id": event.session_id,
        "cluster_id": None,
        "custom_tags": event.custom_tags,
        "created_at": created_at.isoformat(),
    }


@router.post(
    "/ingest",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid request"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        429: {"model": ErrorResponse, "description": "Rate limited"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
    },
)
async def ingest_event(
    payload: IngestPayload,
    background_tasks: BackgroundTasks,
    project: Project = Depends(get_project_from_key),
    db: AsyncSession = Depends(get_db),
):
    """
    Ingest a single LLM event.
    
    The event is validated, enriched with server-side data (event_id, hashes, cost),
    and produced to the Kafka topic `llm.calls`.
    """
    try:
        # Increment received counter
        EVENTS_RECEIVED.inc()
        
        # Enrich event
        event_data = _enrich_event(payload, project)
        
        # Send to Kafka
        success = await send_event("llm.calls", event_data)
        
        if not success:
            REQUEST_COUNT.labels(method="POST", endpoint="/ingest", status="500").inc()
            raise HTTPException(
                status_code=500,
                detail="Failed to queue event",
            )
        
        # Increment produced counter
        EVENTS_PRODUCED.inc()
        
        REQUEST_COUNT.labels(method="POST", endpoint="/ingest", status="201").inc()
        
        return IngestResponse(
            event_id=event_data["event_id"],
            status="accepted",
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Error ingesting event",
            error=str(e),
            error_type=type(e).__name__,
        )
        REQUEST_COUNT.labels(method="POST", endpoint="/ingest", status="500").inc()
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post(
    "/ingest/batch",
    response_model=IngestBatchResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid request"},
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        429: {"model": ErrorResponse, "description": "Rate limited"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
    },
)
async def ingest_batch(
    payload: IngestBatchPayload,
    project: Project = Depends(get_project_from_key),
    db: AsyncSession = Depends(get_db),
):
    """
    Ingest a batch of LLM events (max 500).
    
    Each event is validated, enriched, and produced to Kafka.
    Returns the list of event IDs and count of accepted events.
    """
    try:
        # Increment received counter
        EVENTS_RECEIVED.inc(len(payload.events))
        
        # Process each event
        event_ids = []
        events_to_send = []
        
        for event in payload.events:
            event_data = _enrich_event(event, project)
            event_ids.append(event_data["event_id"])
            events_to_send.append(event_data)
        
        # Send batch to Kafka
        sent_count = await send_batch("llm.calls", events_to_send)
        
        # Increment produced counter
        EVENTS_PRODUCED.inc(sent_count)
        
        REQUEST_COUNT.labels(method="POST", endpoint="/ingest/batch", status="201").inc()
        
        return IngestBatchResponse(
            event_ids=event_ids[:sent_count],
            accepted=sent_count,
            status="accepted",
        )
        
    except Exception as e:
        logger.error(
            "Error ingesting batch",
            error=str(e),
            error_type=type(e).__name__,
        )
        REQUEST_COUNT.labels(method="POST", endpoint="/ingest/batch", status="500").inc()
        raise HTTPException(status_code=500, detail="Internal server error")
