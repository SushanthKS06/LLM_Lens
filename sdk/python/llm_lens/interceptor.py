# llm_lens/interceptor.py
# Decorator + context manager for intercepting LLM calls
# Dependencies: llm_lens.types, llm_lens.cost, llm_lens.sender

import functools
import time
import logging
from typing import Optional, Dict, Any, Callable, TypeVar, Awaitable
from contextlib import contextmanager

from llm_lens.types import LLMEvent
from llm_lens import cost as cost_module

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Global sender instance (set by init())
_sender: Optional[Any] = None
_project_id: str = ""


def init(api_key: str, endpoint: str = "http://localhost:8000/v1/ingest"):
    """Initialize the SDK with API key and endpoint."""
    global _sender, _project_id
    from llm_lens.sender import AsyncBatchSender
    
    # Extract project_id from api_key (format: lk_xxx)
    if api_key.startswith("lk_"):
        _project_id = api_key[3:]
    else:
        _project_id = api_key
    
    _sender = AsyncBatchSender(endpoint=endpoint, api_key=api_key)
    _sender.start()
    logger.info(f"LLM Lens initialized with project_id: {_project_id}")


def set_sender(sender: Any):
    """Set the global sender instance (for testing)."""
    global _sender
    _sender = sender


def get_sender() -> Optional[Any]:
    """Get the global sender instance."""
    return _sender


def get_project_id() -> str:
    """Get the current project ID."""
    return _project_id


