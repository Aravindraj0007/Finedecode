"""Per-request LLM token and latency totals.

The API layer calls start_request_usage() at the start of a request; every
generate_response() call adds to it via add_usage(); the API layer reads the
totals with get_request_usage() before responding.

The context variable holds a reference to one mutable RequestUsage object.
Context copies (asyncio tasks, threadpool calls via copy_context) share that
same object, so usage recorded in a worker thread is visible to the request
handler.  A lock keeps concurrent LLM calls in one request from losing updates.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass
from threading import Lock


@dataclass
class RequestUsage:
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0


_current_usage: ContextVar[RequestUsage | None] = ContextVar("llm_request_usage", default=None)
_lock = Lock()


def start_request_usage() -> None:
    """Begin a fresh, zeroed usage total for the current request."""
    _current_usage.set(RequestUsage())


def add_usage(
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    latency_ms: float,
) -> None:
    """Add one LLM call to the current request's totals (no-op outside a request)."""
    usage = _current_usage.get()
    if usage is None:
        return
    with _lock:
        usage.llm_calls += 1
        usage.prompt_tokens += prompt_tokens
        usage.completion_tokens += completion_tokens
        usage.total_tokens += total_tokens
        usage.latency_ms = round(usage.latency_ms + latency_ms, 1)


def get_request_usage() -> dict | None:
    """Return a snapshot of the current request's totals, or None if not started."""
    usage = _current_usage.get()
    if usage is None:
        return None
    with _lock:
        return asdict(usage)
