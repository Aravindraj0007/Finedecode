"""Source type and filename category heuristics in ingestion metadata."""

import unittest

from backend.ingestion.metadata import (
    detect_category_from_filename,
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


class CategoryTests(unittest.TestCase):
    def test_credit_card_directions(self) -> None:
        self.assertEqual(detect_category_from_filename("credit_Card_directions.pdf"), "Credit Card")

    def test_corporate_card_is_not_recurring_deposit(self) -> None:
        category = detect_category_from_filename("Corp-Corporate_Card_terms_conditions-MITC.pdf")
        self.assertEqual(category, "Credit Card")

    def test_rd_rates(self) -> None:
        self.assertEqual(detect_category_from_filename("RD-rates.pdf"), "Recurring Deposit")

    def test_historical_fd_rates(self) -> None:
        category = detect_category_from_filename("Historical-FD-Rates-Less-than-Rs-3-Crs.pdf")
        self.assertEqual(category, "Fixed Deposit")

    def test_abbreviation_inside_word_does_not_match(self) -> None:
        # "fd" / "rd" appear inside these words but are not standalone tokens.
        self.assertEqual(detect_category_from_filename("standard_guidelines.pdf"), "Unknown")
        self.assertEqual(detect_category_from_filename("cardholder_info.pdf"), "Unknown")

    def test_multi_word_keyword_with_underscores(self) -> None:
        self.assertEqual(detect_category_from_filename("SBI_home_loan_faq.pdf"), "Home Loan")


if __name__ == "__main__":
    unittest.main()
