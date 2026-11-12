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

from openai import RateLimitError

from backend.generation.usage import add_usage
from config import settings

logger = logging.getLogger(__name__)

# Default LLM_API_KEY in config.py, i.e. "not configured".
PLACEHOLDER_KEY = "your_groq_api_key_here"

# Groq's free tier allows 8k tokens/minute and 200k tokens/day. A short
# per-minute wait is worth sleeping through once; anything longer (or the
# daily cap) is reported to the caller as LLMRateLimitError.
MAX_RATE_LIMIT_WAIT_SECONDS = 20.0
_TRY_AGAIN_IN = re.compile(r"try again in (\d+(?:\.\d+)?)s", re.IGNORECASE)


class LLMRateLimitError(RuntimeError):
    """The LLM provider refused the call because a usage limit was reached."""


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


def _rate_limit_wait_seconds(exc: RateLimitError) -> float | None:
    """Seconds the provider asks us to wait: Retry-After header, else "try again in 7.5s"."""
    response = getattr(exc, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    try:
        if header is not None:
            return float(header)
    except ValueError:
        pass
    match = _TRY_AGAIN_IN.search(str(exc))
    return float(match.group(1)) if match else None


def _create_completion(request: dict):
    """One API call; a short rate-limit wait is slept through and retried once."""
    try:
        return get_llm_client().chat.completions.create(**request)
    except RateLimitError as exc:
        wait = _rate_limit_wait_seconds(exc)
        if wait is None or wait > MAX_RATE_LIMIT_WAIT_SECONDS:
            logger.error("[llm] rate limited (wait %s s); giving up", wait)
            raise LLMRateLimitError("LLM usage limit reached") from exc
        logger.warning("[llm] rate limited; retrying once in %.1f s", wait)
        time.sleep(wait)
    try:
        return get_llm_client().chat.completions.create(**request)
    except RateLimitError as exc:
        logger.error("[llm] still rate limited after waiting; giving up")
        raise LLMRateLimitError("LLM usage limit reached") from exc


def generate_response(messages: list[dict], temperature: float | None = None, max_tokens: int | None = None) -> str:
    """Run one chat completion and return the message text.

    Raises on any API failure; the caller decides how to degrade. The only
    retry is one after a short rate-limit wait (LLMRateLimitError otherwise).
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
        response = _create_completion(request)
    except LLMRateLimitError:
        raise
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
