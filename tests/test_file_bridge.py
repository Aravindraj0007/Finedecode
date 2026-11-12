"""The evaluation-only file bridge behaves like the OpenAI client for our code."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.generation import llm_client
from backend.generation.file_bridge import FileBridgeClient
from config import settings


def _respond_once(root: Path, content: str) -> None:
    """Act as the external responder: answer the first request that appears."""
    requests = root / "requests"
    for _ in range(100):
        files = list(requests.glob("*.json"))
        if files:
            request = json.loads(files[0].read_text(encoding="utf-8"))
            (root / "responses" / f"{request['id']}.json").write_text(json.dumps({"content": content}), encoding="utf-8")
            return
        time.sleep(0.05)


class FileBridgeTests(unittest.TestCase):
    def test_request_is_written_and_response_returned(self):
        with tempfile.TemporaryDirectory() as root:
            responder = threading.Thread(target=_respond_once, args=(Path(root), '{"answer": "ok"}'))
            responder.start()
            client = FileBridgeClient(root, timeout=10)
            response = client.chat.completions.create(
                model="m", messages=[{"role": "user", "content": "hi"}], response_format={"type": "json_object"})
            responder.join()
            self.assertEqual(response.choices[0].message.content, '{"answer": "ok"}')
            self.assertGreater(response.usage.total_tokens, 0)
            request = json.loads(next(Path(root, "requests").glob("*.json")).read_text(encoding="utf-8"))
            self.assertTrue(request["json_mode"])

    def test_times_out_without_a_responder(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(TimeoutError):
                FileBridgeClient(root, timeout=0.5).chat.completions.create(model="m", messages=[])

    def test_get_llm_client_uses_the_bridge_when_configured(self):
        with tempfile.TemporaryDirectory() as root, \
                patch.object(settings, "LLM_PROVIDER", "file_bridge"), patch.object(settings, "LLM_BRIDGE_DIR", root):
            self.assertIsInstance(llm_client.get_llm_client(), FileBridgeClient)


if __name__ == "__main__":
    unittest.main()
