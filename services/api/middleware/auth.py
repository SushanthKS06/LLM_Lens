# services/api/middleware/auth.py
# Authentication middleware
# Dependencies: fastapi, sqlalchemy, bcrypt

import os
import hashlib
from typing import Optional

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select
import bcrypt
import structlog

from db.postgres.models import Project

logger = structlog.get_logger()

# Database URL
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+asyncpg://llmlens:llmlens@postgres:5432/llmlens"
)

_engine = create_async_engine(POSTGRES_URL, echo=False, pool_pre_ping=True)
_async_session_maker = async_sessionmaker(_engine, expire_on_commit=False)

# API key header
api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


def hash_api_key(key: str) -> str:
    """Hash an API key using SHA-256."""
    return hashlib.sha256(key.encode()).hexdigest()


async def verify_api_key(key: str, db: AsyncSession) -> Optional[Project]:
    """Verify an API key and return the associated project."""
    # Extract key from Bearer token if present
    if key.startswith("Bearer "):
        key = key[7:]
    
    # For SDK keys (lk_xxx format), use project_id directly
    if key.startswith("lk_"):
        project_id = key[3:]
        
        result = await db.execute(
            select(Project).where(Project.id == project_id)
        )
        project = result.scalar_one_or_none()
        
        if project is None:
            return None
        
        return project
    
    # For full API keys, hash and lookup
    key_hash = hash_api_key(key)
    
    result = await db.execute(
        select(Project).where(Project.api_key_hash == key_hash)
    )
    project = result.scalar_one_or_none()
    
    return project


async def get_current_project(
    authorization: Optional[str] = Security(api_key_header),
    db: AsyncSession = None,
) -> Project:
    """FastAPI dependency to get project from API key."""
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if db is None:
        async with _async_session_maker() as session:
            project = await verify_api_key(authorization, session)
    else:
        project = await verify_api_key(authorization, db)
    
    if project is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return project
