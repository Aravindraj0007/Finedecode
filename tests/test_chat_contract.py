"""Chat API contract: understood_question, never losing a checked answer to
translation/TTS failures, the /speech endpoint, typed-language selection and
the health route without a redirect."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import chat
from backend.language.sarvam import LANGUAGE_PROMPT, PreparedInput, SarvamLanguageError
from backend.main import app

RESPONSE = {"answer": "SBI charges Rs. 21.", "citations": [], "model": "test-model"}
RETRIEVAL = {"formatted_context": "source", "sources": []}


class ChatContractTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        for target, value in (("backend.retrieval.search.run_retrieval", RETRIEVAL),
                              ("backend.generation.answer.run_response", RESPONSE)):
            patcher = patch(target, return_value=dict(value))
            patcher.start()
            self.addCleanup(patcher.stop)

    def _hindi(self):
        return patch("backend.api.chat.prepare_text_input",
                     return_value=PreparedInput("What are ATM charges?", "hi-IN", "एटीएम शुल्क?"))

    def test_understood_question_is_the_translated_text(self):
        with self._hindi(), patch("backend.api.chat.localize_answer", return_value="हिंदी उत्तर"):
            body = self.client.post("/api/chat/query", json={"query": "एटीएम शुल्क?"}).json()
        self.assertEqual(body["understood_question"], "What are ATM charges?")
        self.assertEqual(body["answer"], "हिंदी उत्तर")
        self.assertIsNone(body["warning"])

    def test_translation_failure_returns_the_english_answer_with_a_warning(self):
        with self._hindi(), patch("backend.api.chat.localize_answer", side_effect=SarvamLanguageError("down")):
            response = self.client.post("/api/chat/query", json={"query": "एटीएम शुल्क?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], RESPONSE["answer"])
        self.assertEqual(response.json()["warning"], chat.TRANSLATION_FAILED_WARNING)

    def test_speech_failure_returns_the_answer_without_audio(self):
        with patch("backend.api.chat.text_to_speech", side_effect=SarvamLanguageError("down")):
            response = self.client.post("/api/chat/query",
                                        json={"query": "ATM charges?", "include_audio_response": True})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["audio_base64"])
        self.assertEqual(response.json()["warning"], chat.SPEECH_FAILED_WARNING)

    def test_ambiguous_typed_text_asks_for_language_then_accepts_query_and_language(self):
        first = self.client.post("/api/chat/query", json={"query": "123 ???"}).json()
        self.assertTrue(first["needs_language_selection"])
        self.assertEqual(first["answer"], LANGUAGE_PROMPT)
        with patch("backend.api.chat.localize_answer", side_effect=lambda answer, _lang: answer):
            second = self.client.post("/api/chat/query", json={"query": "ATM charges?", "language": "en-IN"})
        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.json()["needs_language_selection"])
        self.assertEqual(second.json()["understood_question"], "ATM charges?")


class SpeechEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_returns_base64_wav(self):
        with patch("backend.api.chat.text_to_speech", return_value=b"RIFF") as tts:
            response = self.client.post("/api/chat/speech", json={"text": "Hello", "language": "ta-IN"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"audio_base64": "UklGRg==", "audio_content_type": "audio/wav"})
        tts.assert_called_once_with("Hello", "ta-IN")

    def test_sarvam_failure_is_a_generic_502(self):
        with patch("backend.api.chat.text_to_speech", side_effect=SarvamLanguageError("key SECRET")):
            response = self.client.post("/api/chat/speech", json={"text": "Hello", "language": "en-IN"})
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("SECRET", response.text)

    def test_validates_language_and_length(self):
        self.assertEqual(self.client.post("/api/chat/speech", json={"text": "Hi", "language": "fr-FR"}).status_code,
                         422)
        self.assertEqual(self.client.post("/api/chat/speech",
                                          json={"text": "x" * 5001, "language": "en-IN"}).status_code, 422)


class HealthRouteTests(unittest.TestCase):
    def test_health_without_trailing_slash_does_not_redirect(self):
        with patch("backend.api.health._check_qdrant", return_value={"status": "ok"}):
            response = TestClient(app).get("/api/health", follow_redirects=False)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")


if __name__ == "__main__":
    unittest.main()
