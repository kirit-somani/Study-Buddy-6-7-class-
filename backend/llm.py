"""
Groq LLM Client Module for NCERT Science RAG Tutor.

Provides robust, retrying generation functions using the official Groq Python SDK:
- generate(messages, temperature): Synchronous completion
- stream_generate(messages, temperature): Streaming generator yielding token chunks

Configuration:
- GROQ_API_KEY: Secret key loaded from environment / .env
- GROQ_MODEL: Model identifier (default: llama-3.3-70b-versatile)
"""
import os
import random
import time
from typing import Generator, List, Union, Dict, Any, Optional

from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_RETRIES = 5
INITIAL_BACKOFF = 1.0  # seconds


def get_groq_api_key() -> str:
    """Retrieve and validate the GROQ_API_KEY environment variable."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "GROQ_API_KEY environment variable is missing or empty. "
            "Please create a .env file with GROQ_API_KEY=your_key or export it in your shell."
        )
    return key


def get_groq_model() -> str:
    """Retrieve model name from GROQ_MODEL env var or default."""
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def get_groq_client():
    """Instantiate and return the Groq client."""
    from groq import Groq
    api_key = get_groq_api_key()
    return Groq(api_key=api_key)


def _normalize_messages(messages: Union[str, List[Dict[str, str]]]) -> List[Dict[str, str]]:
    """Convert a plain string prompt into standard chat message format if needed."""
    if isinstance(messages, str):
        return [{"role": "user", "content": messages}]
    return messages


def _is_transient_error(err: Exception) -> bool:
    """Check if the error is rate limiting (429) or a transient server error (5xx / connection)."""
    err_str = str(err).lower()
    err_type = type(err).__name__
    if "ratelimit" in err_type.lower() or "429" in err_str:
        return True
    if "connection" in err_type.lower() or "timeout" in err_str:
        return True
    if "internalservererror" in err_type.lower() or "500" in err_str or "503" in err_str:
        return True
    return False


def generate(
    messages: Union[str, List[Dict[str, str]]],
    temperature: float = 0.2,
    max_tokens: int = 1024,
    model: Optional[str] = None,
    **kwargs: Any,
) -> str:
    """
    Generate completion using the Groq API with exponential backoff on transient/rate-limit errors.

    Parameters
    ----------
    messages : str or list of dicts with 'role' and 'content'
    temperature : float, default ~0.2-0.3 for factual grounding
    max_tokens : int, maximum tokens in response
    model : optional override for model name

    Returns
    -------
    str : response text
    """
    client = get_groq_client()
    msgs = _normalize_messages(messages)
    target_model = model or get_groq_model()

    delay = INITIAL_BACKOFF
    last_exception = None

    for attempt in range(MAX_RETRIES):
        try:
            response = client.chat.completions.create(
                model=target_model,
                messages=msgs,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
            choice = response.choices[0]
            return choice.message.content or ""
        except Exception as e:
            last_exception = e
            if _is_transient_error(e) and attempt < MAX_RETRIES - 1:
                sleep_time = delay + random.uniform(0.1, 0.5)
                time.sleep(sleep_time)
                delay *= 2.0
            else:
                raise last_exception

    raise last_exception


def stream_generate(
    messages: Union[str, List[Dict[str, str]]],
    temperature: float = 0.2,
    max_tokens: int = 1024,
    model: Optional[str] = None,
    **kwargs: Any,
) -> Generator[str, None, None]:
    """
    Stream completion tokens using the Groq API (stream=True).

    Parameters
    ----------
    messages : str or list of dicts
    temperature : float, default ~0.2
    max_tokens : int
    model : optional override

    Yields
    ------
    str : token text chunks
    """
    client = get_groq_client()
    msgs = _normalize_messages(messages)
    target_model = model or get_groq_model()

    delay = INITIAL_BACKOFF
    last_exception = None

    for attempt in range(MAX_RETRIES):
        try:
            stream = client.chat.completions.create(
                model=target_model,
                messages=msgs,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
                **kwargs,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta:
                    content = chunk.choices[0].delta.content
                    if content:
                        yield content
            return
        except Exception as e:
            last_exception = e
            if _is_transient_error(e) and attempt < MAX_RETRIES - 1:
                sleep_time = delay + random.uniform(0.1, 0.5)
                time.sleep(sleep_time)
                delay *= 2.0
            else:
                raise last_exception

    raise last_exception
