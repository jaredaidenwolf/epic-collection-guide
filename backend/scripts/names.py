"""Split Wikipedia creator cells into names, and settle on one name per person.

Shared by the seed script (guide §6.5) and anything else that reads creator cells.
Imports nothing from app/, so its tests run without a database or .env.
"""
import re
import unicodedata
from collections import Counter, defaultdict

# Separators: commas, "&", and the whole words "and" / "with". "with" marks
# secondary contributors ("Roy Thomas with Archie Goodwin"); they're still credits.
# \b keeps names containing these letters ("Sandoval", "Withers") intact.
NAME_SPLIT = re.compile(r"\s*(?:,|&|\band\b|\bwith\b)\s*")
PLACEHOLDERS = {"", "TBA", "TBC", "Various"}
ROLES = (("writer", "writers"), ("artist", "artists"))  # credit role, field in the JSON

# One person under two names that creator_slug can't merge, keyed by the slug of the
# name to replace. Each pair was checked on 2026-12-24, mostly against Wikipedia (both
# names lead to one article) or the artist's credits on the collected issues.
# Left alone because nothing settled them: "Tom Smith" (x-factor-epic-4),
# "John Romita" with no Sr./Jr. (spider-girl-modern-era-7) and "Haim Kano".
ALIASES = {
    # Misspellings on the page
    "brendan-peterson": "Brandon Peterson",
    "gill-kane": "Gil Kane",
    "mike-mignolia": "Mike Mignola",
    "pepe-laraz": "Pepe Larraz",
    "rick-buckler": "Rich Buckler",
    "sala-espin": "Salva Espin",
    "todd-smith": "Tod Smith",
    # Short, long or former versions of a name
    "aaron-kim-jacinto": "Kim Jacinto",
    "art-adams": "Arthur Adams",
    "berni-wrightson": "Bernie Wrightson",
    "chris-cooper": "Christian Cooper",
    "chris-yost": "Christopher Yost",
    "daniel-chichester": "D.G. Chichester",
    "david-kraft": "David Anthony Kraft",
    "denny-o-neil": "Dennis O'Neil",
    "fiona-kai-avery": "Fiona Avery",
    "jackson-guice": "Butch Guice",
    "james-owsley": "Jim Owsley",
    "leinil-yu": "Leinil Francis Yu",
    "melvin-rubi": "Mel Rubi",
    "michael-carlin": "Mike Carlin",
    "michael-perkins": "Mike Perkins",
    "miguel-angel-sepulveda": "Miguel Sepulveda",
    "mike-bair": "Michael Bair",
    "mike-deodato": "Mike Deodato Jr.",
    "mitchell-breitweiser": "Mitch Breitweiser",
    "patrick-zircher": "Patch Zircher",
    "peter-gillis": "Peter B. Gillis",
    "sean-kelley-mckeever": "Sean McKeever",
    "walter-simonson": "Walt Simonson",
}


def split_names(text: str | None) -> list[str]:
    names = (n for n in NAME_SPLIT.split(text or "") if n not in PLACEHOLDERS)
    return [ALIASES.get(creator_slug(n), n) for n in names]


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


def display_names(items: list[dict]) -> dict[str, str]:
    """For each creator slug, the spelling to show.

    An accented spelling wins first: accents get dropped in typing far more often
    than added, so "George Pérez" (1 cell) beats "George Perez" (13). Otherwise the
    most common wins ("John Romita Jr." 24 cells, "John Romita Jr" 3); ties go to
    the first seen. Either way the result doesn't depend on seeding order.
    """
    spellings: dict[str, Counter] = defaultdict(Counter)
    for item in items:
        for _, field in ROLES:
            for name in split_names(item[field]):
                spellings[creator_slug(name)][name] += 1
    return {slug: max(counts, key=lambda n: (has_accents(n), counts[n]))
            for slug, counts in spellings.items()}