def _extract_openai_fields(response: Any, model_name: str) -> Dict[str, Any]:
    """Extract fields from OpenAI response."""
    try:
        usage = response.usage
        tokens_in = usage.prompt_tokens if usage else 0
        tokens_out = usage.completion_tokens if usage else 0
    except (AttributeError, TypeError):
        tokens_in = 0
        tokens_out = 0
    
    try:
        response_text = response.choices[0].message.content or ""
        if response_text is None:
            response_text = ""
    except (AttributeError, TypeError, IndexError):
        response_text = ""
    
    return {
        "model_name": model_name or response.model if hasattr(response, 'model') else "",
        "response_text": response_text,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def _extract_anthropic_fields(response: Any, model_name: str) -> Dict[str, Any]:
    """Extract fields from Anthropic response."""
    try:
        usage = response.usage
        tokens_in = usage.input_tokens if usage else 0
        tokens_out = usage.output_tokens if usage else 0
    except (AttributeError, TypeError):
        tokens_in = 0
        tokens_out = 0
    
    try:
        response_text = response.content[0].text if response.content else ""
        if response_text is None:
            response_text = ""
    except (AttributeError, TypeError, IndexError):
        response_text = ""
    
    return {
        "model_name": model_name or response.model if hasattr(response, 'model') else "",
        "response_text": response_text,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def _extract_gemini_fields(response: Any, model_name: str) -> Dict[str, Any]:
    """Extract fields from Google Gemini response."""
    try:
        usage = response.usage_metadata
        tokens_in = usage.prompt_token_count if usage else 0
        tokens_out = usage.candidates_token_count if usage else 0
    except (AttributeError, TypeError):
        tokens_in = 0
        tokens_out = 0
    
    try:
        response_text = response.text if hasattr(response, 'text') else ""
        if response_text is None:
            response_text = ""
    except (AttributeError, TypeError):
        response_text = ""
    
    return {
        "model_name": model_name or "",
        "response_text": response_text,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def _extract_provider(response: Any) -> str:
    """Detect which provider the response is from."""
    response_type = type(response).__module__ or ""
    if "openai" in response_type:
        return "openai"
    elif "anthropic" in response_type:
        return "anthropic"
    elif "google" in response_type:
        return "gemini"
    return "unknown"


def _extract_fields(response: Any, model_name: str) -> Dict[str, Any]:
    """Extract common fields from LLM response based on provider."""
    provider = _extract_provider(response)
    
    if provider == "openai":
        return _extract_openai_fields(response, model_name)
    elif provider == "anthropic":
        return _extract_anthropic_fields(response, model_name)
    elif provider == "gemini":
        return _extract_gemini_fields(response, model_name)
    
    # Fallback: try common attributes
    return {
        "model_name": model_name,
        "response_text": str(response)[:1000],
        "tokens_in": 0,
        "tokens_out": 0,
    }


def _extract_prompt_text(args: tuple, kwargs: dict) -> str:
    """Extract prompt text from function arguments."""
    # Try to find messages in kwargs or args
    messages = kwargs.get("messages", [])
    if not messages and args:
        # First positional arg might be messages
        if isinstance(args[0], (list, tuple)):
            messages = args[0]
        elif isinstance(args[0], dict):
            messages = [args[0]]
    
    if messages:
        # Extract text from messages
        prompt_parts = []
        for msg in messages:
            if isinstance(msg, dict):
                content = msg.get("content", "")
                if isinstance(content, str):
                    prompt_parts.append(content)
                elif isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict):
                            prompt_parts.append(item.get("text", ""))
        return "\n".join(prompt_parts)
    
    # Try 'prompt' key
    prompt = kwargs.get("prompt", "")
    if prompt:
        return prompt
    
    return ""


def _extract_model_name(args: tuple, kwargs: dict) -> str:
    """Extract model name from function arguments."""
    # Check kwargs first
    model = kwargs.get("model", "")
    if model:
        return model
    
    # Check first positional arg
    if args and isinstance(args[0], str):
        return args[0]
    
    return ""


def observe(fn: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
    """
    Decorator to observe async LLM function calls.
    
    Usage:
        @observe
        async def call_llm(prompt: str) -> str:
            response = await openai.chat.completions.create(...)
            return response.choices[0].message.content
    """
    @functools.wraps(fn)
    async def wrapper(*args, T, **kwargs):
        start_time = time.perf_counter()
        error_type = None
        response = None
        
        try:
            response = await fn(*args, **kwargs)
            return response
        except Exception as e:
            error_type = type(e).__name__
            raise
        finally:
            try:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                
                # Extract fields from response if available
                model_name = _extract_model_name(args, kwargs)
                prompt_text = _extract_prompt_text(args, kwargs)
                
                extracted = {}
                if response is not None:
                    extracted = _extract_fields(response, model_name)
                
                # Calculate cost
                tokens_in = extracted.get("tokens_in", 0)
                tokens_out = extracted.get("tokens_out", 0)
                cost_usd = cost_module.calculate_cost(
                    extracted.get("model_name", model_name),
                    tokens_in,
                    tokens_out,
                ) or 0.0
                
                event = LLMEvent(
                    project_id=_project_id,
                    model_name=extracted.get("model_name", model_name),
                    prompt_text=prompt_text,
                    response_text=extracted.get("response_text", ""),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    latency_ms=latency_ms,
                    cost_usd=cost_usd,
                    error_type=error_type,
                )
                
                if _sender:
                    _sender.enqueue(event)
            except Exception as e:
                # Never let observer errors affect the user's application
                logger.error(f"LLM Lens observer error: {e}", exc_info=True)
    
    return wrapper


def observe_sync(fn: Callable[..., T]) -> Callable[..., T]:
    """
    Decorator to observe synchronous LLM function calls.
    
    Usage:
        @observe_sync
        def call_llm(prompt: str) -> str:
            response = openai.chat.completions.create(...)
            return response.choices[0].message.content
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start_time = time.perf_counter()
        error_type = None
        response = None
        
        try:
            response = fn(*args, **kwargs)
            return response
        except Exception as e:
            error_type = type(e).__name__
            raise
        finally:
            try:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                
                # Extract fields from response if available
                model_name = _extract_model_name(args, kwargs)
                prompt_text = _extract_prompt_text(args, kwargs)
                
                extracted = {}
                if response is not None:
                    extracted = _extract_fields(response, model_name)
                
                # Calculate cost
                tokens_in = extracted.get("tokens_in", 0)
                tokens_out = extracted.get("tokens_out", 0)
                cost_usd = cost_module.calculate_cost(
                    extracted.get("model_name", model_name),
                    tokens_in,
                    tokens_out,
                ) or 0.0
                
                event = LLMEvent(
                    project_id=_project_id,
                    model_name=extracted.get("model_name", model_name),
                    prompt_text=prompt_text,
                    response_text=extracted.get("response_text", ""),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    latency_ms=latency_ms,
                    cost_usd=cost_usd,
                    error_type=error_type,
                )
                
                if _sender:
                    _sender.enqueue(event)
            except Exception as e:
                # Never let observer errors affect the user's application
                logger.error(f"LLM Lens observer error: {e}", exc_info=True)
    
    return wrapper


@contextmanager
def LLMObserver(
    operation_name: str,
    model_name: str,
    prompt_text: str = "",
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    custom_tags: Optional[Dict[str, str]] = None,
):
    """
    Context manager for manual LLM call tracing.
    
    Usage:
        with LLMObserver("chat", "gpt-4o", prompt_text=prompt) as obs:
            response = openai.chat.completions.create(...)
            obs.set_response(response)
            obs.set_tokens(in_tokens, out_tokens)
    """
    start_time = time.perf_counter()
    event = LLMEvent(
        project_id=_project_id,
        model_name=model_name,
        prompt_text=prompt_text,
        user_id=user_id,
        session_id=session_id,
        custom_tags=custom_tags or {},
    )
    
    class ObserverContext:
        def set_response(self, response: Any):
            """Set the response after the call."""
            extracted = _extract_fields(response, model_name)
            event.response_text = extracted.get("response_text", "")
            event.tokens_in = extracted.get("tokens_in", 0)
            event.tokens_out = extracted.get("tokens_out", 0)
        
        def set_tokens(self, tokens_in: int, tokens_out: int):
            """Manually set token counts."""
            event.tokens_in = tokens_in
            event.tokens_out = tokens_out
        
        def set_error(self, error_type: str):
            """Set error type if the call failed."""
            event.error_type = error_type
        
        def set_custom_tag(self, key: str, value: str):
            """Set a custom tag."""
            event.custom_tags[key] = value
    
    obs = ObserverContext()
    
    try:
        yield obs
    except Exception as e:
        event.error_type = type(e).__name__
        raise
    finally:
        try:
            event.latency_ms = int((time.perf_counter() - start_time) * 1000)
            
            # Calculate cost
            event.cost_usd = cost_module.calculate_cost(
                event.model_name,
                event.tokens_in,
                event.tokens_out,
            ) or 0.0
            
            if _sender:
                _sender.enqueue(event)
        except Exception as e:
            logger.error(f"LLM Lens observer error: {e}", exc_info=True)


def wrap_openai_client(client: Any) -> Any:
    """
    Wrap an OpenAI client to automatically capture all calls.
    
    Usage:
        client = wrap_openai_client(OpenAI())
        # All chat.completions.create calls will be observed
    """
    original_create = client.chat.completions.create
    
    @functools.wraps(original_create)
    def wrapped_create(*args, **kwargs):
        start_time = time.perf_counter()
        error_type = None
        response = None
        
        try:
            response = original_create(*args, **kwargs)
            return response
        except Exception as e:
            error_type = type(e).__name__
            raise
        finally:
            try:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                model_name = kwargs.get("model", "")
                prompt_text = _extract_prompt_text(args, kwargs)
                
                extracted = {}
                if response is not None:
                    extracted = _extract_fields(response, model_name)
                
                tokens_in = extracted.get("tokens_in", 0)
                tokens_out = extracted.get("tokens_out", 0)
                cost_usd = cost_module.calculate_cost(
                    extracted.get("model_name", model_name),
                    tokens_in,
                    tokens_out,
                ) or 0.0
                
                event = LLMEvent(
                    project_id=_project_id,
                    model_name=extracted.get("model_name", model_name),
                    prompt_text=prompt_text,
                    response_text=extracted.get("response_text", ""),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    latency_ms=latency_ms,
                    cost_usd=cost_usd,
                    error_type=error_type,
                )
                
                if _sender:
                    _sender.enqueue(event)
            except Exception as e:
                logger.error(f"LLM Lens OpenAI wrapper error: {e}", exc_info=True)
    
    client.chat.completions.create = wrapped_create
    return client


def wrap_anthropic_client(client: Any) -> Any:
    """
    Wrap an Anthropic client to automatically capture all calls.
    
    Usage:
        client = wrap_anthropic_client(Anthropic())
        # All messages.create calls will be observed
    """
    original_create = client.messages.create
    
    @functools.wraps(original_create)
    def wrapped_create(*args, **kwargs):
        start_time = time.perf_counter()
        error_type = None
        response = None
        
        try:
            response = original_create(*args, **kwargs)
            return response
        except Exception as e:
            error_type = type(e).__name__
            raise
        finally:
            try:
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                model_name = kwargs.get("model", "")
                prompt_text = ""
                if args:
                    messages = args[1] if len(args) > 1 else kwargs.get("messages", [])
                    if isinstance(messages, list):
                        prompt_parts = []
                        for msg in messages:
                            if isinstance(msg, dict):
                                content = msg.get("content", "")
                                if isinstance(content, str):
                                    prompt_parts.append(content)
                        prompt_text = "\n".join(prompt_parts)
                
                extracted = {}
                if response is not None:
                    extracted = _extract_fields(response, model_name)
                
                tokens_in = extracted.get("tokens_in", 0)
                tokens_out = extracted.get("tokens_out", 0)
                cost_usd = cost_module.calculate_cost(
                    extracted.get("model_name", model_name),
                    tokens_in,
                    tokens_out,
                ) or 0.0
                
                event = LLMEvent(
                    project_id=_project_id,
                    model_name=extracted.get("model_name", model_name),
                    prompt_text=prompt_text,
                    response_text=extracted.get("response_text", ""),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    latency_ms=latency_ms,
                    cost_usd=cost_usd,
                    error_type=error_type,
                )
                
                if _sender:
                    _sender.enqueue(event)
            except Exception as e:
                logger.error(f"LLM Lens Anthropic wrapper error: {e}", exc_info=True)
    
    client.messages.create = wrapped_create
    return client
