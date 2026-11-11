"""Detect which institutions a user query is about.

The codes returned here match the ``institution`` field stored in the Qdrant
payload, so they can be used directly as metadata filters.
"""

import re

# Hand-written aliases per institution code. Only names that clearly refer to
# one institution are listed (see detect_institutions for why).
INSTITUTION_ALIASES: dict[str, list[str]] = {
    "SBI": ["sbi", "state bank of india", "state bank"],
    "HDFC": ["hdfc"],
    "ICICI": ["icici"],
    "AXIS": ["axis bank", "axis"],
    "KOTAK": ["kotak", "kotak mahindra"],
    "BOB": ["bank of baroda", "bob", "baroda"],
    "CANARA": ["canara"],
    "UNION": ["union bank of india", "union bank", "ubi"],
    "INDIAN_BANK": ["indian bank"],
    "RBI": ["rbi", "reserve bank of india", "reserve bank"],
}

# (alias, code) pairs, longest alias first, so "union bank of india" is tried
# before "indian bank" and claims its span first.
_ALIASES_LONGEST_FIRST: list[tuple[str, str]] = sorted(
    ((alias, code) for code, aliases in INSTITUTION_ALIASES.items() for alias in aliases),
    key=lambda pair: len(pair[0]),
    reverse=True,
)


def detect_institutions(query: str) -> list[str]:
    """Return the institution codes mentioned in ``query``, in order of appearance.

    Matching is case-insensitive and on word boundaries ("sbi" does not match
    inside "sbicard"). Longer aliases are matched first and their text span is
    consumed, so "Union Bank of India" yields only UNION and not INDIAN_BANK.

    The table favours precision over recall: a wrong match restricts the
    search to the wrong bank and hides the right evidence, while a missed
    match only falls back to the old unfiltered search. So ambiguous words
    (for example "union" or "indian" on their own) are deliberately left out.
    """
    text = (query or "").lower()
    consumed = [False] * len(text)
    found: list[tuple[int, str]] = []  # (start position, code)

    for alias, code in _ALIASES_LONGEST_FIRST:
        for match in re.finditer(rf"\b{re.escape(alias)}\b", text):
            start, end = match.span()
            if any(consumed[start:end]):
                continue
            consumed[start:end] = [True] * (end - start)
            found.append((start, code))

    codes: list[str] = []
    for _, code in sorted(found):
        if code not in codes:
            codes.append(code)
    return codes
