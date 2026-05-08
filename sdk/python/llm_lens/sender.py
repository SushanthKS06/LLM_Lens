# llm_lens/sender.py
# Async batch sender with circuit breaker and retry logic
# Dependencies: asyncio, httpx, structlog

import asyncio
import logging
import threading
import time
from typing import List, Optional
from collections import deque

import httpx

from llm_lens.types import LLMEvent

logger = logging.getLogger(__name__)

# Prometheus-style metrics (simple counters)
_events_ingested = 0
_events_dropped = 0


def get_events_ingested() -> int:
    """Get total events ingested."""
    return _events_ingested


def get_events_dropped() -> int:
    """Get total events dropped."""
    return _events_dropped


class CircuitBreaker:
    """
    Circuit breaker that trips after 3 consecutive failures.
    When circuit is open, fail silently and log locally.
    """
    
    def __init__(self, failure_threshold: int = 3, reset_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._lock = threading.Lock()
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open."""
        with self._lock:
            if self._failure_count >= self.failure_threshold:
                # Check if we should try again
                if self._last_failure_time:
                    if time.time() - self._last_failure_time > self.reset_timeout:
                        # Reset and allow one attempt
                        self._failure_count = 0
                        return False
                return True
            return False
    
    def record_success(self):
        """Record a successful request."""
        with self._lock:
            self._failure_count = 0
            self._last_failure_time = None
    
    def record_failure(self):
        """Record a failed request."""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            
            if self._failure_count >= self.failure_threshold:
                logger.warning(
                    "Circuit breaker opened after consecutive failures",
                    failure_count=self._failure_count,
                )


class AsyncBatchSender:
    """
    Async batch sender with:
    - Internal queue for events
    - Flush every 500ms OR 50 events (whichever comes first)
    - Circuit breaker: trip after 3 consecutive failures
    - Retry with exponential backoff, max 3 retries
    """
    
    def __init__(
        self,
        endpoint: str,
        api_key: str,
        batch_size: int = 50,
        flush_interval_ms: int = 500,
        max_retries: int = 3,
    ):
        self.endpoint = endpoint
        self.api_key = api_key
        self.batch_size = batch_size
        self.flush_interval = flush_interval_ms / 1000.0
        self.max_retries = max_retries
        
        self._queue: deque = deque()
        self._lock = threading.Lock()
        self._running = False
        self._flush_task: Optional[asyncio.Task] = None
        self._circuit_breaker = CircuitBreaker()
        
        # HTTP client with timeouts
        self._client: Optional[httpx.AsyncClient] = None
        
        logger.info(
            "AsyncBatchSender initialized",
            endpoint=endpoint,
            batch_size=batch_size,
            flush_interval_ms=flush_interval_ms,
        )
    
    def start(self):
        """Start the background flush task."""
        if self._running:
            return
        
        self._running = True
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0, connect=5.0),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        
        # Run in a new event loop in a background thread
        def run_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._flush_loop())
            finally:
                loop.close()
        
        self._flush_task = threading.Thread(target=run_loop, daemon=True)
        self._flush_task.start()
        
        logger.info("AsyncBatchSender started")
    
    async def _flush_loop(self):
        """Background task that flushes the queue periodically."""
        while self._running:
            await asyncio.sleep(self.flush_interval)
            await self._flush()
    
    async def _flush(self):
        """Flush events from queue to the backend."""
        with self._lock:
            if not self._queue:
                return
            
            # Take batch up to batch_size
            batch = []
            while self._queue and len(batch) < self.batch_size:
                batch.append(self._queue.popleft())
        
        if batch:
            await self._send_batch(batch)
    
    async def _send_batch(self, events: List[LLMEvent]):
        """Send a batch of events with retry logic."""
        if self._circuit_breaker.is_open:
            # Circuit is open - fail silently, log locally
            global _events_dropped
            _events_dropped += len(events)
            logger.warning(
                "Circuit breaker open, dropping events",
                event_count=len(events),
            )
            return
        
        # Prepare payload
        payload = {
            "events": [event.to_dict() for event in events]
        }
        
        # Retry with exponential backoff
        for attempt in range(self.max_retries):
            try:
                response = await self._client.post(
                    self.endpoint,
                    json=payload,
                )
                
                if response.status_code == 200 or response.status_code == 201:
                    self._circuit_breaker.record_success()
                    global _events_ingested
                    _events_ingested += len(events)
                    logger.debug(
                        "Events sent successfully",
                        event_count=len(events),
                    )
                    return
                elif response.status_code == 429:
                    # Rate limited - retry with backoff
                    retry_after = response.headers.get("Retry-After", "1")
                    wait_time = float(retry_after)
                else:
                    # Server error - retry
                    logger.warning(
                        "Server returned error",
                        status_code=response.status_code,
                        attempt=attempt + 1,
                    )
                    wait_time = 2 ** attempt
                
            except httpx.ConnectError as e:
                logger.warning(
                    "Connection error",
                    error=str(e),
                    attempt=attempt + 1,
                )
                wait_time = 2 ** attempt
            except httpx.TimeoutException as e:
                logger.warning(
                    "Request timeout",
                    error=str(e),
                    attempt=attempt + 1,
                )
                wait_time = 2 ** attempt
            except Exception as e:
                logger.error(
                    "Unexpected error sending events",
                    error=str(e),
                    attempt=attempt + 1,
                )
                wait_time = 2 ** attempt
            
            # Wait before retry
            if attempt < self.max_retries - 1:
                await asyncio.sleep(wait_time)
        
        # All retries failed - record failure, drop events
        self._circuit_breaker.record_failure()
        global _events_dropped
        _events_dropped += len(events)
        
        logger.error(
            "Failed to send events after all retries, dropping",
            event_count=len(events),
            total_dropped=_events_dropped,
        )
    
    def enqueue(self, event: LLMEvent):
        """Add an event to the queue."""
        with self._lock:
            self._queue.append(event)
        
        # Check if we should flush immediately due to size
        if len(self._queue) >= self.batch_size:
            # Trigger async flush (fire and forget)
            asyncio.run_coroutine_threadsafe(self._flush(), asyncio.get_event_loop())
    
    def close(self):
        """Stop the sender and flush remaining events."""
        self._running = False
        
        # Flush remaining events synchronously
        if self._client:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._flush())
            finally:
                loop.run_until_complete(self._client.aclose())
            
            self._client = None
        
        logger.info(
            "AsyncBatchSender closed",
            remaining_in_queue=len(self._queue),
        )
    
    def get_queue_size(self) -> int:
        """Get current queue size (for testing)."""
        with self._lock:
            return len(self._queue)
