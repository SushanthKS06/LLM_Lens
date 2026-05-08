# llm_lens/types.py
# Core data types for LLM event capture
# Dependencies: pydantic

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any
import uuid


@dataclass
class LLMEvent:
    """Represents a single LLM call event captured by the SDK."""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    model_name: str = ""
    prompt_text: str = ""
    response_text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    custom_tags: Dict[str, str] = field(default_factory=dict)
    error_type: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "event_id": self.event_id,
            "project_id": self.project_id,
            "model_name": self.model_name,
            "prompt_text": self.prompt_text,
            "response_text": self.response_text,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "custom_tags": self.custom_tags,
            "error_type": self.error_type,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMEvent":
        """Create LLMEvent from dictionary."""
        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        return cls(
            event_id=data.get("event_id", str(uuid.uuid4())),
            project_id=data.get("project_id", ""),
            model_name=data.get("model_name", ""),
            prompt_text=data.get("prompt_text", ""),
            response_text=data.get("response_text", ""),
            tokens_in=data.get("tokens_in", 0),
            tokens_out=data.get("tokens_out", 0),
            latency_ms=data.get("latency_ms", 0),
            cost_usd=data.get("cost_usd", 0.0),
            user_id=data.get("user_id"),
            session_id=data.get("session_id"),
            custom_tags=data.get("custom_tags", {}),
            error_type=data.get("error_type"),
            created_at=created_at or datetime.utcnow(),
        )
