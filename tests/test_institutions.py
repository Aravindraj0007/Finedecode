"""Offline checks for institution alias detection."""

import unittest

from backend.retrieval.institutions import detect_institutions


class DetectInstitutionsTests(unittest.TestCase):
    def test_sbi_abbreviation(self):
        self.assertEqual(detect_institutions("What is the minimum balance for an SBI savings account?"), ["SBI"])

    def test_state_bank_of_india_full_name(self):
        self.assertEqual(detect_institutions("State Bank of India home loan rates"), ["SBI"])

    def test_union_bank_of_india_does_not_also_match_indian_bank(self):
        self.assertEqual(detect_institutions("Union Bank of India credit card fees"), ["UNION"])

    def test_indian_bank(self):
        self.assertEqual(detect_institutions("Indian Bank locker charges"), ["INDIAN_BANK"])

    def test_no_bank(self):
        self.assertEqual(detect_institutions("What documents are needed to open a savings account?"), [])

    def test_two_banks_in_order_of_appearance(self):
        self.assertEqual(detect_institutions("Compare HDFC and ICICI and hdfc again"), ["HDFC", "ICICI"])

    def test_rbi(self):
        self.assertEqual(detect_institutions("What does the Reserve Bank of India say about KYC?"), ["RBI"])
        self.assertEqual(detect_institutions("RBI liability rules for fraud"), ["RBI"])

    def test_word_boundaries(self):
        self.assertEqual(detect_institutions("sbicard offers"), [])


if __name__ == "__main__":
    unittest.main()
