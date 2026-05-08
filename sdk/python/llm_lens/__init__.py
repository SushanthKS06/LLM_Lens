# llm_lens/__init__.py
# LLM Lens SDK - Real-time observability for LLM-powered apps
# Dependencies: pydantic, httpx, structlog

"""
LLM Lens - Open-source observability layer for LLM-powered apps

Quick start:
    from llm_lens import init, observe
    
    init(api_key="lk_your_key_here")
    
    @observe
    async def call_llm(prompt: str) -> str:
        response = await openai.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content
"""

from llm_lens.types import LLMEvent
from llm_lens import cost
from llm_lens import interceptor

# Public API
__version__ = "0.1.0"

__all__ = [
    "init",
    "observe",
    "observe_sync",
    "LLMObserver",
    "wrap_openai_client",
    "wrap_anthropic_client",
    "LLMEvent",
    "calculate_cost",
    "is_known_model",
    "get_events_ingested",
    "get_events_dropped",
]


def init(api_key: str, endpoint: str = "http://localhost:8000/v1/ingest"):
    """
    Initialize the LLM Lens SDK.
    
    Args:
        api_key: Your LLM Lens API key (format: lk_xxx)
        endpoint: URL of the ingestion API (default: http://localhost:8000/v1/ingest)
    """
    interceptor.init(api_key=api_key, endpoint=endpoint)


def observe(fn):
    """
    Decorator to observe async LLM function calls.
    
    Usage:
        @observe
        async def call_llm(prompt: str) -> str:
            response = await openai.chat.completions.create(...)
            return response.choices[0].message.content
    """
    return interceptor.observe(fn)


def observe_sync(fn):
    """
    Decorator to observe synchronous LLM function calls.
    
    Usage:
        @observe_sync
        def call_llm(prompt: str) -> str:
            response = openai.chat.completions.create(...)
            return response.choices[0].message.content
    """
    return interceptor.observe_sync(fn)


class LLMObserver:
    """
    Context manager for manual LLM call tracing.
    
    Usage:
        with LLMObserver("chat", "gpt-4o", prompt_text=prompt) as obs:
            response = openai.chat.completions.create(...)
            obs.set_response(response)
    """
    
    def __init__(
        self,
        operation_name: str,
        model_name: str,
        prompt_text: str = "",
        user_id: str = None,
        session_id: str = None,
        custom_tags: dict = None,
    ):
        self._ctx = interceptor.LLMObserver(
            operation_name=operation_name,
            model_name=model_name,
            prompt_text=prompt_text,
            user_id=user_id,
            session_id=session_id,
            custom_tags=custom_tags,
        )
    
    def __enter__(self):
        return self._ctx.__enter__()
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        return self._ctx.__exit__(exc_type, exc_val, exc_tb)


def wrap_openai_client(client):
    """
    Wrap an OpenAI client to automatically capture all calls.
    
    Usage:
        client = wrap_openai_client(OpenAI())
        # All chat.completions.create calls will be observed
    """
    return interceptor.wrap_openai_client(client)


def wrap_anthropic_client(client):
    """
    Wrap an Anthropic client to automatically capture all calls.
    
    Usage:
        client = wrap_anthropic_client(Anthropic())
        # All messages.create calls will be observed
    """
    return interceptor.wrap_anthropic_client(client)


def calculate_cost(model_name: str, tokens_in: int, tokens_out: int):
    """
    Calculate cost in USD for an LLM call.
    
    Args:
        model_name: The model identifier (e.g., "gpt-4o", "claude-3-5-sonnet")
        tokens_in: Number of input tokens
        tokens_out: Number of output tokens
    
    Returns:
        Cost in USD, or None if model is unknown
    """
    return cost.calculate_cost(model_name, tokens_in, tokens_out)


def is_known_model(model_name: str) -> bool:
    """Check if a model is in the pricing table."""
    return cost.is_known_model(model_name)


def get_events_ingested() -> int:
    """Get total events ingested."""
    from llm_lens.sender import get_events_ingested as _get
    return _get()


def get_events_dropped() -> int:
    """Get total events dropped."""
    from llm_lens.sender import get_events_dropped as _get
    return _get()
