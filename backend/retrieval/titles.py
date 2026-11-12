"""Readable document titles for citations.

Source PDFs keep the file names they were downloaded with
("280223-Advances related Service Charges w.e.f 01.04.2023.pdf",
"YONO SBI(1).pdf"), which are poor labels for a user. display_title() turns
a file name into a title with a few fixed rules, and a small override table
fixes the names the rules cannot.

It only reformats the name; it never adds a link or facts that are not in it.
"""

import re

from backend.utils.helpers import strip_upload_prefix

UPLOADED_INSTITUTION = "UPLOADED"

# Names the rules below handle badly, keyed by the exact stored file name.
TITLE_OVERRIDES: dict[str, str] = {
    "Commercial Banks – Know Your Customer) Directions,.pdf": "RBI Know Your Customer (KYC) Directions",
    "YONO SBI(1).pdf": "YONO SBI (part 1)",
    "YONO SBI(2).pdf": "YONO SBI (part 2)",
    "1311585986837_NRI_CAR_LOAN_POWER_OF_ATTORNEY.pdf": "NRI Car Loan Power of Attorney",
    "Interst_rate_on_advances.pdf": "Interest Rate on Advances",
    "Interest_Rate_on_deposists.pdf": "Interest Rate on Deposits",
    "Home Loan Interest Rate - Starting @ 7.60%_ p.a.(2026).pdf": "Home Loan Interest Rates (2026)",
    "TermsOfUse.pdf": "Terms of Use",
    "current_ac_tc.pdf": "Current Account Terms and Conditions",
}

# Always written in capitals.
ACRONYMS = {
    "SBI", "HDFC", "RBI", "ATM", "KYC", "NRI", "MITC", "IMPS", "NEFT", "RTGS", "FD", "RD",
    "SB", "MSF", "RLLR", "EMI", "ICICI", "YONO", "UPI", "ROI", "APR", "ADWM", "KCC", "SOC",
}
# Written in lower case unless they start the title.
SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to"}
# "with effect from", however the file name spells it.
_WEF_SPELLINGS = {"wef", "w.e.f", "w.e.f."}

# "280223-" or "09042020_": a date (or numeric id) at the start of the name.
_LEADING_DIGITS = re.compile(r"^\d{6,}[\s_-]+")


def _format_word(word: str, is_first: bool) -> str:
    if word.lower() in _WEF_SPELLINGS:
        return "w.e.f."
    if word.upper() in ACRONYMS:
        return word.upper()
    if word.lower() in SMALL_WORDS and not is_first:
        return word.lower()
    return word[:1].upper() + word[1:].lower()


def display_title(document_name: str, institution: str = "") -> str:
    """A human-readable title for a stored document name.

    Uploaded documents show the user's own file name (without our uuid
    prefix). Other documents: override table, else strip the extension and a
    leading date, turn - and _ into spaces and title-case the words.
    """
    if institution == UPLOADED_INSTITUTION:
        return strip_upload_prefix(document_name)
    if document_name in TITLE_OVERRIDES:
        return TITLE_OVERRIDES[document_name]

    name = strip_upload_prefix(document_name)
    name = re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+pdf$", "", name, flags=re.IGNORECASE)  # "... Transactions pdf.pdf"
    name = _LEADING_DIGITS.sub("", name)
    words = re.sub(r"[-_\s]+", " ", name).split()
    if not words:
        return document_name
    return " ".join(_format_word(word, index == 0) for index, word in enumerate(words))
