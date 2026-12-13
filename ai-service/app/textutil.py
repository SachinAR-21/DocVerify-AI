"""Small helpers for dates and text comparison."""

import re
import unicodedata
from datetime import date, datetime

DATE_FORMATS = [
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
]

DATE_PATTERN = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2} [A-Za-z]{3,9} \d{4}|[A-Za-z]{3,9} \d{1,2}, \d{4})\b"
)


def parse_date(value) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def dates_in_text(text: str) -> set[date]:
    found = set()
    for match in DATE_PATTERN.findall(text or ""):
        parsed = parse_date(match)
        if parsed:
            found.add(parsed)
    return found


def normalize(text) -> str:
    """lowercase, without accents and punctuation: 'José  Pérez-López' -> 'jose perez lopez'"""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9.]+", " ", text.lower())
    return " ".join(text.split())


def same_name(a, b) -> bool:
    """Names match if they contain the same words, in any order (e.g. 'RAMAN Priya' == 'Priya Raman')."""
    return sorted(normalize(a).split()) == sorted(normalize(b).split())
