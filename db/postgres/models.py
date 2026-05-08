# db/postgres/models.py
# SQLAlchemy models for PostgreSQL
# Dependencies: sqlalchemy, asyncpg, pgvector

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Column, String, Text, Float, Integer, Boolean, DateTime,
    ForeignKey, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(AsyncAttrs):
    """Base class for all models."""
    pass


class Project(Base):
    """Project table - each project has its own API key."""
    __tablename__ = "projects"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    api_key_hash = Column(Text, nullable=False, unique=True, index=True)
    owner_email = Column(Text, nullable=False)
    plan = Column(Text, default="free")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    # Relationships
    api_keys = relationship("APIKey", back_populates="project", cascade="all, delete-orphan")
    alert_configs = relationship("AlertConfig", back_populates="project", cascade="all, delete-orphan")
    prompt_versions = relationship("PromptVersion", back_populates="project", cascade="all, delete-orphan")
    response_embeddings = relationship("ResponseEmbedding", back_populates="project", cascade="all, delete-orphan")
    clusters = relationship("Cluster", back_populates="project", cascade="all, delete-orphan")


class APIKey(Base):
    """API keys for project access."""
    __tablename__ = "api_keys"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    key_hash = Column(Text, nullable=False, unique=True, index=True)
    name = Column(Text, nullable=True)  # e.g., "production", "staging"
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    project = relationship("Project", back_populates="api_keys")


class AlertConfig(Base):
    """Alert configuration for projects."""
    __tablename__ = "alert_configs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    metric = Column(Text, nullable=False)  # 'cost_spike' | 'error_rate' | 'quality_drop' | 'latency_p99'
    threshold = Column(Float, nullable=False)
    window_minutes = Column(Integer, default=60)
    channel = Column(Text, nullable=False)  # 'slack' | 'email'
    destination = Column(Text, nullable=False)  # webhook URL or email address
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="alert_configs")
    
    __table_args__ = (
        Index("idx_alert_configs_project_active", "project_id", "is_active"),
    )


class PromptVersion(Base):
    """Prompt version history."""
    __tablename__ = "prompt_versions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    version_hash = Column(Text, nullable=False, index=True)
    prompt_text = Column(Text, nullable=False)
    similarity_to_prev = Column(Float, nullable=True)  # cosine similarity to previous version
    avg_quality_score = Column(Float, nullable=True)  # populated after 100+ samples
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="prompt_versions")
    
    __table_args__ = (
        Index("idx_prompt_versions_project_created", "project_id", "created_at"),
    )


class ResponseEmbedding(Base):
    """Response embeddings stored in pgvector."""
    __tablename__ = "response_embeddings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    embedding = Column("embedding", None, nullable=False)  # vector(384) - set by dialect
    cluster_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="response_embeddings")
    
    __table_args__ = (
        Index("idx_response_embeddings_project_cluster", "project_id", "cluster_id"),
        Index("idx_response_embeddings_event_id", "event_id"),
    )


class Cluster(Base):
    """Cluster metadata for failure analysis."""
    __tablename__ = "clusters"
    
    cluster_id = Column(Integer, primary_key=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    label = Column(Text, nullable=False)
    failure_type = Column(Text, nullable=False)  # 'refusal' | 'hallucination' | 'off_topic' | 'low_quality' | 'good_responses' | 'error'
    severity = Column(Text, nullable=False)  # 'critical' | 'warning' | 'info'
    count = Column(Integer, default=0)
    avg_quality_score = Column(Float, nullable=True)
    sample_prompts = Column(Text, nullable=True)  # JSON array of sample prompts
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="clusters")
    
    __table_args__ = (
        Index("idx_clusters_project_severity", "project_id", "severity"),
    )


class User(Base):
    """User accounts for dashboard access."""
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(Text, nullable=False, unique=True, index=True)
    password_hash = Column(Text, nullable=False)
    name = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
