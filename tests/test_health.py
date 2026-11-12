"""Offline health-check tests: Qdrant and the LLM client are mocked.

No model is loaded and no network call is made.
"""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import backend.retrieval.qdrant_store  # noqa: F401 - imported up front so patch targets exist
from backend.api import health
from backend.generation import llm_client
from backend.main import app
from config import settings

QDRANT_CLIENT = "backend.retrieval.qdrant_store.get_qdrant_client"
LLM_CLIENT = "backend.generation.llm_client.get_llm_client"


def _fake_qdrant(collection_names: list[str], points_count: int = 0) -> MagicMock:
    client = MagicMock()
    client.get_collections.return_value = SimpleNamespace(
        collections=[SimpleNamespace(name=name) for name in collection_names]
    )
    client.get_collection.return_value = SimpleNamespace(points_count=points_count)
    return client


class HealthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_qdrant_up_reports_collection_and_points(self):
        fake = _fake_qdrant([settings.QDRANT_BANK_COLLECTION], points_count=1234)
        with patch(QDRANT_CLIENT, return_value=fake):
            response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "healthy")
        qdrant = body["components"]["qdrant"]
        self.assertEqual(qdrant["status"], "ok")
        self.assertTrue(qdrant["collection_exists"])
        self.assertEqual(qdrant["points_count"], 1234)
        self.assertIn(body["components"]["embedding"], {"loaded", "not_loaded"})
        self.assertEqual(body["components"]["llm"]["model"], settings.LLM_MODEL_NAME)
        self.assertNotIn("reachable", body["components"]["llm"])

    def test_missing_bank_collection_is_reported(self):
        with patch(QDRANT_CLIENT, return_value=_fake_qdrant(["uploaded_documents"])):
            body = self.client.get("/api/health/").json()
        self.assertFalse(body["components"]["qdrant"]["collection_exists"])
        self.assertIsNone(body["components"]["qdrant"]["points_count"])

    def test_qdrant_down_returns_503_degraded(self):
        with patch(QDRANT_CLIENT, side_effect=RuntimeError("storage folder is locked")):
            response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["components"]["qdrant"]["status"], "unavailable")
        self.assertNotIn("locked", response.text)

    def test_deep_check_makes_one_token_llm_call(self):
        llm = MagicMock()
        with patch(QDRANT_CLIENT, return_value=_fake_qdrant([])), patch(LLM_CLIENT, return_value=llm), patch.object(
            settings, "LLM_API_KEY", "test-key"
        ):
            body = self.client.get("/api/health/?deep=true").json()

        self.assertEqual(body["components"]["llm"], {"configured": True, "model": settings.LLM_MODEL_NAME, "reachable": True})
        self.assertEqual(llm.chat.completions.create.call_args.kwargs["max_tokens"], 1)

    def test_deep_check_failure_is_reported_not_raised(self):
        with patch(QDRANT_CLIENT, return_value=_fake_qdrant([])), patch(
            LLM_CLIENT, side_effect=RuntimeError("401 bad key")
        ), patch.object(settings, "LLM_API_KEY", "test-key"):
            response = self.client.get("/api/health/?deep=true")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["components"]["llm"]["reachable"])

    def test_placeholder_key_is_not_configured_and_skips_llm_call(self):
        with patch(QDRANT_CLIENT, return_value=_fake_qdrant([])), patch(LLM_CLIENT) as get_llm_client, patch.object(
            settings, "LLM_API_KEY", llm_client.PLACEHOLDER_KEY
        ):
            body = self.client.get("/api/health/?deep=true").json()

        self.assertFalse(body["components"]["llm"]["configured"])
        self.assertFalse(body["components"]["llm"]["reachable"])
        get_llm_client.assert_not_called()


class ModelStatusTests(unittest.TestCase):
    def test_reads_singletons_without_loading(self):
        fake_modules = {
            "fake.loaded": SimpleNamespace(_model=object()),
            "fake.idle": SimpleNamespace(_model=None),
            "fake.failed": SimpleNamespace(_model=None, _load_failed=True),
        }
        with patch.dict(sys.modules, fake_modules):
            self.assertEqual(health._model_status("fake.loaded"), "loaded")
            self.assertEqual(health._model_status("fake.idle"), "not_loaded")
            self.assertEqual(health._model_status("fake.failed"), "failed")
        self.assertEqual(health._model_status("fake.never_imported"), "not_loaded")


if __name__ == "__main__":
    unittest.main()
