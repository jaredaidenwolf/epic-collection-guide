"""Split a Wikipedia creator cell into individual names.

Shared by the seed script (guide §6.5) and anything else that reads creator cells.
"""
import re
import unicodedata

# Separators: commas, "&", and the whole words "and" / "with". "with" marks
# secondary contributors ("Roy Thomas with Archie Goodwin"); they're still credits.
# \b keeps names containing these letters ("Sandoval", "Withers") intact.
NAME_SPLIT = re.compile(r"\s*(?:,|&|\band\b|\bwith\b)\s*")
PLACEHOLDERS = {"", "TBA", "TBC", "Various"}


def split_names(text: str | None) -> list[str]:
    return [n for n in NAME_SPLIT.split(text or "") if n not in PLACEHOLDERS]


def creator_slug(name: str) -> str:
    """Slug that merges spelling variants of one person.

    Accents are folded first, so "George Pérez" and "George Perez" share
    george-perez (a plain slugify would give george-p-rez). Punctuation and case
    are dropped, so "John Romita Jr." and "John Romita Jr" merge too.
    """
    # Strip only the accent marks: dropping every non-ASCII character would also
    # drop the curly apostrophe, splitting "Dennis O’Neil" from "Dennis O'Neil".
    decomposed = unicodedata.normalize("NFKD", name)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def has_accents(name: str) -> bool:
    return any(unicodedata.combining(c) for c in unicodedata.normalize("NFKD", name))
