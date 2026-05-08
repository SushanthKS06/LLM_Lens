# llm_lens/tests/test_interceptor.py
# Tests for the interceptor module
# Dependencies: pytest, pytest-asyncio

import pytest
import time
from unittest.mock import Mock, patch, MagicMock

import llm_lens
from llm_lens import interceptor, types, cost
from llm_lens.interceptor import (
    _extract_openai_fields,
    _extract_anthropic_fields,
    _extract_gemini_fields,
    _extract_model_name,
    _extract_prompt_text,
)


class MockResponse:
    """Mock response object for testing."""
    def __init__(self, model="gpt-4o", content="Hello world", 
                 prompt_tokens=10, completion_tokens=5):
        self.model = model
        self._content = content
        self.usage = Mock()
        self.usage.prompt_tokens = prompt_tokens
        self.usage.completion_tokens = completion_tokens
    
    @property
    def choices(self):
        mock_choice = Mock()
        mock_message = Mock()
        mock_message.content = self._content
        mock_choice.message = mock_message
        return [mock_choice]


class TestCostCalculation:
    """Tests for cost calculation."""
    
    def test_gpt_4o_pricing(self):
        """Test GPT-4o pricing calculation."""
        result = cost.calculate_cost("gpt-4o", 1000, 500)
        # input: 1000 * 0.000005 = 0.005
        # output: 500 * 0.000015 = 0.0075
        # total: 0.0125
        assert result == 0.0125
    
    def test_gpt_3_5_turbo_pricing(self):
        """Test GPT-3.5-turbo pricing calculation."""
        result = cost.calculate_cost("gpt-3.5-turbo", 1000, 500)
        # input: 1000 * 0.0000005 = 0.0005
        # output: 500 * 0.0000015 = 0.00075
        # total: 0.00125
        assert result == 0.00125
    
    def test_claude_3_5_sonnet_pricing(self):
        """Test Claude 3.5 Sonnet pricing calculation."""
        result = cost.calculate_cost("claude-3-5-sonnet", 1000, 500)
        # input: 1000 * 0.000003 = 0.003
        # output: 500 * 0.000015 = 0.0075
        # total: 0.0105
        assert result == 0.0105
    
    def test_claude_3_opus_pricing(self):
        """Test Claude 3 Opus pricing calculation."""
        result = cost.calculate_cost("claude-3-opus", 1000, 500)
        # input: 1000 * 0.000015 = 0.015
        # output: 500 * 0.000075 = 0.0375
        # total: 0.0525
        assert result == 0.0525
    
    def test_gemini_1_5_pro_pricing(self):
        """Test Gemini 1.5 Pro pricing calculation."""
        result = cost.calculate_cost("gemini-1.5-pro", 1000, 500)
        # input: 1000 * 0.00000125 = 0.00125
        # output: 500 * 0.000005 = 0.0025
        # total: 0.00375
        assert result == 0.00375
    
    def test_unknown_model_returns_none(self):
        """Test that unknown model returns None."""
        result = cost.calculate_cost("unknown-model", 1000, 500)
        assert result is None
    
    def test_empty_model_returns_none(self):
        """Test that empty model returns None."""
        result = cost.calculate_cost("", 1000, 500)
        assert result is None
    
    def test_is_known_model(self):
        """Test known model detection."""
        assert cost.is_known_model("gpt-4o") is True
        assert cost.is_known_model("claude-3-5-sonnet") is True
        assert cost.is_known_model("unknown-model") is False
        assert cost.is_known_model("") is False
    
    def test_model_name_normalization(self):
        """Test model name normalization."""
        assert cost.normalize_model_name("gpt-4o") == "gpt-4o"
        assert cost.normalize_model_name("GPT-4O") == "gpt-4o"
        assert cost.normalize_model_name("gpt-4") == "gpt-4o"
        assert cost.normalize_model_name("claude-3-5-sonnet-20241022") == "claude-3-5-sonnet"


class TestFieldExtraction:
    """Tests for field extraction from LLM responses."""
    
    def test_extract_openai_fields(self):
        """Test extraction from OpenAI response."""
        response = MockResponse(model="gpt-4o", content="Test response", 
                                prompt_tokens=10, completion_tokens=5)
        result = _extract_openai_fields(response, "gpt-4o")
        
        assert result["model_name"] == "gpt-4o"
        assert result["response_text"] == "Test response"
        assert result["tokens_in"] == 10
        assert result["tokens_out"] == 5
    
    def test_extract_openai_fields_no_content(self):
        """Test extraction when content is None."""
        response = MockResponse(model="gpt-4o", content=None,
                                prompt_tokens=10, completion_tokens=5)
        result = _extract_openai_fields(response, "gpt-4o")
        
        assert result["response_text"] == ""
    
    def test_extract_model_name_from_kwargs(self):
        """Test model name extraction from kwargs."""
        result = _extract_model_name((), {"model": "gpt-4o"})
        assert result == "gpt-4o"
    
    def test_extract_model_name_from_args(self):
        """Test model name extraction from positional args."""
        result = _extract_model_name(("gpt-4o",), {})
        assert result == "gpt-4o"
    
    def test_extract_prompt_text_from_messages(self):
        """Test prompt text extraction from messages."""
        messages = [
            {"role": "system", "content": "You are helpful."},
            {"role": "user", "content": "Hello"},
        ]
        result = _extract_prompt_text((), {"messages": messages})
        
        assert "You are helpful" in result
        assert "Hello" in result
    
    def test_extract_prompt_text_from_prompt_kwarg(self):
        """Test prompt text extraction from prompt kwarg."""
        result = _extract_prompt_text((), {"prompt": "Test prompt"})
        assert result == "Test prompt"


