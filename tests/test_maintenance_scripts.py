"""Offline checks that the maintenance scripts delegate to ingest_all.

Deletion and ingestion are mocked: nothing touches Qdrant or loads a model.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch, MagicMock

from config import settings
from scripts import rebuild_embeddings, update_bank


class MaintenanceScriptTests(unittest.TestCase):
    def test_rebuild_deletes_bank_collection_then_ingests_everything(self):
        steps = MagicMock()
        with patch.object(rebuild_embeddings, "delete_collection", steps.delete), patch.object(
            rebuild_embeddings.ingest_all, "main", steps.ingest
        ):
            steps.ingest.return_value = 0
            self.assertEqual(rebuild_embeddings.main(), 0)
        self.assertEqual(steps.mock_calls, [call.delete(settings.QDRANT_BANK_COLLECTION), call.ingest([])])

    def test_update_bank_ingests_only_the_named_folder(self):
        with tempfile.TemporaryDirectory() as raw_dir, patch.object(settings, "RAW_DATA_DIR", raw_dir), patch.object(
            update_bank.ingest_all, "main", return_value=0
        ) as ingest:
            (Path(raw_dir) / "axis bank").mkdir()
            self.assertEqual(update_bank.main(["--bank", "axis bank"]), 0)
        ingest.assert_called_once_with(["axis bank"])

    def test_update_bank_rejects_unknown_folder(self):
        with tempfile.TemporaryDirectory() as raw_dir, patch.object(settings, "RAW_DATA_DIR", raw_dir), patch.object(
            update_bank.ingest_all, "main"
        ) as ingest, patch("sys.stderr"):
            with self.assertRaises(SystemExit):
                update_bank.main(["--bank", "nope"])
        ingest.assert_not_called()


if __name__ == "__main__":
    unittest.main()
