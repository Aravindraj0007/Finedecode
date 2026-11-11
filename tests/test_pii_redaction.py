"""PII redaction for uploaded documents: positives and (mostly) negatives."""

import unittest

from backend.guardrails.pii import redact_pii, verhoeff_valid


def _valid_aadhaar(first_eleven: str) -> str:
    """Append the Verhoeff check digit that makes an 11-digit prefix valid."""
    return next(first_eleven + d for d in "0123456789" if verhoeff_valid(first_eleven + d))


AADHAAR = _valid_aadhaar("23456789012")          # 12 contiguous digits
AADHAAR_SPACED = f"{AADHAAR[:4]} {AADHAAR[4:8]} {AADHAAR[8:]}"
INVALID_AADHAAR = AADHAAR[:-1] + str((int(AADHAAR[-1]) + 1) % 10)


class AadhaarTests(unittest.TestCase):
    def test_contiguous_and_grouped_forms_are_redacted(self):
        for value in (AADHAAR, AADHAAR_SPACED, AADHAAR_SPACED.replace(" ", "-")):
            text, counts = redact_pii(f"Aadhaar: {value} linked")
            self.assertEqual(text, "Aadhaar: [AADHAAR] linked", value)
            self.assertEqual(counts["aadhaar"], 1)

    def test_failed_checksum_is_kept(self):
        # e.g. a 12-digit UTR/RRN reference in a statement.
        text, counts = redact_pii(f"UTR {INVALID_AADHAAR}")
        self.assertIn(INVALID_AADHAAR, text)
        self.assertEqual(counts["aadhaar"], 0)

    def test_numbers_starting_with_0_or_1_and_longer_numbers_are_kept(self):
        for value in ("1234 5678 9012", "0123 4567 8901", "9" + AADHAAR, AADHAAR + "5"):
            text, _ = redact_pii(f"No {value} here")
            self.assertIn(value, text)

    def test_amounts_and_dates_are_kept(self):
        sample = "Balance 1,00,000.00 on 01.04.2025; limit 25,00,00,000 and 2,345.6789"
        self.assertEqual(redact_pii(sample)[0], sample)


class PanTests(unittest.TestCase):
    def test_pan_is_redacted(self):
        text, counts = redact_pii("PAN ABCPE1234F submitted")
        self.assertEqual(text, "PAN [PAN] submitted")
        self.assertEqual(counts["pan"], 1)

    def test_pan_like_codes_with_wrong_holder_letter_or_case_are_kept(self):
        # IFSC (SBIN0001234) is not PII and must survive.
        for value in ("ABCDE1234F", "abcpe1234f", "SBIN0001234"):
            self.assertIn(value, redact_pii(f"code {value}")[0])


class MobileTests(unittest.TestCase):
    def test_mobile_formats_are_redacted(self):
        for value in ("9876543210", "+91 98765 43210", "+91-9876543210", "09876543210", "919876543210"):
            text, counts = redact_pii(f"Call {value} now")
            self.assertEqual(text, "Call [MOBILE] now", value)
            self.assertEqual(counts["mobile"], 1)

    def test_reference_numbers_and_amounts_are_kept(self):
        for sample in (
            "Ref No: 9876543210",
            "UTR 8765432109",
            "Cheque No. 7654321098",
            "Rs. 9876543210",
            "₹9876543210",
            "Toll free 1800 1234 567",
            "Amount 9876543210.50",
            "Txn id 98765432101234",       # longer than a phone number
        ):
            self.assertEqual(redact_pii(sample)[0], sample, sample)

    def test_numbers_starting_below_6_are_kept(self):
        self.assertEqual(redact_pii("id 5876543210")[0], "id 5876543210")


class EmailAndAccountTests(unittest.TestCase):
    def test_email_is_redacted(self):
        text, counts = redact_pii("Write to ravi.kumar+bank@example.co.in today")
        self.assertEqual(text, "Write to [EMAIL] today")
        self.assertEqual(counts["email"], 1)

    def test_account_number_needs_a_context_word(self):
        for label in ("A/c No.: ", "a/c ", "Account No. ", "Account Number: ", "ACCOUNT NO "):
            text, counts = redact_pii(f"{label}12345678901 held")
            self.assertEqual(text, f"{label}[ACCOUNT_NUMBER] held", label)
            self.assertEqual(counts["account_number"], 1)

    def test_bare_digit_run_is_not_called_an_account(self):
        text, counts = redact_pii("Branch code 12345678901")
        self.assertEqual(counts["account_number"], 0)
        self.assertIn("12345678901", text)

    def test_ifsc_is_kept(self):
        sample = "IFSC: SBIN0001234, MICR 600002001"
        self.assertEqual(redact_pii(sample)[0], sample)


class GeneralTests(unittest.TestCase):
    def test_counts_cover_every_type_and_empty_text(self):
        text, counts = redact_pii("")
        self.assertEqual(text, "")
        self.assertEqual(set(counts), {"email", "account_number", "aadhaar", "pan", "mobile"})
        self.assertEqual(sum(counts.values()), 0)

    def test_mixed_statement(self):
        sample = (
            f"Name: R Kumar  PAN: ABCPK1234L  Aadhaar: {AADHAAR_SPACED}\n"
            "Mobile: +91 98765 43210  Email: r.kumar@example.com\n"
            "A/c No: 30012345678  IFSC: SBIN0001234\n"
            "01/04/2025  NEFT Ref No 8123456789  Rs 1,25,000.00"
        )
        text, counts = redact_pii(sample)
        self.assertEqual(counts, {"email": 1, "account_number": 1, "aadhaar": 1, "pan": 1, "mobile": 1})
        for kept in ("SBIN0001234", "01/04/2025", "8123456789", "1,25,000.00", "R Kumar"):
            self.assertIn(kept, text)


if __name__ == "__main__":
    unittest.main()