class TestDecorator:
    """Tests for the observe decorator."""
    
    def test_decorator_captures_latency(self):
        """Test that decorator captures latency."""
        interceptor._project_id = "test-project"
        
        # Create a mock sender
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        @interceptor.observe_sync
        def slow_function():
            time.sleep(0.05)
            return MockResponse()
        
        result = slow_function()
        
        # Check that sender was called
        assert mock_sender.enqueue.called
        event = mock_sender.enqueue.call_args[0][0]
        assert event.latency_ms >= 50
    
    def test_decorator_captures_tokens(self):
        """Test that decorator captures token counts."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        @interceptor.observe_sync
        def call_with_tokens():
            return MockResponse(prompt_tokens=100, completion_tokens=50)
        
        result = call_with_tokens()
        
        event = mock_sender.enqueue.call_args[0][0]
        assert event.tokens_in == 100
        assert event.tokens_out == 50
    
    def test_decorator_fails_silently_on_sdk_error(self):
        """Test that decorator never throws in user app."""
        interceptor._project_id = "test-project"
        
        # Sender that raises an error
        bad_sender = Mock()
        bad_sender.enqueue.side_effect = Exception("SDK error!")
        interceptor.set_sender(bad_sender)
        
        @interceptor.observe_sync
        def working_function():
            return MockResponse()
        
        # Should not raise
        result = working_function()
        assert result is not None
    
    def test_decorator_captures_error_type(self):
        """Test that decorator captures error types."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        @interceptor.observe_sync
        def failing_function():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            failing_function()
        
        event = mock_sender.enqueue.call_args[0][0]
        assert event.error_type == "ValueError"
    
    def test_decorator_calculates_cost(self):
        """Test that decorator calculates cost."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        @interceptor.observe_sync
        def call_with_tokens():
            return MockResponse(prompt_tokens=1000, completion_tokens=500)
        
        result = call_with_tokens()
        
        event = mock_sender.enqueue.call_args[0][0]
        # gpt-4o: 1000 * 0.000005 + 500 * 0.000015 = 0.0125
        assert event.cost_usd == 0.0125


class TestContextManager:
    """Tests for the LLMObserver context manager."""
    
    def test_context_manager_works(self):
        """Test that context manager captures events."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        with interceptor.LLMObserver("test-op", "gpt-4o", prompt_text="test") as obs:
            obs.set_response(MockResponse(prompt_tokens=10, completion_tokens=5))
        
        assert mock_sender.enqueue.called
        event = mock_sender.enqueue.call_args[0][0]
        assert event.model_name == "gpt-4o"
        assert event.prompt_text == "test"
        assert event.tokens_in == 10
        assert event.tokens_out == 5
    
    def test_context_manager_manual_tokens(self):
        """Test setting tokens manually."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        with interceptor.LLMObserver("test-op", "gpt-4o") as obs:
            obs.set_tokens(100, 50)
        
        event = mock_sender.enqueue.call_args[0][0]
        assert event.tokens_in == 100
        assert event.tokens_out == 50
    
    def test_context_manager_custom_tags(self):
        """Test custom tags."""
        interceptor._project_id = "test-project"
        
        mock_sender = Mock()
        interceptor.set_sender(mock_sender)
        
        with interceptor.LLMObserver(
            "test-op", "gpt-4o", custom_tags={"env": "production"}
        ) as obs:
            obs.set_response(MockResponse())
        
        event = mock_sender.enqueue.call_args[0][0]
        assert event.custom_tags["env"] == "production"


class TestLLMEvent:
    """Tests for LLMEvent dataclass."""
    
    def test_to_dict(self):
        """Test serialization to dict."""
        event = types.LLMEvent(
            event_id="test-id",
            project_id="proj-1",
            model_name="gpt-4o",
            prompt_text="test prompt",
            response_text="test response",
            tokens_in=100,
            tokens_out=50,
            latency_ms=1000,
            cost_usd=0.01,
        )
        
        d = event.to_dict()
        
        assert d["event_id"] == "test-id"
        assert d["project_id"] == "proj-1"
        assert d["model_name"] == "gpt-4o"
        assert d["cost_usd"] == 0.01
    
    def test_from_dict(self):
        """Test deserialization from dict."""
        data = {
            "event_id": "test-id",
            "project_id": "proj-1",
            "model_name": "gpt-4o",
            "prompt_text": "test prompt",
            "response_text": "test response",
            "tokens_in": 100,
            "tokens_out": 50,
            "latency_ms": 1000,
            "cost_usd": 0.01,
            "created_at": "2024-01-01T00:00:00",
        }
        
        event = types.LLMEvent.from_dict(data)
        
        assert event.event_id == "test-id"
        assert event.project_id == "proj-1"
        assert event.model_name == "gpt-4o"
