# llm_lens/tests/test_sender.py
# Tests for the async batch sender
# Dependencies: pytest, pytest-asyncio, httpx

import pytest
import asyncio
import time
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from threading import Thread

import httpx

from llm_lens.sender import AsyncBatchSender, CircuitBreaker, get_events_ingested, get_events_dropped
from llm_lens.types import LLMEvent


class TestCircuitBreaker:
    """Tests for the circuit breaker."""
    
    def test_circuit_starts_closed(self):
        """Test circuit starts in closed state."""
        cb = CircuitBreaker(failure_threshold=3)
        assert cb.is_open is False
    
    def test_circuit_opens_after_threshold(self):
        """Test circuit opens after failure threshold."""
        cb = CircuitBreaker(failure_threshold=3)
        
        cb.record_failure()
        assert cb.is_open is False
        
        cb.record_failure()
        assert cb.is_open is False
        
        cb.record_failure()
        assert cb.is_open is True
    
    def test_circuit_closes_after_success(self):
        """Test circuit closes after success."""
        cb = CircuitBreaker(failure_threshold=3)
        
        cb.record_failure()
        cb.record_failure()
        cb.record_failure()
        assert cb.is_open is True
        
        cb.record_success()
        assert cb.is_open is False
    
    def test_circuit_resets_after_timeout(self):
        """Test circuit allows attempt after reset timeout."""
        cb = CircuitBreaker(failure_threshold=3, reset_timeout=0.1)
        
        cb.record_failure()
        cb.record_failure()
        cb.record_failure()
        assert cb.is_open is True
        
        # Wait for reset timeout
        time.sleep(0.15)
        
        # Should allow one attempt now
        assert cb.is_open is False


class TestAsyncBatchSender:
    """Tests for the async batch sender."""
    
    @pytest.fixture
    def event(self):
        """Create a test event."""
        return LLMEvent(
            event_id="test-1",
            project_id="proj-1",
            model_name="gpt-4o",
            prompt_text="test prompt",
            response_text="test response",
            tokens_in=100,
            tokens_out=50,
            latency_ms=1000,
            cost_usd=0.01,
        )
    
    def test_batch_flushes_at_size_limit(self, event):
        """Test batch flushes when size limit is reached."""
        sent_events = []
        
        async def mock_post(*args, **kwargs):
            nonlocal sent_events
            payload = kwargs.get("json", {})
            sent_events.extend(payload.get("events", []))
            response = Mock()
            response.status_code = 200
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=3,
            flush_interval_ms=5000,  # Long interval so size triggers flush
        )
        
        # Mock the HTTP client
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = False  # Don't start background task
        
        # Add events up to batch size
        sender.enqueue(event)
        sender.enqueue(event)
        sender.enqueue(event)
        
        # Force flush
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(sender._flush())
        
        assert len(sent_events) == 3
    
    def test_batch_flushes_at_time_interval(self, event):
        """Test batch flushes when time interval is reached."""
        sent_events = []
        
        async def mock_post(*args, **kwargs):
            nonlocal sent_events
            payload = kwargs.get("json", {})
            sent_events.extend(payload.get("events", []))
            response = Mock()
            response.status_code = 200
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=100,  # Large size so time triggers flush
            flush_interval_ms=50,
        )
        
        # Mock the HTTP client
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = True
        
        sender.enqueue(event)
        
        # Wait for flush interval
        time.sleep(0.1)
        
        # Should have flushed
        assert len(sent_events) >= 1
        
        sender._running = False
    
    def test_circuit_breaker_opens_after_3_failures(self, event):
        """Test circuit breaker opens after 3 consecutive failures."""
        call_count = 0
        
        async def mock_post(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            response = Mock()
            response.status_code = 500  # Server error
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=1,
            flush_interval_ms=5000,
            max_retries=1,  # One retry per event
        )
        
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = False
        
        # Send 3 events - each will fail and increment failure count
        for _ in range(3):
            sender.enqueue(event)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(sender._flush())
        
        # Circuit should be open now
        assert sender._circuit_breaker.is_open is True
    
    def test_circuit_breaker_never_throws_in_user_app(self, event):
        """Test that circuit breaker failure doesn't throw to user."""
        async def mock_post(*args, **kwargs):
            response = Mock()
            response.status_code = 500
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=1,
            flush_interval_ms=5000,
            max_retries=1,
        )
        
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = False
        
        # Open the circuit
        for _ in range(3):
            sender.enqueue(event)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(sender._flush())
        
        # Now add another event - should not throw
        sender.enqueue(event)  # Should not raise
        
        # Events should be dropped
        assert get_events_dropped() > 0
    
    def test_retry_with_exponential_backoff(self, event):
        """Test retry with exponential backoff."""
        call_times = []
        
        async def mock_post(*args, **kwargs):
            call_times.append(time.time())
            response = Mock()
            response.status_code = 500
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=1,
            flush_interval_ms=5000,
            max_retries=3,
        )
        
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = False
        
        sender.enqueue(event)
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(sender._flush())
        
        # Should have made 3 attempts (1 initial + 2 retries)
        assert len(call_times) == 3
        
        # Check exponential backoff
        backoff_1 = call_times[1] - call_times[0]
        backoff_2 = call_times[2] - call_times[1]
        
        # Backoffs should be increasing (approximately 2^0=1s and 2^1=2s)
        assert backoff_1 >= 0.9  # Allow some tolerance
        assert backoff_2 >= 1.9
    
    def test_successful_request_resets_circuit(self, event):
        """Test that successful request resets circuit breaker."""
        call_count = 0
        
        async def mock_post(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            response = Mock()
            if call_count <= 3:
                response.status_code = 500
            else:
                response.status_code = 200
            return response
        
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=1,
            flush_interval_ms=5000,
            max_retries=1,
        )
        
        sender._client = Mock()
        sender._client.post = mock_post
        sender._running = False
        
        # Send 3 failing events to open circuit
        for _ in range(3):
            sender.enqueue(event)
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(sender._flush())
        
        assert sender._circuit_breaker.is_open is True
        
        # Send successful event - should reset circuit
        sender._circuit_breaker._failure_count = 3  # Force open
        sender.enqueue(event)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(sender._flush())
        
        # Circuit should be closed after success
        assert sender._circuit_breaker.is_open is False
    
    def test_queue_size_tracking(self, event):
        """Test that queue size is tracked correctly."""
        sender = AsyncBatchSender(
            endpoint="http://localhost/v1/ingest",
            api_key="test-key",
            batch_size=10,
            flush_interval_ms=5000,
        )
        sender._running = False
        
        assert sender.get_queue_size() == 0
        
        sender.enqueue(event)
        assert sender.get_queue_size() == 1
        
        sender.enqueue(event)
        assert sender.get_queue_size() == 2


class TestPrometheusMetrics:
    """Tests for Prometheus-style metrics."""
    
    def test_events_ingested_counter(self):
        """Test events ingested counter."""
        # Reset counter (module-level state)
        import llm_lens.sender as sender_module
        initial = sender_module._events_ingested
        
        # Counter should exist and be integer
        assert isinstance(get_events_ingested(), int)
    
    def test_events_dropped_counter(self):
        """Test events dropped counter."""
        # Counter should exist and be integer
        assert isinstance(get_events_dropped(), int)
