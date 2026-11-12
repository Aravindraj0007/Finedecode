"""Upload lifecycle: delete endpoint, timed-out ingestion cleanup, retention
cleanup and the early Content-Length guard. Ingestion and Qdrant are mocked."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import upload
from backend.main import app
from config import settings

UUID = "1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed"
STORED = f"{UUID}_statement.pdf"
DELETE_POINTS = "backend.retrieval.qdrant_store.delete_document_points"
INGEST = "backend.ingestion.ingest_pipeline.ingest_document"


class UploadLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)
        patcher = patch.object(settings, "UPLOAD_DIR", directory.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    # ---- DELETE /api/upload/document/{name} --------------------------------
    def test_delete_removes_points_and_file(self):
        (self.dir / STORED).write_bytes(b"%PDF-")
        with patch(DELETE_POINTS) as delete_points:
            response = self.client.delete(f"/api/upload/document/{STORED}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "deleted", "document_name": STORED})
        delete_points.assert_called_once_with(settings.QDRANT_UPLOADED_COLLECTION, None, STORED)
        self.assertFalse((self.dir / STORED).exists())

    def test_delete_unknown_document_is_404(self):
        with patch(DELETE_POINTS) as delete_points:
            response = self.client.delete(f"/api/upload/document/{STORED}")
        self.assertEqual(response.status_code, 404)
        delete_points.assert_not_called()

    def test_delete_rejects_names_this_api_did_not_create(self):
        for name in ("statement.pdf", f"{UUID}_..%5C..%5Cconfig.py", f"{UUID}_a b.pdf"):
            with patch(DELETE_POINTS) as delete_points:
                response = self.client.delete(f"/api/upload/document/{name}")
            self.assertIn(response.status_code, (404, 422), name)
            delete_points.assert_not_called()

    # ---- timeout leak --------------------------------------------------------
    def test_ingestion_finishing_after_timeout_is_discarded(self):
        def slow_ingest(**_kwargs):
            time.sleep(0.3)
            return {"status": "success", "vectors_upserted": 3}

        with patch(INGEST, side_effect=slow_ingest), patch.object(settings, "PIPELINE_TIMEOUT_SECONDS", 0.05), \
                patch.object(upload, "discard_upload") as discard:
            response = self.client.post("/api/upload/document",
                                        files={"file": ("statement.pdf", b"%PDF-1.4", "application/pdf")})
            self.assertEqual(response.status_code, 504)
            deadline = time.time() + 3
            while not discard.called and time.time() < deadline:
                time.sleep(0.05)
        discard.assert_called_once()
        self.assertTrue(discard.call_args.args[0].endswith("_statement.pdf"))

    # ---- retention cleanup ---------------------------------------------------
    def test_cleanup_removes_only_old_files_this_api_stored(self):
        old, new, foreign = self.dir / STORED, self.dir / f"{UUID}_new.pdf", self.dir / "notes.txt"
        for path in (old, new, foreign):
            path.write_bytes(b"x")
        two_days_ago = time.time() - 48 * 3600
        os.utime(old, (two_days_ago, two_days_ago))
        os.utime(foreign, (two_days_ago, two_days_ago))
        with patch(DELETE_POINTS) as delete_points:
            removed = upload.cleanup_old_uploads(max_age_hours=24)
        self.assertEqual(removed, 1)
        delete_points.assert_called_once_with(settings.QDRANT_UPLOADED_COLLECTION, None, STORED)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), sorted([new.name, foreign.name]))

    # ---- Content-Length guard ------------------------------------------------
    def test_oversized_content_length_is_refused_before_reading(self):
        with patch.object(settings, "MAX_UPLOAD_SIZE_MB", 0), patch(INGEST) as ingest:
            response = self.client.post("/api/upload/document",
                                        files={"file": ("big.pdf", b"%PDF-" + b"0" * 200_000, "application/pdf")})
        self.assertEqual(response.status_code, 413)
        self.assertIn("X-Request-ID", response.headers)
        ingest.assert_not_called()
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_content_length_check(self):
        limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024 + upload.MULTIPART_OVERHEAD_BYTES
        self.assertFalse(upload.content_length_too_large(None))
        self.assertFalse(upload.content_length_too_large(str(limit)))
        self.assertTrue(upload.content_length_too_large(str(limit + 1)))


if __name__ == "__main__":
    unittest.main()
