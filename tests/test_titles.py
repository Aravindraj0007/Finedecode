"""Readable citation titles from stored file names."""

import unittest

from backend.retrieval.titles import display_title
from backend.utils.helpers import strip_upload_prefix

UUID = "1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed"


class DisplayTitleTests(unittest.TestCase):
    def test_overrides_for_the_worst_names(self):
        self.assertEqual(display_title("Commercial Banks – Know Your Customer) Directions,.pdf", "RBI"),
                         "RBI Know Your Customer (KYC) Directions")
        self.assertEqual(display_title("YONO SBI(1).pdf", "SBI"), "YONO SBI (part 1)")
        self.assertEqual(display_title("1311585986837_NRI_CAR_LOAN_POWER_OF_ATTORNEY.pdf", "SBI"),
                         "NRI Car Loan Power of Attorney")

    def test_strips_date_prefix_and_extension_and_keeps_acronyms(self):
        self.assertEqual(display_title("280223-Advances related Service Charges w.e.f 01.04.2023.pdf", "SBI"),
                         "Advances Related Service Charges w.e.f. 01.04.2023")
        self.assertEqual(display_title("09042020_Locker Service Charges.pdf", "SBI"), "Locker Service Charges")
        self.assertEqual(display_title("Service-charges-IMPS.pdf", "INDIAN_BANK"), "Service Charges IMPS")

    def test_separators_spaces_and_small_words(self):
        self.assertEqual(display_title("NOTICE  REVISION IN ATM  ADWM TRANSACTION SERVICE CHARGES.pdf", "SBI"),
                         "Notice Revision in ATM ADWM Transaction Service Charges")
        self.assertEqual(display_title("Terms-Conditions-for-HDFC-Bank-Home-Loan.pdf", "HDFC"),
                         "Terms Conditions for HDFC Bank Home Loan")
        self.assertEqual(display_title("RBI Limiting Liability Unauthorised Electronic Banking Transactions pdf.pdf",
                                       "RBI"),
                         "RBI Limiting Liability Unauthorised Electronic Banking Transactions")

    def test_upload_shows_original_file_name(self):
        self.assertEqual(display_title(f"{UUID}_My_Statement.pdf", "UPLOADED"), "My_Statement.pdf")
        self.assertEqual(strip_upload_prefix(f"{UUID}_a.pdf"), "a.pdf")
        self.assertEqual(strip_upload_prefix("plain.pdf"), "plain.pdf")


if __name__ == "__main__":
    unittest.main()
