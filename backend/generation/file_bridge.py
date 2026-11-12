"""File-based LLM bridge, used only for offline evaluation.

Why: the production LLM (Groq free tier) allows ~200k tokens/day, which a full
evaluation exceeds. With LLM_PROVIDER=file_bridge every chat completion is written
as a JSON request file and the caller waits for a matching response file. An
external responder (in this project: Claude Code subagents) answers the requests.

It mimics the small part of the OpenAI client the app uses:
client.chat.completions.create(model=..., messages=..., ...) -> object with
.choices[0].message.content, .choices[0].finish_reason and .usage.

Request  file: <dir>/requests/<id>.json  {"id", "model", "messages", "max_tokens", "json_mode", "created"}
Response file: <dir>/responses/<id>.json {"content": "<assistant text>"}
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

POLL_SECONDS = 1.0


def _approx_tokens(text: str) -> int:
    # Rough count (~4 chars/token) so usage metrics stay comparable in shape.
    return max(1, len(text) // 4)


class _Completions:
    def __init__(self, root: Path, timeout: float):
        self._requests = root / "requests"
        self._responses = root / "responses"
        self._timeout = timeout
        self._requests.mkdir(parents=True, exist_ok=True)
        self._responses.mkdir(parents=True, exist_ok=True)

    def create(self, *, model: str, messages: list[dict], max_tokens: int | None = None,
               response_format: dict | None = None, **_ignored) -> SimpleNamespace:
        request_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        request = {
            "id": request_id,
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "json_mode": bool(response_format and response_format.get("type") == "json_object"),
            "created": time.time(),
        }
        # Write then rename, so a responder never reads a half-written file.
        temp = self._requests / f"{request_id}.tmp"
        temp.write_text(json.dumps(request, ensure_ascii=False, indent=1), encoding="utf-8")
        temp.rename(self._requests / f"{request_id}.json")

        response_path = self._responses / f"{request_id}.json"
        deadline = time.monotonic() + self._timeout
        while not response_path.exists():
            if time.monotonic() > deadline:
                raise TimeoutError(f"file bridge: no response for {request_id} within {self._timeout:.0f}s")
            time.sleep(POLL_SECONDS)
        time.sleep(0.2)  # let the responder finish writing
        content = json.loads(response_path.read_text(encoding="utf-8"))["content"]

        prompt_text = "".join(m.get("content") or "" for m in messages)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=_approx_tokens(prompt_text), completion_tokens=_approx_tokens(content),
                                  total_tokens=_approx_tokens(prompt_text) + _approx_tokens(content)),
        )


class FileBridgeClient:
    """Drop-in stand-in for the OpenAI client's chat.completions interface."""

    def __init__(self, root: str | Path, timeout: float):
        self.chat = SimpleNamespace(completions=_Completions(Path(root), timeout))
