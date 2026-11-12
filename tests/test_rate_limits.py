"""Groq rate limits: one retry after a short wait, a clear warning otherwise."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai import RateLimitError

from backend.generation import answer, llm_client
from backend.retrieval.context import build_context


def _rate_limit(message: str, retry_after: str | None = None) -> RateLimitError:
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(429, headers=headers, request=httpx.Request("POST", "https://llm.test"))
    return RateLimitError(message, response=response, body=None)


def _ok():
    return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="ok"))],
                           usage=None)


def _client(*outcomes):
    calls = list(outcomes)

    def create(**_kwargs):
        outcome = calls.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


class GenerateResponseRateLimitTests(unittest.TestCase):
    def _generate(self, client):
        with patch.object(llm_client, "get_llm_client", return_value=client), \
                patch.object(llm_client.time, "sleep") as sleep:
            return llm_client.generate_response([{"role": "user", "content": "q"}]), sleep

    def test_short_wait_in_message_is_slept_and_retried_once(self):
        text, sleep = self._generate(_client(_rate_limit("Rate limit reached. Please try again in 7.5s."), _ok()))
        self.assertEqual(text, "ok")
        sleep.assert_called_once_with(7.5)

    def test_retry_after_header_is_used(self):
        _, sleep = self._generate(_client(_rate_limit("limit", retry_after="3"), _ok()))
        sleep.assert_called_once_with(3.0)

    def test_long_wait_raises_without_sleeping(self):
        with self.assertRaises(llm_client.LLMRateLimitError):
            self._generate(_client(_rate_limit("tokens per day exceeded. Please try again in 1m30s.")))

    def test_second_rate_limit_raises(self):
        with self.assertRaises(llm_client.LLMRateLimitError):
            self._generate(_client(_rate_limit("try again in 2s"), _rate_limit("try again in 2s")))


class RunResponseRateLimitTests(unittest.TestCase):
    def test_rate_limit_gives_the_usage_limit_warning(self):
        context = build_context("q", [{
            "institution": "SBI", "document_name": "fees.pdf", "page": 0, "parent_id": "p",
            "child_id": "c", "parent_text": "Fee is Rs 10.", "child_text": "Fee is Rs 10.",
        }])
        with patch.object(llm_client, "generate_response", side_effect=llm_client.LLMRateLimitError("x")):
            result = answer.run_response("q", context)
        self.assertEqual(result["warning"], answer.LLM_RATE_LIMIT_WARNING)
        self.assertEqual(result["warning"], "The answer service has reached its usage limit for now. "
                                            "These are unverified search results; please try again later.")
        self.assertEqual(len(result["citations"]), 1)

    def test_other_failures_keep_the_generic_warning(self):
        context = build_context("q", [{
            "institution": "SBI", "document_name": "fees.pdf", "page": 0, "parent_id": "p",
            "child_id": "c", "parent_text": "Fee is Rs 10.", "child_text": "Fee is Rs 10.",
        }])
        with patch.object(llm_client, "generate_response", side_effect=RuntimeError("down")):
            result = answer.run_response("q", context)
        self.assertEqual(result["warning"], answer.LLM_DOWN_WARNING)


if __name__ == "__main__":
    unittest.main()
