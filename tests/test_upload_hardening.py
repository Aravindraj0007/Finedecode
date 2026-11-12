"""Offline checks for upload validation, cleanup and error messages.

Ingestion is always mocked, so no model is loaded and Qdrant is not touched.
"""

import os
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.utils.helpers import sanitize_filename
from config import settings

INGEST = "backend.ingestion.ingest_pipeline.ingest_document"
PDF_BODY = b"%PDF-1.4 test"


class UploadHardeningTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.upload_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.upload_dir.cleanup)
        settings_patch = patch.object(settings, "UPLOAD_DIR", self.upload_dir.name)
        settings_patch.start()
        self.addCleanup(settings_patch.stop)

    def _post(self, body: bytes, filename: str = "statement.pdf"):
        return self.client.post("/api/upload/document", files={"file": (filename, body, "application/pdf")})

    def _stored_files(self) -> list[str]:
        return os.listdir(self.upload_dir.name)

    def test_rejects_non_pdf_content_without_writing_or_indexing(self):
        with patch(INGEST) as ingest_document:
            response = self._post(b"MZ\x90\x00 this is not a pdf")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "The uploaded file is not a valid PDF.")
        self.assertEqual(self._stored_files(), [])
        ingest_document.assert_not_called()

    def test_accepts_pdf_header_within_first_kilobyte(self):
        result = {"status": "success", "pages_loaded": 1, "vectors_upserted": 1}
        with patch(INGEST, return_value=result):
            response = self._post(b"\x00" * 500 + PDF_BODY)
        self.assertEqual(response.status_code, 200)

    def test_rejects_oversized_upload_without_writing(self):
        with patch.object(settings, "MAX_UPLOAD_SIZE_MB", 0), patch(INGEST) as ingest_document:
            response = self._post(PDF_BODY)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self._stored_files(), [])
        ingest_document.assert_not_called()

    def test_failed_ingestion_deletes_file_and_hides_internal_message(self):
        internal = "Qdrant error at C:/secret/path/collection"
        with patch(INGEST, return_value={"status": "error", "message": internal}):
            response = self._post(PDF_BODY)
        self.assertEqual(response.status_code, 422)
        self.assertTrue(response.json()["detail"].startswith("I couldn't read any text in this PDF."))
        self.assertNotIn("secret", response.text)
        self.assertNotIn("statement.pdf", response.json()["detail"])
        self.assertEqual(self._stored_files(), [])

    def test_ingestion_exception_deletes_file_and_returns_generic_error(self):
        with patch(INGEST, side_effect=RuntimeError("disk C:/secret is full")):
            response = self._post(PDF_BODY)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Document indexing failed. Please try again.")
        self.assertEqual(self._stored_files(), [])

    def test_ingestion_timeout_deletes_file(self):
        slow_ingest = lambda **kwargs: time.sleep(0.5)  # noqa: E731
        with patch(INGEST, side_effect=slow_ingest), patch.object(settings, "PIPELINE_TIMEOUT_SECONDS", 0.05):
            response = self._post(PDF_BODY)
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["detail"],
                         "This PDF is taking too long to read. Try a smaller file, or only the pages you need.")
        self.assertEqual(self._stored_files(), [])

    def test_stored_name_uses_sanitised_filename(self):
        result = {"status": "success", "pages_loaded": 1, "vectors_upserted": 1}
        with patch(INGEST, return_value=result):
            response = self._post(PDF_BODY, filename="My Statement (1).pdf")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["document_name"].endswith("_My_Statement_1.pdf"))
        self.assertEqual(self._stored_files(), [response.json()["document_name"]])


class SanitizeFilenameTests(unittest.TestCase):
    def test_strips_directories_and_unsafe_characters(self):
        self.assertEqual(sanitize_filename("../../etc/passwd.pdf"), "passwd.pdf")
        self.assertEqual(sanitize_filename("..\\..\\evil name.pdf"), "evil_name.pdf")
        self.assertEqual(sanitize_filename("नमस्ते.pdf"), "document.pdf")

    def test_limits_length_and_keeps_extension(self):
        name = sanitize_filename("a" * 300 + ".pdf", max_length=50)
        self.assertEqual(len(name), 50)
        self.assertTrue(name.endswith(".pdf"))


if __name__ == "__main__":
    unittest.main()
