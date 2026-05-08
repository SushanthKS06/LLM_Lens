# llm_lens/cost.py
# Cost calculation by model using exact pricing from spec
# Dependencies: None (pure Python)

from typing import Optional, Dict

# Exact pricing per token as specified in the requirements
MODEL_PRICING: Dict[str, Dict[str, float]] = {
    # GPT models
    "gpt-4o": {"input": 0.000005, "output": 0.000015},
    "gpt-4-turbo": {"input": 0.00001, "output": 0.00003},
    "gpt-3.5-turbo": {"input": 0.0000005, "output": 0.0000015},
    # Claude models
    "claude-3-5-sonnet": {"input": 0.000003, "output": 0.000015},
    "claude-3-opus": {"input": 0.000015, "output": 0.000075},
    "claude-3-haiku": {"input": 0.00000025, "output": 0.00000125},
    # Gemini models
    "gemini-1.5-pro": {"input": 0.00000125, "output": 0.000005},
    "gemini-1.5-flash": {"input": 0.00000007, "output": 0.00000035},
}

# Normalize model names for matching
MODEL_ALIASES: Dict[str, str] = {
    "gpt-4o": "gpt-4o",
    "gpt-4": "gpt-4o",
    "gpt-4-0613": "gpt-4o",
    "gpt-4-turbo-2024-04-09": "gpt-4-turbo",
    "gpt-4-turbo": "gpt-4-turbo",
    "gpt-3.5-turbo": "gpt-3.5-turbo",
    "gpt-3.5-turbo-0125": "gpt-3.5-turbo",
    "claude-3-5-sonnet-20241022": "claude-3-5-sonnet",
    "claude-3-5-sonnet": "claude-3-5-sonnet",
    "claude-3-opus-20240229": "claude-3-opus",
    "claude-3-opus": "claude-3-opus",
    "claude-3-haiku-20240307": "claude-3-haiku",
    "claude-3-haiku": "claude-3-haiku",
    "gemini-1.5-pro": "gemini-1.5-pro",
    "gemini-1.5-pro-001": "gemini-1.5-pro",
    "gemini-1.5-flash": "gemini-1.5-flash",
    "gemini-1.5-flash-001": "gemini-1.5-flash",
}


def normalize_model_name(model_name: str) -> str:
    """Normalize model name to canonical form."""
    if not model_name:
        return ""
    model_lower = model_name.lower().strip()
    return MODEL_ALIASES.get(model_lower, model_lower)


def calculate_cost(
    model_name: str,
    tokens_in: int,
    tokens_out: int,
) -> Optional[float]:
    """
    Calculate cost in USD for an LLM call.
    
    Args:
        model_name: The model identifier (e.g., "gpt-4o", "claude-3-5-sonnet")
        tokens_in: Number of input tokens
        tokens_out: Number of output tokens
    
    Returns:
        Cost in USD, or None if model is unknown (flag for manual review)
    """
    if not model_name:
        return None
    
    normalized = normalize_model_name(model_name)
    pricing = MODEL_PRICING.get(normalized)
    
    if pricing is None:
        return None
    
    input_cost = tokens_in * pricing["input"]
    output_cost = tokens_out * pricing["output"]
    
    return round(input_cost + output_cost, 6)


def is_known_model(model_name: str) -> bool:
    """Check if a model is in the pricing table."""
    if not model_name:
        return False
    normalized = normalize_model_name(model_name)
    return normalized in MODEL_PRICING
