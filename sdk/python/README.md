# llm-lens Python SDK

Open-source observability layer for LLM-powered apps — capture cost, latency, quality metrics with zero config.

## Installation

```bash
pip install llm-lens
```

## Quick Start

```python
from llm_lens import init, observe

# Initialize with your API key
init(api_key="lk_your_key_here")

# Decorate your LLM calls
@observe
async def call_llm(prompt: str) -> str:
    response = await openai.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content
```

## Features

- **Zero-config setup** — 2-line install, works automatically
- **Multi-provider support** — OpenAI, Anthropic, Google Gemini
- **Real-time metrics** — Cost, latency, tokens, error tracking
- **Circuit breaker** — Never blocks your application
- **Async batch sender** — Flushes every 500ms or 50 events

## API Reference

### `init(api_key: str, endpoint: str = "http://localhost:8000/v1/ingest")`

Initialize the SDK with your API key.

### `@observe` / `@observe_sync`

Decorator for async/sync LLM function calls.

### `LLMObserver`

Context manager for manual tracing:

```python
with LLMObserver("chat", "gpt-4o", prompt_text=prompt) as obs:
    response = openai.chat.completions.create(...)
    obs.set_response(response)
```

### `wrap_openai_client(client)` / `wrap_anthropic_client(client)`

Wrap client instances to auto-capture all calls.

## Supported Models

- GPT-4o, GPT-4-turbo, GPT-3.5-turbo
- Claude 3.5 Sonnet, Claude 3 Opus, Claude 3 Haiku
- Gemini 1.5 Pro, Gemini 1.5 Flash

## Development

```bash
cd sdk/python
pip install -e ".[dev]"
pytest
```
