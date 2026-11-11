"""Offline checks for scripts/ingest_all.py (no models, no Qdrant)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ingest_all

OK = {"status": "success", "vectors_upserted": 3, "message": "ok"}


class IngestAllTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        for folder in ("sbi", "rbi"):
            (self.raw / folder).mkdir()
            (self.raw / folder / "doc.pdf").write_bytes(b"%PDF")

    def _run(self, argv: list[str]):
        with patch.object(ingest_all.settings, "RAW_DATA_DIR", str(self.raw)), \
             patch.object(ingest_all, "ingest_document", return_value=OK) as ingest, \
             patch.object(ingest_all, "delete_collection") as delete:
            code = ingest_all.main(argv)
        return code, ingest, delete

    def test_default_ingests_every_folder_without_deleting(self) -> None:
        code, ingest, delete = self._run([])
        self.assertEqual(code, 0)
        self.assertEqual(ingest.call_count, 2)
        delete.assert_not_called()

    def test_recreate_deletes_the_bank_collection_first(self) -> None:
        code, ingest, delete = self._run(["--recreate", "sbi"])
        self.assertEqual(code, 0)
        delete.assert_called_once_with(ingest_all.settings.QDRANT_BANK_COLLECTION)
        self.assertEqual(ingest.call_count, 1)


if __name__ == "__main__":
    unittest.main()
