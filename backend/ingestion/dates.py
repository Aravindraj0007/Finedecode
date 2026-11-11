"""Effective-date extraction for document freshness.

Bank circulars and charge schedules state when they take effect
("w.e.f. 01.04.2025", "WITH EFFECT FROM 25.08.2017", "effective from 1st
February 2025", "updated on May 2026").  We look for such phrases in the
first pages and keep the most recent plausible date; if the text has none,
we fall back to dates in the filename ("280223-...", "wef-01-04-2025").

Choices worth knowing:
- Dates are read day-first (Indian convention); 2-digit years mean 20yy.
- Only dates right after an "effective"-style phrase are used from the text;
  any other date (a referenced circular, a letter date) is ignored.
- Text beats filename: the document body is the authoritative source.
- "Plausible" = between 1990 and one year after today (circulars are
  sometimes issued ahead of their effective date).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

PAGES_TO_SCAN = 3
EARLIEST_YEAR = 1990

_MONTHS = {
    name: number
    for number, names in enumerate(
        [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
         ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
         ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december")],
        start=1,
    )
    for name in names
}
_MONTH = r"(?P<month_name>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"

# Phrases that introduce an effective date.
_PHRASE = (
    r"(?:w\.?\s*e\.?\s*f\.?|with\s+effect\s+from|effective\s+(?:from|date|on)?|"
    r"(?:last\s+)?(?:updated|revised|modified)\s+(?:on|as\s+on)?|as\s+on)"
)
# One of three date shapes: 01.04.2025 | 1st February 2025 / February 1, 2025 | May 2026.
_DATE = (
    r"(?:(?P<d>\d{1,2})[./-](?P<m>\d{1,2})[./-](?P<y>\d{4}|\d{2})(?!\d)"
    r"|(?:(?P<d2>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r",?\s+(?P<y2>\d{4})"
    r"|" + _MONTH.replace("month_name", "month_name3") + r"\s+(?:(?P<d3>\d{1,2})(?:st|nd|rd|th)?,?\s+)?(?P<y3>\d{4})))"
)
_TEXT_RE = re.compile(_PHRASE + r"\s*[:\-–]?\s*" + _DATE, re.IGNORECASE)

# Filename dates: separated (01-04-2025, 31-3-26) or a leading ddmmyy block ("280223-").
_FILENAME_SEPARATED_RE = re.compile(r"(?<!\d)(\d{1,2})[-_.](\d{1,2})[-_.](\d{4}|\d{2})(?!\d)")
# Only at the start of the name: elsewhere six digits are too often a code.
_FILENAME_COMPACT_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})(?!\d)")


def _make_date(day: str | None, month: int | str, year: str, today: date) -> date | None:
    """Build a date if the parts form a real, plausible calendar date."""
    year_number = int(year)
    if year_number < 100:
        year_number += 2000
    try:
        value = date(year_number, int(month), int(day or 1))
    except ValueError:
        return None
    if value.year < EARLIEST_YEAR or value > today + timedelta(days=366):
        return None
    return value


def _date_from_match(match: re.Match, today: date) -> date | None:
    if match.group("d"):
        return _make_date(match.group("d"), match.group("m"), match.group("y"), today)
    if match.group("y2"):
        month = _MONTHS[match.group("month_name").lower()]
        return _make_date(match.group("d2"), month, match.group("y2"), today)
    month = _MONTHS[match.group("month_name3").lower()]
    return _make_date(match.group("d3"), month, match.group("y3"), today)


def dates_in_text(text: str, today: date | None = None) -> list[date]:
    """All plausible dates that follow an 'effective'-style phrase in the text."""
    today = today or date.today()
    found = (_date_from_match(m, today) for m in _TEXT_RE.finditer(text or ""))
    return [d for d in found if d]


def dates_in_filename(file_name: str, today: date | None = None) -> list[date]:
    """All plausible day-first dates embedded in a filename."""
    today = today or date.today()
    stem = Path(file_name).stem
    found = [_make_date(d, m, y, today) for d, m, y in _FILENAME_SEPARATED_RE.findall(stem)]
    found += [_make_date(d, m, y, today) for d, m, y in _FILENAME_COMPACT_RE.findall(stem)]
    return [d for d in found if d]


def extract_effective_date(
    page_texts: list[str],
    file_name: str,
    today: date | None = None,
) -> tuple[str | None, str | None]:
    """Return (ISO effective date, source) where source is "text"/"filename".

    Returns (None, None) when no plausible date is found.
    """
    text_dates = dates_in_text("\n".join(page_texts[:PAGES_TO_SCAN]), today)
    if text_dates:
        return max(text_dates).isoformat(), "text"
    filename_dates = dates_in_filename(file_name, today)
    if filename_dates:
        return max(filename_dates).isoformat(), "filename"
    return None, None
