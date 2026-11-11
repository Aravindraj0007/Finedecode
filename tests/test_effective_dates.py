"""Effective-date extraction from document text and filenames."""

import unittest
from datetime import date

from backend.ingestion.dates import dates_in_filename, dates_in_text, extract_effective_date

TODAY = date(2026, 11, 12)


def _text(text: str) -> list[str]:
    return [d.isoformat() for d in dates_in_text(text, TODAY)]


def _file(name: str) -> list[str]:
    return sorted(d.isoformat() for d in dates_in_filename(name, TODAY))


class TextDateTests(unittest.TestCase):
    def test_real_bank_phrasings(self):
        self.assertEqual(_text("Service charges (w.e.f 01.04.2023)"), ["2023-04-01"])
        self.assertEqual(_text("REVISED SERVICE CHARGES WITH EFFECT FROM 25.08.2017"), ["2017-08-25"])
        self.assertEqual(_text("These rates are effective from 1st February 2025."), ["2025-02-01"])
        self.assertEqual(_text("Page last updated on May 2026"), ["2026-05-01"])
        self.assertEqual(_text("Effective date: 15/07/24"), ["2024-07-15"])
        self.assertEqual(_text("W.E.F. 1-11-2025"), ["2025-11-01"])
        self.assertEqual(_text("revised on March 3, 2026"), ["2026-03-03"])

    def test_dates_without_an_effective_phrase_are_ignored(self):
        self.assertEqual(_text("Ref: RBI circular dated 01.07.2015. Branch opened 2010."), [])

    def test_impossible_and_implausible_dates_are_dropped(self):
        self.assertEqual(_text("w.e.f. 31.02.2025"), [])      # no 31 February
        self.assertEqual(_text("w.e.f. 01.13.2025"), [])      # month 13
        self.assertEqual(_text("w.e.f. 01.04.1985"), [])      # too old
        self.assertEqual(_text("w.e.f. 01.04.2030"), [])      # too far ahead
        self.assertEqual(_text("w.e.f. 01.04.2027"), ["2027-04-01"])  # announced in advance


class FilenameDateTests(unittest.TestCase):
    def test_union_bank_wef_and_updated_dates(self):
        name = "service-charges-wef-01-04-2025-updated-on-31-3-26.pdf"
        self.assertEqual(_file(name), ["2025-04-01", "2026-03-31"])

    def test_leading_ddmmyy_block(self):
        self.assertEqual(_file("280223-Revised-Charges.pdf"), ["2023-02-28"])

    def test_codes_in_the_middle_of_a_name_are_not_dates(self):
        self.assertEqual(_file("form-100120-kyc.pdf"), [])
        self.assertEqual(_file("savings_charges.pdf"), [])


class ExtractEffectiveDateTests(unittest.TestCase):
    def test_most_recent_text_date_wins(self):
        pages = ["Charges w.e.f. 01.04.2023", "Locker rent with effect from 01.10.2024", "x"]
        self.assertEqual(extract_effective_date(pages, "doc.pdf", TODAY), ("2024-10-01", "text"))

    def test_text_beats_filename(self):
        result = extract_effective_date(["w.e.f 01.04.2023"], "wef-01-04-2025.pdf", TODAY)
        self.assertEqual(result, ("2023-04-01", "text"))

    def test_filename_is_the_fallback(self):
        name = "wef-01-04-2025-updated-on-31-3-26.pdf"
        self.assertEqual(extract_effective_date(["no dates"], name, TODAY), ("2026-03-31", "filename"))

    def test_only_the_first_pages_are_scanned(self):
        pages = ["a", "b", "c", "Old annexure w.e.f. 01.01.2026"]
        self.assertEqual(extract_effective_date(pages, "doc.pdf", TODAY), (None, None))


if __name__ == "__main__":
    unittest.main()
