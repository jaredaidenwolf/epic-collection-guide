"""Turn raw Wikipedia rows into one record per volume, each with its printings."""
import json
import re
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW = REPO_ROOT / "data" / "raw" / "wikipedia_volumes.json"
OUTPUT = REPO_ROOT / "data" / "processed" / "volumes_clean.json"
# Corrections to the source data, kept apart from OUTPUT because every run overwrites it
HAND_FIXES = REPO_ROOT / "data" / "hand_fixes.json"

LINE_SLUGS = {
    "Epic Collection": "epic",
    "Modern Era Epic Collection": "modern-era",
    "Ultimate Epic Collection": "ultimate",
}
ISBN_RE = re.compile(r"97[89][\d\- ]{10,14}")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_date(text: str) -> str | None:
    for fmt in ("%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None  # "TBA", blanks, oddities: inspect these by hand


def parse_isbn(text: str) -> str | None:
    match = ISBN_RE.search(text)
    if not match:
        return None
    digits = re.sub(r"\D", "", match.group())
    return digits if len(digits) == 13 else None


def to_int(text: str) -> int | None:
    return int(text) if text and text.isdigit() else None


def volume_slug(row: dict) -> str:
    # A one-book series with no volume number (Star Wars: Kanan) is keyed by subtitle
    key = row["#"] or row.get("Subtitle", "")
    return "-".join([slugify(row["series"]), LINE_SLUGS[row["series_line"]], slugify(key)])


def is_cancelled(row: dict) -> bool:
    return row.get("Released", "").strip().lower() == "cancelled"


def apply_hand_fixes(volumes: list[dict], fixes: dict[str, dict]) -> None:
    """Overwrite fields with hand corrections: {slug: {field: value, "_note": why}}.

    Fails on an unknown slug or field, so a re-scrape that renames a volume
    can't silently drop a fix.
    """
    by_slug = {v["slug"]: v for v in volumes}
    for slug, fields in fixes.items():
        if slug not in by_slug:
            raise ValueError(f"hand_fixes.json: no volume with slug {slug!r}")
        for field, value in fields.items():
            if field == "_note":
                continue
            if field not in by_slug[slug]:
                raise ValueError(f"hand_fixes.json: {slug!r} has no field {field!r}")
            by_slug[slug][field] = value


def clean(rows: list[dict], hand_fixes: dict[str, dict] | None = None) -> list[dict]:
    volumes: dict[str, dict] = {}
    for row in rows:
        # Cancelled printings are skipped, so a volume whose rows are all cancelled never appears
        if is_cancelled(row):
            continue
        number = row["#"]
        slug = volume_slug(row)
        volume = volumes.setdefault(slug, {
            "slug": slug,
            "series_line": row["series_line"],
            "series": row["series"],
            "series_group": row["series_group"],
            "volume_number": to_int(number),
            "number_label": number,  # e.g. "Droids & Ewoks" in Star Wars; "" if unnumbered
            "subtitle": row.get("Subtitle") or None,
            "years_covered": row.get("Years covered") or None,
            "issues_collected": row.get("Issues collected") or None,
            "legacy_number": row.get("Legacy") or None,
            "writers": row.get("Writers") or None,
            "artists": row.get("Artists") or None,
            "page_count": to_int(row.get("Pages", "")),
            "spine_lettering": row.get("spine_lettering"),
            "editions": [],
        })
        isbn = parse_isbn(row.get("ISBN", ""))
        if isbn and all(e["isbn"] != isbn for e in volume["editions"]):
            volume["editions"].append({
                "isbn": isbn,
                "release_date": parse_date(row.get("Released", "")),
                "isbn_note": row.get("ISBN"),  # e.g. which cover variant
            })
    for volume in volumes.values():
        volume["editions"].sort(key=lambda e: e["release_date"] or "9999")
        for i, edition in enumerate(volume["editions"], start=1):
            edition["printing"] = i
    result = list(volumes.values())
    apply_hand_fixes(result, hand_fixes or {})
    return result


if __name__ == "__main__":
    rows = json.loads(RAW.read_text())["rows"]
    fixes = json.loads(HAND_FIXES.read_text()) if HAND_FIXES.exists() else {}
    volumes = clean(rows, fixes)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(volumes, indent=2, ensure_ascii=False))
    undated = sum(1 for v in volumes for e in v["editions"] if not e["release_date"])
    no_isbn = sum(1 for v in volumes if not v["editions"])
    print(f"{len(volumes)} volumes, {undated} undated printings, {no_isbn} volumes without an ISBN")
    cancelled = [r for r in rows if is_cancelled(r)]
    kept = {v["slug"] for v in volumes}
    dropped = sorted({volume_slug(r) for r in cancelled} - kept)
    print(f"Skipped {len(cancelled)} cancelled printings; dropped {len(dropped)} volumes: {', '.join(dropped)}")
    print(f"Applied hand fixes to {len(fixes)} volumes from {HAND_FIXES.relative_to(REPO_ROOT)}")
    print(f"Wrote {OUTPUT.relative_to(REPO_ROOT)}; inspect the gaps before seeding.")
