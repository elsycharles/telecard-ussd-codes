"""Small helpers shared by the scrapers: names, ids, plan contents, validities."""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup


def soup(html: str) -> BeautifulSoup:
    page = BeautifulSoup(html, "html.parser")
    for tag in page(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return page


def clean(text: str | None) -> str:
    """One line, single spaces, straight apostrophes."""
    if not text:
        return ""
    text = text.replace("’", "'").replace("‘", "'").replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip()


def slug(text: str) -> str:
    """'M'Ora +2000' -> 'mora-plus-2000': stable ids made from names."""
    text = unicodedata.normalize("NFKD", clean(text).lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("'", "").replace("+", " plus ")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


# Written in capitals because they are abbreviations, not because a page shouts.
ACRONYMS = {"SMS", "TV", "SOS"}


def title_case(text: str) -> str:
    """'PREMIUM' -> 'Premium', 'NET' -> 'Net'; 'SMS', 'One' and '500' are left as they are."""
    if text in ACRONYMS or not text.isupper() or len(text) <= 2:
        return text
    return text.capitalize()


def amount(text: str) -> int | None:
    """'12 500 TZS' -> 12500, '1 000 Ar TTC' -> 1000, '2,000 Ar' -> 2000."""
    digits = re.sub(r"[^\d]", "", text.split("Ar")[0].split("TZS")[0])
    return int(digits) if digits else None


def grouped(value: int) -> str:
    """1000 -> '1 000', as Madagascar writes amounts."""
    return f"{value:,}".replace(",", " ")


_VALIDITY = re.compile(r"(\d+)\s*(h|heures?|hours?|j|jours?|days?)\b", re.I)


def validity(text: str) -> str | None:
    """'Valide 1 jour' -> '24h', '48H' -> '48h', '7 jours' -> '7d', '30 j' -> '30d'."""
    match = _VALIDITY.search(text)
    if not match:
        return None
    count, unit = int(match.group(1)), match.group(2).lower()
    if unit.startswith("h"):
        return f"{count}h"
    return "24h" if count == 1 else f"{count}d"


# Marketing that follows the quantity on the Yas pages, and what is kept of it.
_YAS_PHRASES = (
    (r"\s*pour surfer sur le réseau N°1 à Madagascar\.?", ""),
    (r"\s*d'Internet sur le réseau N°1 à Madagascar\.?", ""),
    (r"\s*pour rester connecté à l'étranger", ""),
    (r"\s*de crédits? d'appels? inclus", " de crédit"),
    (r"\s*d'appels locaux et/ou vers Madagascar", ""),
    (r"\s*minutes? vers l'international\*?", " min international"),
    (r"\s*vers mon réseau", " vers Yas"),
)


def plan_item(text: str) -> str:
    """'1,2 Go pour surfer sur le réseau N°1 à Madagascar' -> '1,2 Go'; '100sms' -> '100 SMS'."""
    text = clean(text).rstrip("*").strip()
    text = re.sub(r"(\d)\s*(Go|Mo)(?=[A-Za-zÀ-ÿ'])", r"\1 \2 ", text)  # '4,5 God'Internet'
    for pattern, replacement in _YAS_PHRASES:
        text = re.sub(pattern, replacement, text, flags=re.I)
    text = re.sub(r"(\d)\s*(sms|SMS)\b", r"\1 SMS", text)
    text = re.sub(r"(\d)\s*(mo|Mo|MO)\b", r"\1 Mo", text)
    text = re.sub(r"(\d)\s*(go|Go|GO)\b", r"\1 Go", text)
    text = re.sub(r"(\d)\.(\d)\s*(Go|Mo)\b", r"\1,\2 \3", text)
    text = re.sub(r"\bMin\b", "min", text)
    text = re.sub(r"\b(\d{4,})(?= Ar\b)", lambda m: grouped(int(m.group(1))), text)
    return clean(text)


def duration(text: str) -> str:
    """'15 minutes' -> '15 min', '1 hour 30 minutes' -> '1 h 30', '10 heures' -> '10 h'."""
    text = clean(text).lower()
    hours = re.search(r"(\d+)\s*(?:h|hours?|heures?)\b", text)
    minutes = re.search(r"(\d+)\s*(?:min|minutes?|mn)\b", text)
    if hours and minutes:
        return f"{hours.group(1)} h {minutes.group(1)}"
    if hours:
        return f"{hours.group(1)} h"
    if minutes:
        return f"{minutes.group(1)} min"
    return clean(text)
