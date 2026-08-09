"""Offline happy-path check for per-document upload routing.

The ingestion function is replaced so this check does not touch Qdrant or
modify a user's document collection.
"""

import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from config import settings


class UploadContractTests(unittest.TestCase):
    def test_pdf_upload_returns_a_document_scope_after_mocked_indexing(self):
        with tempfile.TemporaryDirectory() as upload_dir, patch.object(settings, "UPLOAD_DIR", upload_dir), patch(
            "backend.ingestion.ingest_pipeline.ingest_document",
            return_value={"status": "success", "pages_loaded": 1, "vectors_upserted": 2},
        ) as ingest_document:
            response = TestClient(app).post(
                "/api/upload/document",
                files={"file": ("statement.pdf", b"%PDF-1.4 test", "application/pdf")},
            )

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["filename"], "statement.pdf")
        self.assertTrue(result["document_name"].endswith("_statement.pdf"))
        self.assertEqual(result["chunks_indexed"], 2)
        ingest_document.assert_called_once()


if __name__ == "__main__":
    unittest.main()
