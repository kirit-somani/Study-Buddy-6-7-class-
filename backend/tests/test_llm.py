"""
Unit tests for Groq LLM client module (llm.py).
Tests error handling, backoff retry logic, generate, and stream_generate.
"""
import os
from unittest.mock import MagicMock, patch

import pytest
import llm


class TestLLMModule:
    def test_missing_api_key_raises_runtime_error(self, monkeypatch):
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        with pytest.raises(RuntimeError, match="GROQ_API_KEY environment variable is missing"):
            llm.get_groq_api_key()

    def test_model_defaults_and_override(self, monkeypatch):
        monkeypatch.delenv("GROQ_MODEL", raising=False)
        assert llm.get_groq_model() == "openai/gpt-oss-120b"

        monkeypatch.setenv("GROQ_MODEL", "qwen/qwen3.8-27b")
        assert llm.get_groq_model() == "qwen/qwen3.8-27b"

    def test_normalize_messages(self):
        # Plain string becomes user message
        msgs = llm._normalize_messages("What is heat?")
        assert msgs == [{"role": "user", "content": "What is heat?"}]

        # List of messages stays untouched
        orig = [{"role": "system", "content": "Act as a tutor"}]
        assert llm._normalize_messages(orig) == orig

    @patch("llm.get_groq_client")
    def test_generate_success(self, mock_get_client, monkeypatch):
        monkeypatch.setenv("GROQ_API_KEY", "dummy_key")

        mock_choice = MagicMock()
        mock_choice.message.content = "Heat is thermal energy."
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        ans = llm.generate("What is heat?", temperature=0.2)
        assert ans == "Heat is thermal energy."
        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        assert call_kwargs["temperature"] == 0.2
        assert call_kwargs["messages"] == [{"role": "user", "content": "What is heat?"}]

    @patch("llm.get_groq_client")
    def test_generate_retry_on_rate_limit(self, mock_get_client, monkeypatch):
        monkeypatch.setenv("GROQ_API_KEY", "dummy_key")

        class DummyRateLimitError(Exception):
            pass

        mock_choice = MagicMock()
        mock_choice.message.content = "Success after retry."
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [
            DummyRateLimitError("Rate limit exceeded 429"),
            mock_response
        ]
        mock_get_client.return_value = mock_client

        with patch("time.sleep", return_value=None):
            ans = llm.generate("Explain energy", temperature=0.2)
            assert ans == "Success after retry."
            assert mock_client.chat.completions.create.call_count == 2

    @patch("llm.get_groq_client")
    def test_stream_generate(self, mock_get_client, monkeypatch):
        monkeypatch.setenv("GROQ_API_KEY", "dummy_key")

        def make_chunk(token):
            c = MagicMock()
            c.choices = [MagicMock()]
            c.choices[0].delta.content = token
            return c

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = [
            make_chunk("Heat "),
            make_chunk("is "),
            make_chunk("energy."),
        ]
        mock_get_client.return_value = mock_client

        tokens = list(llm.stream_generate("What is heat?"))
        assert "".join(tokens) == "Heat is energy."
