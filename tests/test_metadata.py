"""Source type and filename category heuristics in ingestion metadata."""

import unittest

from backend.ingestion.metadata import (
    generate_document_metadata,
    get_source_type,
)


class SourceTypeTests(unittest.TestCase):
    def test_rbi_is_a_regulator(self) -> None:
        self.assertEqual(get_source_type("RBI"), "regulator")
        meta = generate_document_metadata("data/raw/rbi/master_direction.pdf", "rbi")
        self.assertEqual(meta["institution"], "RBI")
        self.assertEqual(meta["source_type"], "regulator")

    def test_banks_are_banks(self) -> None:
        self.assertEqual(get_source_type("SBI"), "bank")
        self.assertEqual(get_source_type("AXIS"), "bank")


if __name__ == "__main__":
    unittest.main()
