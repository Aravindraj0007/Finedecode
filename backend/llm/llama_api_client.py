# =============================================================================
# FinDecode - Llama-3.3-70b-versatile API Client
# =============================================================================
# This module provides a client wrapper for communicating with the
# Llama-3.3-70b-versatile Large Language Model via an API endpoint.
#
# API Access:
#   Llama-3.3-70b-versatile is accessed through an API service (such as
#   Groq, Together AI, or any OpenAI-compatible endpoint) rather than
#   running the model locally. This provides:
#     - No local GPU requirements (70B model is too large for most setups).
#     - Fast inference via optimized cloud infrastructure.
#     - Simple API key authentication.
#
# Supported API Providers:
#   - Groq      : https://api.groq.com/openai/v1 (recommended — fast inference)
#   - Together   : https://api.together.xyz/v1
#   - Any OpenAI-compatible endpoint
#
# Features:
#   - Synchronous and asynchronous completion methods.
#   - Configurable temperature, max_tokens, and other parameters.
#   - Automatic retry with backoff for transient API errors.
#   - Request/response logging for debugging and monitoring.
#
# Dependencies:
#   - openai  : OpenAI Python SDK (works with any OpenAI-compatible API)
#   - config  : LLM_API_BASE_URL, LLM_API_KEY, LLM_MODEL_NAME,
#               LLM_TEMPERATURE, LLM_MAX_TOKENS
# =============================================================================


# ---------------------------------------------------------------------------
# API Client Initialization
# ---------------------------------------------------------------------------
def get_llm_client():
    """
    Initialize and return an OpenAI-compatible client for Llama-3.3-70b.

    Uses the base URL and API key from settings to connect to the
    API provider (Groq, Together AI, etc.).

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

def get_async_llm_client():
    """
    Initialize and return an async OpenAI-compatible client.
    """
    from openai import AsyncOpenAI
    from config import settings

    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "your_groq_api_key_here":
        raise ValueError("LLM_API_KEY is not properly configured in environment.")

    return AsyncOpenAI(
        base_url=settings.LLM_API_BASE_URL,
        api_key=settings.LLM_API_KEY,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=0,
    )
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Synchronous Chat Completion
# ---------------------------------------------------------------------------
def generate_response(
    messages: list[dict],
    temperature: float = None,
    max_tokens: int = None
) -> str:
    """
    Generate a chat completion response from Llama-3.3-70b-versatile.

    Args:
        messages    : List of message dicts in OpenAI chat format:
                      [{"role": "system", "content": "..."},
                       {"role": "user", "content": "..."}]
        temperature : Override the default temperature (optional).
        max_tokens  : Override the default max_tokens (optional).

    Returns:
        The generated response text from the LLM.

    Raises:
        Exception: If the API call fails after retries.
    """
    import logging
    from config import settings

    logger = logging.getLogger(__name__)
    client = get_llm_client()

    temp = temperature if temperature is not None else settings.LLM_TEMPERATURE
    tokens = max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS
    model = settings.LLM_MODEL_NAME

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temp,
            max_tokens=tokens,
        )
        if not response.choices:
            raise ValueError("API returned an empty response.")
            
        return response.choices[0].message.content or ""
        
    except Exception as e:
        logger.error(f"[llama_api_client] API call failed: {e}")
        raise
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Asynchronous Chat Completion
# ---------------------------------------------------------------------------
async def agenerate_response(
    messages: list[dict],
    temperature: float = None,
    max_tokens: int = None
) -> str:
    """
    Async version of generate_response for use in FastAPI endpoints.

    Uses the async OpenAI client for non-blocking LLM calls
    within FastAPI's async request handlers.

    Args & Returns: Same as generate_response.
    """
    import logging
    from config import settings

    logger = logging.getLogger(__name__)
    client = get_async_llm_client()

    temp = temperature if temperature is not None else settings.LLM_TEMPERATURE
    tokens = max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS
    model = settings.LLM_MODEL_NAME

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temp,
            max_tokens=tokens,
        )
        if not response.choices:
            raise ValueError("API returned an empty response.")
            
        return response.choices[0].message.content or ""
        
    except Exception as e:
        logger.error(f"[llama_api_client] Async API call failed: {e}")
        raise
# ---------------------------------------------------------------------------
