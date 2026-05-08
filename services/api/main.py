# services/api/main.py
# FastAPI API service - REST endpoints + WebSocket
# Dependencies: fastapi, uvicorn, sqlalchemy, clickhouse-driver, websockets

import os
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

from services.api.routes import metrics, clusters, alerts, prompt_versions, websocket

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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler."""
    logger.info("Starting API service")
    yield
    logger.info("Shutting down API service")


app = FastAPI(
    title="LLM Lens API",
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
    # Check PostgreSQL
    postgres_status = "ok"
    try:
        from services.api.queries.postgres import test_connection
        import asyncio
        asyncio.run(test_connection())
    except Exception:
        postgres_status = "error"
    
    # Check ClickHouse
    clickhouse_status = "ok"
    try:
        from services.api.queries.clickhouse import test_connection
        import asyncio
        asyncio.run(test_connection())
    except Exception:
        clickhouse_status = "error"
    
    # Check Redis
    redis_status = "ok"
    try:
        import redis
        r = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"))
        r.ping()
    except Exception:
        redis_status = "error"
    
    status = "ok" if all(s == "ok" for s in [postgres_status, clickhouse_status, redis_status]) else "degraded"
    
    return {
        "status": status,
        "postgres": postgres_status,
        "clickhouse": clickhouse_status,
        "redis": redis_status,
    }


@app.get("/metrics")
async def metrics_endpoint():
    """Prometheus metrics endpoint."""
    return JSONResponse(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


# Include routers
app.include_router(metrics.router, prefix="/api", tags=["metrics"])
app.include_router(clusters.router, prefix="/api", tags=["clusters"])
app.include_router(alerts.router, prefix="/api", tags=["alerts"])
app.include_router(prompt_versions.router, prefix="/api", tags=["prompt_versions"])
app.include_router(websocket.router, tags=["websocket"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "services.api.main:app",
        host="0.0.0.0",
        port=8001,
        reload=os.getenv("PYTHONUNBUFFERED") == "1",
    )
