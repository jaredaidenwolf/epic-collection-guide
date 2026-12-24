"""Split a Wikipedia creator cell into individual names.

Shared by the seed script (guide §6.5) and anything else that reads creator cells.
"""
import re

# Separators: commas, "&", and the whole words "and" / "with". "with" marks
# secondary contributors ("Roy Thomas with Archie Goodwin"); they're still credits.
# \b keeps names containing these letters ("Sandoval", "Withers") intact.
NAME_SPLIT = re.compile(r"\s*(?:,|&|\band\b|\bwith\b)\s*")
PLACEHOLDERS = {"", "TBA", "TBC", "Various"}


def split_names(text: str | None) -> list[str]:
    return [n for n in NAME_SPLIT.split(text or "") if n not in PLACEHOLDERS]
