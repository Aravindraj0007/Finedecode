"""The LLM: an OpenAI-compatible chat completions endpoint (Groq by default).

The model is set by LLM_MODEL_NAME; the default, openai/gpt-oss-120b, is a
reasoning model whose hidden reasoning tokens count against max_tokens.

get_llm_client() is the single accessor for the client, so tests and the eval
harness can patch it (llm_client.get_llm_client). The client itself is created
once per configuration and reused, keeping its HTTP connection pool warm.
"""

import json
import logging
import re
import time
from functools import lru_cache
from typing import Any

from backend.generation.usage import add_usage
from config import settings

logger = logging.getLogger(__name__)

# Default LLM_API_KEY in config.py, i.e. "not configured".
PLACEHOLDER_KEY = "your_groq_api_key_here"

_FENCED_JSON = re.compile(r"```(?:json)?\s*(.*?)\s*```", flags=re.DOTALL | re.IGNORECASE)


@lru_cache(maxsize=1)
def _create_client(base_url: str, api_key: str, timeout: float):
    from openai import OpenAI

    # No SDK retries: LLM_TIMEOUT_SECONDS is a per-call deadline and callers
    # degrade gracefully instead of waiting for retries.
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)


def get_llm_client():
    """Return the shared OpenAI-compatible client. Raises if no API key is set.

    LLM_PROVIDER=file_bridge (evaluation only) returns a client that hands each
    request to an external responder through files; see file_bridge.py.
    """
    if settings.LLM_PROVIDER == "file_bridge":
        from backend.generation.file_bridge import FileBridgeClient

        return FileBridgeClient(settings.LLM_BRIDGE_DIR, settings.LLM_BRIDGE_TIMEOUT_SECONDS)
    if not settings.LLM_API_KEY or settings.LLM_API_KEY == PLACEHOLDER_KEY:
        raise ValueError("LLM_API_KEY is not properly configured in environment.")
    return _create_client(settings.LLM_API_BASE_URL, settings.LLM_API_KEY, settings.LLM_TIMEOUT_SECONDS)


def _record_usage(response, latency_ms: float) -> None:
    """Log token counts and latency, and add them to the request's totals.

    Some OpenAI-compatible providers omit `usage`; counts are then 0.
    """
    usage = getattr(response, "usage", None)
    prompt_tokens = getattr(usage, "prompt_tokens", None) or 0
    completion_tokens = getattr(usage, "completion_tokens", None) or 0
    total_tokens = getattr(usage, "total_tokens", None) or prompt_tokens + completion_tokens
    logger.info(
        "[llm] call complete",
        extra={
            "llm_model": settings.LLM_MODEL_NAME,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "latency_ms": latency_ms,
        },
    )
    add_usage(prompt_tokens, completion_tokens, total_tokens, latency_ms)


def generate_response(messages: list[dict], temperature: float | None = None, max_tokens: int | None = None) -> str:
    """Run one chat completion and return the message text.

    Raises on any API failure (no retries); the caller decides how to degrade.
    """
    request: dict = {
        "model": settings.LLM_MODEL_NAME,
        "messages": messages,
        "temperature": settings.LLM_TEMPERATURE if temperature is None else temperature,
        "max_tokens": settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    if settings.LLM_JSON_MODE:
        # Provider-enforced JSON; parse_json_object() still accepts fenced JSON
        # in case JSON mode is switched off for a provider that lacks it.
        request["response_format"] = {"type": "json_object"}

    started = time.perf_counter()
    try:
        response = get_llm_client().chat.completions.create(**request)
    except Exception as exc:
        logger.error("[llm] API call failed: %s", exc)
        raise
    _record_usage(response, round((time.perf_counter() - started) * 1000, 1))

    if not response.choices:
        raise ValueError("API returned an empty response.")
    choice = response.choices[0]
    if choice.finish_reason == "length":
        logger.warning("[llm] response hit max_tokens=%s and may be truncated; consider raising LLM_MAX_TOKENS",
                       request["max_tokens"])
    return choice.message.content or ""


def parse_json_object(raw: str) -> dict[str, Any]:
    """Parse an LLM reply that must be a JSON object, bare or in a ``` fence.

    Raises ValueError (json.JSONDecodeError is a subclass) if it is not one.
    """
    text = (raw or "").strip()
    fenced = _FENCED_JSON.fullmatch(text)
    parsed = json.loads(fenced.group(1) if fenced else text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM did not return a JSON object")
    return parsed
