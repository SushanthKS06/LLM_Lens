# services/consumer/event_validator.py
# Event validation and enrichment
# Dependencies: llm_lens.cost

import hashlib
from typing import Dict, Any, Optional
from datetime import datetime

from llm_lens.cost import calculate_cost, is_known_model


def validate_and_enrich(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Validate and enrich an event.
    
    Args:
        event: Raw event dictionary from Kafka
    
    Returns:
        Enriched event or None if invalid
    """
    try:
        # Check required fields
        required_fields = ["event_id", "project_id", "model_name"]
        for field in required_fields:
            if not event.get(field):
                return None
        
        # Compute hashes if not present
        if not event.get("prompt_hash"):
            event["prompt_hash"] = hashlib.sha256(
                event.get("prompt_text", "").encode()
            ).hexdigest()
        
        if not event.get("response_hash"):
            event["response_hash"] = hashlib.sha256(
                event.get("response_text", "").encode()
            ).hexdigest()
        
        # Calculate cost if not present
        if event.get("cost_usd") is None:
            model_name = event.get("model_name", "")
            tokens_in = event.get("tokens_in", 0)
            tokens_out = event.get("tokens_out", 0)
            
            cost_usd = calculate_cost(model_name, tokens_in, tokens_out)
            event["cost_usd"] = cost_usd if cost_usd is not None else 0.0
        
        # Set defaults for optional fields
        event.setdefault("tokens_in", 0)
        event.setdefault("tokens_out", 0)
        event.setdefault("latency_ms", 0)
        event.setdefault("custom_tags", {})
        
        # Ensure created_at is set
        if not event.get("created_at"):
            event["created_at"] = datetime.utcnow().isoformat()
        
        return event
        
    except Exception as e:
        return None


def is_valid_model(model_name: str) -> bool:
    """Check if model name is valid/known."""
    return is_known_model(model_name)
