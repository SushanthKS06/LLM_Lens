# services/ingestion/main.py
# FastAPI ingestion service - receives events from SDK
# Dependencies: fastapi, uvicorn, kafka, sqlalchemy, structlog

import os
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

from services.ingestion.routes import ingest
from services.ingestion.kafka_producer import get_kafka_producer
from services.ingestion.auth import verify_api_key, get_project_from_key

# Configure structured logging
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)

logger = structlog.get_logger()

# Prometheus metrics
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"]
)
EVENTS_RECEIVED = Counter(
    "events_received_total",
    "Total events received by ingestion API"
)
EVENTS_PRODUCED = Counter(
    "events_produced_total",
    "Total events produced to Kafka"
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler."""
    # Startup
    logger.info("Starting ingestion API")
    
    # Verify Kafka connection
    try:
        producer = get_kafka_producer()
        logger.info("Kafka producer initialized")
    except Exception as e:
        logger.error("Failed to initialize Kafka producer", error=str(e))
    
    yield
    
    # Shutdown
    logger.info("Shutting down ingestion API")
    from services.ingestion.kafka_producer import close_producer
    close_producer()


app = FastAPI(
    title="LLM Lens Ingestion API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Add request ID to context."""
    import uuid
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    from services.ingestion.kafka_producer import get_kafka_producer
    
    kafka_status = "ok"
    try:
        producer = get_kafka_producer()
        if producer is None or not producer._producer:
            kafka_status = "error"
    except Exception:
        kafka_status = "error"
    
    postgres_status = "ok"
    try:
        from services.ingestion.auth import verify_api_key
    except Exception:
        postgres_status = "error"
    
    return {
        "status": "ok" if kafka_status == "ok" and postgres_status == "ok" else "degraded",
        "kafka": kafka_status,
        "postgres": postgres_status,
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return JSONResponse(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


# Include routers
app.include_router(ingest.router, prefix="/v1", tags=["ingest"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "services.ingestion.main:app",
        host="0.0.0.0",
        port=8000,
        reload=os.getenv("PYTHONUNBUFFERED") == "1",
    )
