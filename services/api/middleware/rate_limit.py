# services/api/middleware/rate_limit.py
# Rate limiting middleware using Redis token bucket
# Dependencies: fastapi, redis

import os
import time
from typing import Optional

from fastapi import HTTPException, Request
import redis
import structlog

logger = structlog.get_logger()

# Redis URL
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

# Rate limit config
RATE_LIMIT_REQUESTS = 1000  # requests per minute
RATE_LIMIT_WINDOW = 60  # seconds


def get_redis_client() -> redis.Redis:
    """Get Redis client."""
    return redis.from_url(REDIS_URL, decode_responses=True)


async def check_rate_limit(project_id: str) -> bool:
    """
    Check if project has exceeded rate limit using token bucket.
    
    Returns True if allowed, False if rate limited.
    """
    try:
        r = get_redis_client()
        
        key = f"rate_limit:{project_id}"
        
        # Get current count
        current = r.get(key)
        
        if current is None:
            # First request, set count
            r.setex(key, RATE_LIMIT_WINDOW, 1)
            return True
        
        current_count = int(current)
        
        if current_count >= RATE_LIMIT_REQUESTS:
            # Rate limited
            ttl = r.ttl(key)
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={
                    "Retry-After": str(ttl) if ttl > 0 else str(RATE_LIMIT_WINDOW),
                },
            )
        
        # Increment count
        r.incr(key)
        
        return True
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Rate limit check failed", error=str(e))
        # Allow request if rate limiting fails
        return True


async def rate_limit_middleware(request: Request, call_next):
    """Rate limiting middleware."""
    # Skip rate limiting for health checks and metrics
    if request.url.path in ["/health", "/metrics"]:
        return await call_next(request)
    
    # Extract project_id from query params or headers
    project_id = request.query_params.get("project_id")
    
    if not project_id:
        # Try to get from authorization header
        auth = request.headers.get("authorization", "")
        if auth.startswith("lk_"):
            project_id = auth[3:]
    
    if project_id:
        await check_rate_limit(project_id)
    
    response = await call_next(request)
    return response
