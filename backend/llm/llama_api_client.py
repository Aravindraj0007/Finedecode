# =============================================================================
# FinDecode - LLM API Client
# =============================================================================
# Thin wrapper around an OpenAI-compatible chat completions endpoint (Groq by
# default). The model is configured by LLM_MODEL_NAME; the default is
# openai/gpt-oss-120b, a reasoning model whose hidden reasoning tokens count
# against max_tokens.
#
# Dependencies:
#   - openai  : OpenAI Python SDK (works with any OpenAI-compatible API)
#   - config  : LLM_API_BASE_URL, LLM_API_KEY, LLM_MODEL_NAME,
#               LLM_TEMPERATURE, LLM_MAX_TOKENS, LLM_JSON_MODE
# =============================================================================

import logging
import time

from backend.llm.usage import add_usage

logger = logging.getLogger(__name__)


def _record_usage(response, model: str, latency_ms: float) -> None:
    """Log token counts and latency, and add them to the request's totals.

    Some OpenAI-compatible providers omit `usage`; counts are then 0.
    """
    usage = getattr(response, "usage", None)
    prompt_tokens = getattr(usage, "prompt_tokens", None) or 0
    completion_tokens = getattr(usage, "completion_tokens", None) or 0
    total_tokens = getattr(usage, "total_tokens", None) or prompt_tokens + completion_tokens
    logger.info(
        "[llama_api_client] LLM call complete",
        extra={
            "llm_model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "latency_ms": latency_ms,
        },
    )
    add_usage(prompt_tokens, completion_tokens, total_tokens, latency_ms)


def get_llm_client():
    """
    Initialize and return an OpenAI-compatible client for the configured LLM.

    Returns:
        An openai.OpenAI client instance configured for the LLM API.
    """
    from openai import OpenAI
    from config import settings

    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "your_groq_api_key_here":
        raise ValueError("LLM_API_KEY is not properly configured in environment.")

    return OpenAI(
        base_url=settings.LLM_API_BASE_URL,
        api_key=settings.LLM_API_KEY,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=0,
    )


def generate_response(
    messages: list[dict],
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """
    Generate a chat completion and return the message text.

    Args:
        messages    : OpenAI-format messages ([{"role": ..., "content": ...}]).
        temperature : Override the default temperature (optional).
        max_tokens  : Override the default max_tokens (optional).

    Returns:
        The generated response text from the LLM.

    Raises:
        Exception: If the API call fails (no retries; the caller degrades).
    """
    from config import settings

    client = get_llm_client()
    request: dict = {
        "model": settings.LLM_MODEL_NAME,
        "messages": messages,
        "temperature": temperature if temperature is not None else settings.LLM_TEMPERATURE,
        "max_tokens": max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS,
    }
    if settings.LLM_JSON_MODE:
        # Provider-enforced JSON; the response agent still accepts fenced JSON
        # in case JSON mode is switched off for a provider that lacks it.
        request["response_format"] = {"type": "json_object"}

    started = time.perf_counter()
    try:
        response = client.chat.completions.create(**request)
    except Exception as e:
        logger.error(f"[llama_api_client] API call failed: {e}")
        raise
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    _record_usage(response, settings.LLM_MODEL_NAME, latency_ms)

    if not response.choices:
        raise ValueError("API returned an empty response.")
    choice = response.choices[0]
    if choice.finish_reason == "length":
        logger.warning(
            "[llama_api_client] response hit max_tokens=%s and may be truncated; "
            "consider raising LLM_MAX_TOKENS",
            request["max_tokens"],
        )
    return choice.message.content or ""
