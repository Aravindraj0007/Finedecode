"""clean_rupee_symbol fixes mis-encoded rupee signs without corrupting other text."""

import unittest

from backend.ingestion.pdf_loader import clean_rupee_symbol


class RupeeCleaningTests(unittest.TestCase):
    def test_backtick_before_digit(self) -> None:
        self.assertEqual(clean_rupee_symbol("Fee `25,000 per year"), "Fee ₹25,000 per year")

    def test_replacement_character_before_digit(self) -> None:
        self.assertEqual(clean_rupee_symbol("Charge �500"), "Charge ₹500")

    def test_question_mark_after_space_or_at_start(self) -> None:
        self.assertEqual(clean_rupee_symbol("?125,000 limit"), "₹125,000 limit")
        self.assertEqual(clean_rupee_symbol("Pay ?100\n?200"), "Pay ₹100\n₹200")

    def test_question_mark_inside_word_is_kept(self) -> None:
        self.assertEqual(clean_rupee_symbol("Q?1 answer"), "Q?1 answer")

    def test_letter_a_before_digit_is_not_rewritten(self) -> None:
        for text in ["Annexure A1", "Form A2", "Size A:125", "A4 paper", "Rs A1000"]:
            self.assertEqual(clean_rupee_symbol(text), text)

    def test_empty_text(self) -> None:
        self.assertEqual(clean_rupee_symbol(""), "")


if __name__ == "__main__":
    unittest.main()
