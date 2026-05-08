# services/ingestion/auth.py
# API key authentication
# Dependencies: sqlalchemy, bcrypt, python-jose

import os
import hashlib
from typing import Optional
from datetime import datetime

from fastapi import HTTPException, Security, Depends
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select
import bcrypt
import structlog

from db.postgres.models import Project, APIKey

logger = structlog.get_logger()

# Database URL
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+asyncpg://llmlens:llmlens@postgres:5432/llmlens"
)

# Create async engine
_engine = create_async_engine(POSTGRES_URL, echo=False, pool_pre_ping=True)
_async_session_maker = async_sessionmaker(_engine, expire_on_commit=False)

# API key header
api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    async with _async_session_maker() as session:
        yield session


def hash_api_key(key: str) -> str:
    """Hash an API key using SHA-256."""
    return hashlib.sha256(key.encode()).hexdigest()


def verify_bcrypt_hash(plain_key: str, hashed_key: bytes) -> bool:
    """Verify a bcrypt hash against a plain key."""
    return bcrypt.checkpw(hash_api_key(plain_key).encode(), hashed_key)


async def verify_api_key(key: str, db: AsyncSession) -> Project:
    """
    Verify an API key and return the associated project.
    
    Args:
        key: Plain API key (format: lk_xxx or Bearer token)
        db: Database session
    
    Returns:
        Project object
    
    Raises:
        HTTPException: If API key is invalid
    """
    # Extract key from Bearer token if present
    if key.startswith("Bearer "):
        key = key[7:]
    
    # For SDK keys (lk_xxx format), use project_id directly
    if key.startswith("lk_"):
        project_id = key[3:]  # Remove lk_ prefix
        
        # Query project by ID
        result = await db.execute(
            select(Project).where(Project.id == project_id)
        )
        project = result.scalar_one_or_none()
        
        if project is None:
            logger.warning("Invalid project ID in API key", project_id=project_id)
            raise HTTPException(status_code=401, detail="Invalid API key")
        
        return project
    
    # For full API keys, hash and lookup
    key_hash = hash_api_key(key)
    
    # Check api_keys table first
    result = await db.execute(
        select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True)
    )
    api_key_obj = result.scalar_one_or_none()
    
    if api_key_obj:
        # Update last used timestamp
        api_key_obj.last_used_at = datetime.utcnow()
        await db.commit()
        
        # Get project
        result = await db.execute(
            select(Project).where(Project.id == api_key_obj.project_id)
        )
        project = result.scalar_one_or_none()
        
        if project:
            return project
    
    # Check projects table (for legacy keys stored directly)
    result = await db.execute(
        select(Project).where(Project.api_key_hash == key_hash)
    )
    project = result.scalar_one_or_none()
    
    if project is None:
        logger.warning("API key not found", key_hash=key_hash[:8] + "...")
        raise HTTPException(status_code=401, detail="Invalid API key")
    
    return project


async def get_project_from_key(
    authorization: Optional[str] = Security(api_key_header),
    db: AsyncSession = Depends(get_db),
) -> Project:
    """
    FastAPI dependency to get project from API key.
    
    Usage:
        @app.get("/protected")
        async def protected_route(project: Project = Depends(get_project_from_key)):
            ...
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return await verify_api_key(authorization, db)


async def create_project(
    name: str,
    owner_email: str,
    db: AsyncSession,
) -> Project:
    """Create a new project with API key."""
    # Generate API key
    import uuid
    api_key = f"lk_{uuid.uuid4().hex[:16]}"
    key_hash = hash_api_key(api_key)
    
    # Hash for storage (using bcrypt for project table)
    password_hash = bcrypt.hashpw(key_hash.encode(), bcrypt.gensalt(rounds=12)).decode()
    
    project = Project(
        name=name,
        api_key_hash=password_hash,
        owner_email=owner_email,
    )
    
    db.add(project)
    await db.commit()
    await db.refresh(project)
    
    # Create API key entry
    api_key_obj = APIKey(
        project_id=project.id,
        key_hash=hash_api_key(api_key),
        name="default",
    )
    db.add(api_key_obj)
    await db.commit()
    
    logger.info("Project created", project_id=project.id, name=name)
    
    return project, api_key
