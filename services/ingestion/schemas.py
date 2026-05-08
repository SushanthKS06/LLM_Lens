# services/ingestion/schemas.py
# Pydantic schemas for request/response validation
# Dependencies: pydantic

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
import hashlib


class IngestPayload(BaseModel):
    """Payload for a single LLM event."""
    event_id: Optional[str] = None
    model_name: str = Field(..., min_length=1, max_length=100)
    prompt_text: str = Field(default="", max_length=100000)
    response_text: str = Field(default="", max_length=100000)
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    cost_usd: Optional[float] = Field(default=None, ge=0)
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    custom_tags: Dict[str, str] = Field(default_factory=dict)
    error_type: Optional[str] = None
    created_at: Optional[datetime] = None
    
    @field_validator("model_name", mode="before")
    @classmethod
    def normalize_model_name(cls, v):
        """Normalize model name to lowercase."""
        if v:
            return v.lower().strip()
        return v
    
    def compute_hashes(self) -> tuple[str, str]:
        """Compute SHA256 hashes for prompt and response."""
        prompt_hash = hashlib.sha256(self.prompt_text.encode()).hexdigest()
        response_hash = hashlib.sha256(self.response_text.encode()).hexdigest()
        return prompt_hash, response_hash
    
    class Config:
        json_schema_extra = {
            "example": {
                "model_name": "gpt-4o",
                "prompt_text": "What is the capital of France?",
                "response_text": "The capital of France is Paris.",
                "tokens_in": 15,
                "tokens_out": 8,
                "latency_ms": 500,
                "cost_usd": 0.00012,
            }
        }


class IngestBatchPayload(BaseModel):
    """Payload for batch ingestion."""
    events: List[IngestPayload] = Field(..., max_length=500)
    
    class Config:
        json_schema_extra = {
            "example": {
                "events": [
                    {
                        "model_name": "gpt-4o",
                        "prompt_text": "Hello",
                        "response_text": "Hi there!",
                        "tokens_in": 1,
                        "tokens_out": 3,
                        "latency_ms": 200,
                    }
                ]
            }
        }


class IngestResponse(BaseModel):
    """Response for successful ingestion."""
    event_id: str
    status: str = "accepted"
    message: Optional[str] = None


class IngestBatchResponse(BaseModel):
    """Response for successful batch ingestion."""
    event_ids: List[str]
    accepted: int
    status: str = "accepted"


class ErrorResponse(BaseModel):
    """RFC 7807 Problem Details response."""
    type: str
    title: str
    status: int
    detail: str
    instance: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "type": "about:blank",
                "title": "Bad Request",
                "status": 400,
                "detail": "Invalid model_name: must not be empty",
            }
        }
