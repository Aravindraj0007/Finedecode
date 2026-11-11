"""Token/latency logging in generate_response and the per-request accumulator."""

import contextvars
import logging
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from backend.llm import llama_api_client, usage


def _fake_client(usage_fields: dict | None):
    response = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="ok"))],
        usage=SimpleNamespace(**usage_fields) if usage_fields is not None else None,
    )
    create = lambda **kwargs: response  # noqa: E731
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def _in_fresh_context(func):
    """Run func in an empty context so tests never share a request's totals.

    copy_context() would inherit usage started by other tests that call the
    chat pipeline directly in the main thread.
    """
    return contextvars.Context().run(func)


class UsageAccumulatorTests(unittest.TestCase):
    def test_nothing_is_recorded_before_a_request_starts(self):
        def run():
            usage.add_usage(1, 1, 2, 5.0)
            return usage.get_request_usage()
        self.assertIsNone(_in_fresh_context(run))

    def test_calls_are_summed_per_request(self):
        def run():
            usage.start_request_usage()
            usage.add_usage(100, 20, 120, 10.0)
            usage.add_usage(50, 5, 55, 2.5)
            return usage.get_request_usage()
        self.assertEqual(_in_fresh_context(run), {
            "llm_calls": 2, "prompt_tokens": 150, "completion_tokens": 25,
            "total_tokens": 175, "latency_ms": 12.5,
        })

    def test_requests_do_not_share_totals(self):
        def first():
            usage.start_request_usage()
            usage.add_usage(10, 1, 11, 1.0)
        _in_fresh_context(first)
        def second():
            usage.start_request_usage()
            return usage.get_request_usage()
        self.assertEqual(_in_fresh_context(second)["total_tokens"], 0)

    def test_worker_threads_add_to_the_request_totals(self):
        def run():
            usage.start_request_usage()
            with ThreadPoolExecutor(max_workers=4) as pool:
                for _ in range(20):
                    pool.submit(contextvars.copy_context().run, usage.add_usage, 1, 1, 2, 1.0)
            return usage.get_request_usage()
        totals = _in_fresh_context(run)
        self.assertEqual(totals["llm_calls"], 20)
        self.assertEqual(totals["total_tokens"], 40)


class GenerateResponseUsageTests(unittest.TestCase):
    def _generate(self, usage_fields: dict | None):
        def run():
            usage.start_request_usage()
            with patch.object(llama_api_client, "get_llm_client", return_value=_fake_client(usage_fields)):
                text = llama_api_client.generate_response([{"role": "user", "content": "hi"}])
            return text, usage.get_request_usage()
        return _in_fresh_context(run)

    def test_tokens_are_logged_as_extra_fields_and_accumulated(self):
        with self.assertLogs(llama_api_client.logger, level=logging.INFO) as logs:
            text, totals = self._generate(
                {"prompt_tokens": 800, "completion_tokens": 120, "total_tokens": 920}
            )
        self.assertEqual(text, "ok")  # return type unchanged
        record = next(r for r in logs.records if hasattr(r, "total_tokens"))
        self.assertEqual((record.prompt_tokens, record.completion_tokens, record.total_tokens), (800, 120, 920))
        self.assertIsInstance(record.latency_ms, float)
        self.assertEqual(totals["total_tokens"], 920)
        self.assertEqual(totals["llm_calls"], 1)

    def test_missing_usage_counts_as_zero(self):
        _, totals = self._generate(None)
        self.assertEqual(totals["total_tokens"], 0)
        self.assertEqual(totals["llm_calls"], 1)


if __name__ == "__main__":
    unittest.main()
