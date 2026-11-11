"""Regex-based redaction of Indian personal data in uploaded documents.

Only user uploads are redacted (bank policy PDFs contain no customer data).
Precision is preferred over recall: a false positive destroys a fact the user
asked about (an amount, a date, a reference number), while the uploaded text
only ever goes to this user's own session.  The trade-offs per type:

- Aadhaar : 12 digits as 4-4-4 groups or 12 contiguous digits, first digit 2-9
            (UIDAI never issues 0/1), AND a valid Verhoeff checksum.  The
            checksum rejects ~90% of random 12-digit numbers (UTR/RRN refs,
            years like "2023 2024 2025"); the cost is that a mistyped Aadhaar
            is not redacted.
- PAN     : AAAAA9999A in capitals, 4th letter restricted to the holder types
            PAN actually uses (P, C, H, F, A, T, B, L, J, G).
- Mobile  : 10 digits starting 6-9, optional +91/91/0 prefix.  Skipped when
            preceded by a reference/amount word ("Ref No", "UTR", "Rs") because
            bank statements are full of 10-digit reference numbers.  An
            unlabelled 10-digit reference starting 6-9 is still redacted.
- Email   : any address.
- Account : only digits right after "a/c", "account no" or "account number";
            a bare digit run is far too ambiguous to call an account number.
- IFSC    : NOT redacted - it identifies a branch, not a person.
"""

from __future__ import annotations

import re

# Verhoeff checksum tables (the algorithm UIDAI uses for Aadhaar).
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(digits: str) -> bool:
    """Return True if the digit string passes the Verhoeff checksum."""
    check = 0
    for position, digit in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[position % 8][int(digit)]]
    return check == 0


_EMAIL_RE = re.compile(r"\b[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")

# Keep the label ("A/c No.: ") and replace only the number after it.
_ACCOUNT_RE = re.compile(
    r"(?P<label>\b(?:a/c|account\s+(?:no|number))\.?(?:\s*no\.?)?\s*[:#-]?\s*)"
    r"(?P<number>\d[\d -]{7,22}\d)(?!\d)",
    re.IGNORECASE,
)

# Not inside a longer number, amount (1,00,000) or decimal.
_AADHAAR_RE = re.compile(r"(?<![\d,.])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?![\d]|[.,]\d)")

_PAN_RE = re.compile(r"\b[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]\b")

_MOBILE_RE = re.compile(
    r"(?<![\w.,+])(?:(?:\+?91)[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?![\d]|[.,]\d)"
)
# Words that, just before a 10-digit number, mean it is not a phone number.
_NOT_A_PHONE_CONTEXT = re.compile(
    r"(?:ref|reference|txn|transaction|utr|rrn|cheque|chq|cif|customer\s+id|"
    r"order|invoice|rs|inr|₹)\.?\s*(?:no|number|id)?\.?\s*[:#-]?\s*$",
    re.IGNORECASE,
)


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Replace Indian PII with tokens like [AADHAAR]; return text and counts.

    Counts (never values) are returned so the caller can log what was removed.
    """
    counts = {"email": 0, "account_number": 0, "aadhaar": 0, "pan": 0, "mobile": 0}
    if not text:
        return text, counts

    def substitute(pattern: re.Pattern, kind: str, token: str, keep_if=None) -> None:
        nonlocal text

        def replace(match: re.Match) -> str:
            if keep_if and keep_if(match):
                return match.group(0)
            counts[kind] += 1
            return token(match) if callable(token) else token

        text = pattern.sub(replace, text)

    # Order matters: labelled account numbers first so a 12-digit account
    # number is reported as an account, not an Aadhaar.
    substitute(_EMAIL_RE, "email", "[EMAIL]")
    substitute(_ACCOUNT_RE, "account_number", lambda m: m.group("label") + "[ACCOUNT_NUMBER]")
    substitute(
        _AADHAAR_RE, "aadhaar", "[AADHAAR]",
        keep_if=lambda m: not verhoeff_valid(re.sub(r"\D", "", m.group(0))),
    )
    substitute(_PAN_RE, "pan", "[PAN]")
    substitute(
        _MOBILE_RE, "mobile", "[MOBILE]",
        keep_if=lambda m: bool(_NOT_A_PHONE_CONTEXT.search(m.string[max(0, m.start() - 25):m.start()])),
    )
    return text, counts
