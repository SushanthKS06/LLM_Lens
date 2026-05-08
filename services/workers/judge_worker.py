# services/workers/judge_worker.py
# LLM judge worker - evaluates response quality
# Dependencies: openai, anthropic, sqlalchemy

import os
import json
import logging
from typing import Dict, Any, Optional

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, text, update
import structlog

from services.workers.celery_app import celery_app

logger = structlog.get_logger()

# Database URL
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+asyncpg://llmlens:llmlens@postgres:5432/llmlens"
)

# LLM configuration
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "gpt-4o")
JUDGE_MODEL_FALLBACK = os.getenv("JUDGE_MODEL_FALLBACK", "claude-3-5-sonnet-20241022")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Judge prompt template
JUDGE_SYSTEM_PROMPT = """You are an expert AI output evaluator. You evaluate LLM responses objectively and return structured JSON only. Never add commentary outside the JSON object."""

JUDGE_USER_PROMPT = """Evaluate this LLM response on the following dimensions.

Original prompt: {prompt_text}
Model response: {response_text}
Model used: {model_name}

Return ONLY a JSON object with this exact structure:
{{
  "quality_score": ,
  "helpfulness": ,
  "accuracy_confidence": ,
  "issues": [],
  "reasoning": 
}}

Scoring guide: 5=exceptional, 4=good, 3=adequate, 2=poor, 1=failure/refusal/hallucination"""


def _get_openai_client():
    """Get OpenAI client."""
    from openai import AsyncOpenAI
    return AsyncOpenAI(api_key=OPENAI_API_KEY)


def _get_anthropic_client():
    """Get Anthropic client."""
    from anthropic import AsyncAnthropic
    return AsyncAnthropic(api_key=ANTHROPIC_API_KEY)


async def _call_judge_llm(
    prompt_text: str,
    response_text: str,
    model_name: str,
    use_fallback: bool = False,
) -> Optional[Dict[str, Any]]:
    """Call LLM judge API."""
    
    user_prompt = JUDGE_USER_PROMPT.format(
        prompt_text=prompt_text,
        response_text=response_text,
        model_name=model_name,
    )
    
    if use_fallback and ANTHROPIC_API_KEY:
        # Use Anthropic
        try:
            client = _get_anthropic_client()
            response = await client.messages.create(
                model=JUDGE_MODEL_FALLBACK,
                max_tokens=1000,
                system=JUDGE_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            
            content = response.content[0].text
            return json.loads(content)
            
        except Exception as e:
            logger.error("Anthropic judge call failed", error=str(e))
            return None
    
    elif OPENAI_API_KEY:
        # Use OpenAI
        try:
            client = _get_openai_client()
            response = await client.chat.completions.create(
                model=JUDGE_MODEL if not use_fallback else JUDGE_MODEL_FALLBACK,
                messages=[
                    {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=1000,
                response_format={"type": "json_object"},
            )
            
            content = response.choices[0].message.content
            return json.loads(content)
            
        except Exception as e:
            logger.error("OpenAI judge call failed", error=str(e))
            
            # Try fallback
            if not use_fallback and ANTHROPIC_API_KEY:
                return await _call_judge_llm(prompt_text, response_text, model_name, use_fallback=True)
            
            return None
    
    return None


def _parse_judge_response(response: Dict[str, Any]) -> Dict[str, float]:
    """Parse judge response into scores."""
    return {
        "quality_score": float(response.get("quality_score", 3)),
        "helpfulness": float(response.get("helpfulness", 3)),
        "accuracy_confidence": float(response.get("accuracy_confidence", 3)),
    }


@celery_app.task(bind=True, name="services.workers.judge_worker.judge_response")
def judge_response(
    self,
    event_id: str,
    prompt_text: str,
    response_text: str,
    model_name: str,
) -> Dict[str, Any]:
    """
    Judge an LLM response and update quality score in ClickHouse.
    
    Args:
        event_id: UUID of the LLM event
        prompt_text: The original prompt
        response_text: The LLM response
        model_name: The model used
    
    Returns:
        Dict with quality scores
    """
    import asyncio
    
    try:
        # Call judge LLM
        result = asyncio.run(
            _call_judge_llm(prompt_text, response_text, model_name)
        )
        
        if result is None:
            logger.warning("Judge LLM returned no result", event_id=event_id)
            return {"status": "failed", "error": "judge_unavailable"}
        
        # Parse scores
        scores = _parse_judge_response(result)
        
        # Update ClickHouse
        asyncio.run(_update_clickhouse_quality(event_id, scores["quality_score"]))
        
        logger.info(
            "Response judged",
            event_id=event_id,
            quality_score=scores["quality_score"],
        )
        
        return {
            "status": "success",
            "event_id": event_id,
            "scores": scores,
            "issues": result.get("issues", []),
            "reasoning": result.get("reasoning", ""),
        }
        
    except Exception as e:
        logger.error(
            "Failed to judge response",
            event_id=event_id,
            error=str(e),
            error_type=type(e).__name__,
        )
        return {"status": "failed", "error": str(e)}


async def _update_clickhouse_quality(event_id: str, quality_score: float):
    """Update quality score in ClickHouse."""
    from clickhouse_driver import Client
    
    clickhouse_host = os.getenv("CLICKHOUSE_HOST", "clickhouse")
    clickhouse_port = int(os.getenv("CLICKHOUSE_PORT", "9000"))
    clickhouse_db = os.getenv("CLICKHOUSE_DB", "llmlens")
    clickhouse_user = os.getenv("CLICKHOUSE_USER", "llmlens")
    clickhouse_password = os.getenv("CLICKHOUSE_PASSWORD", "llmlens")
    
    client = Client(
        host=clickhouse_host,
        port=clickhouse_port,
        database=clickhouse_db,
        user=clickhouse_user,
        password=clickhouse_password,
    )
    
    client.execute(
        "ALTER TABLE llm_events UPDATE quality_score = %(score)s WHERE event_id = %(event_id)s",
        {"score": quality_score, "event_id": event_id},
    )


@celery_app.task(bind=True, name="services.workers.judge_worker.judge_batch")
def judge_batch(
    self,
    events: list[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Judge a batch of LLM responses.
    
    Args:
        events: List of dicts with event_id, prompt_text, response_text, model_name
    
    Returns:
        Dict with success count
    """
    success_count = 0
    failed_count = 0
    
    for event in events:
        try:
            result = judge_response(
                event["event_id"],
                event["prompt_text"],
                event["response_text"],
                event["model_name"],
            )
            if result.get("status") == "success":
                success_count += 1
            else:
                failed_count += 1
        except Exception:
            failed_count += 1
    
    return {
        "status": "completed",
        "success_count": success_count,
        "failed_count": failed_count,
    }
