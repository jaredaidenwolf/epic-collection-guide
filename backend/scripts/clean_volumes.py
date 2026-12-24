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
# 13 digits, each optionally after one hyphen or space, and no digit straight after:
# "978-1302900001 2nd printing" must not run on into the next number.
ISBN_RE = re.compile(r"(?<!\d)97[89](?:[- ]?\d){10}(?!\d)")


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
    if not slugify(key):
        raise ValueError(f"{row['series']} ({row['series_line']}): a row has no '#' or subtitle to key it by")
    return "-".join([slugify(row["series"]), LINE_SLUGS[row["series_line"]], slugify(key)])


def is_cancelled(row: dict) -> bool:
    return row.get("Released", "").strip().lower() == "cancelled"


def apply_hand_fixes(volumes: list[dict], fixes: dict[str, dict]) -> None:
    """Apply hand corrections: {slug: {field: {"from": source, "to": value}, "_note": why}}.

    Raises on an unknown slug or field, and when the source no longer says "from".
    So once Wikipedia changes, a fix can't silently hide the new value.
    """
    by_slug = {v["slug"]: v for v in volumes}
    for slug, fields in fixes.items():
        if slug not in by_slug:
            raise ValueError(f"hand_fixes.json: no volume with slug {slug!r}")
        for field, change in fields.items():
            if field.startswith("_"):  # "_note", "_cells_off"
                continue
            if field not in by_slug[slug]:
                raise ValueError(f"hand_fixes.json: {slug!r} has no field {field!r}")
            if by_slug[slug][field] != change["from"]:
                raise ValueError(f"hand_fixes.json: {slug!r} {field} is now {by_slug[slug][field]!r}, "
                                 f"not {change['from']!r}; update or remove the fix")
            by_slug[slug][field] = change["to"]


def check_shifted_rows(shifted: dict[str, set[int]], fixes: dict[str, dict]) -> None:
    """Every row with a missing or extra cell needs a matching "_cells_off" in hand_fixes.json.

    Such a row's values sit in the wrong columns. A separate marker, so fixing
    another field doesn't count as having checked the row. A marker whose row has
    since been repaired (or shifted differently) raises too.
    """
    checked = {slug: {f["_cells_off"]} for slug, f in fixes.items() if "_cells_off" in f}
    wrong = {slug: sorted(shifted.get(slug, set())) for slug in shifted.keys() | checked.keys()
             if shifted.get(slug) != checked.get(slug)}
    if wrong:
        raise ValueError("rows with missing or extra cells don't match the _cells_off markers in "
                         f"hand_fixes.json (found: {wrong}); check them on the page")


def clean(rows: list[dict], hand_fixes: dict[str, dict] | None = None) -> list[dict]:
    if not rows:
        raise ValueError("no rows to clean: re-run scripts.scrape_wikipedia")
    hand_fixes = hand_fixes or {}
    volumes: dict[str, dict] = {}
    shifted: dict[str, set[int]] = {}  # volumes with a missing (-1) or extra (+1) cell
    for row in rows:
        # Cancelled printings are skipped, so a volume whose rows are all cancelled never appears
        if is_cancelled(row):
            continue
        number = row["#"]
        slug = volume_slug(row)
        if slug in volumes:
            # Another printing of a volume repeats its subtitle and issues (rowspans).
            # If they differ, two books share a key (e.g. both "#" = "TBA"): stop.
            first = volumes[slug]
            if ((row.get("Subtitle") or None) != first["subtitle"]
                    or (row.get("Issues collected") or None) != first["issues_collected"]):
                raise ValueError(f"{slug}: two different books share this slug "
                                 f"({first['subtitle']!r} and {row.get('Subtitle')!r})")
        if row.get("cells_off"):
            shifted.setdefault(slug, set()).add(row["cells_off"])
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
        # Usually one "ISBN" column; the scraper names repeats "ISBN (2)" and so on
        for column, cell in row.items():
            if column != "ISBN" and not column.startswith("ISBN ("):
                continue
            isbn = parse_isbn(cell)
            if isbn and all(e["isbn"] != isbn for e in volume["editions"]):
                volume["editions"].append({
                    "isbn": isbn,
                    "release_date": parse_date(row.get("Released", "")),
                    "isbn_note": cell,  # e.g. which cover variant
                })
    for volume in volumes.values():
        volume["editions"].sort(key=lambda e: e["release_date"] or "9999")
        for i, edition in enumerate(volume["editions"], start=1):
            edition["printing"] = i
    check_shifted_rows(shifted, hand_fixes)
    result = list(volumes.values())
    apply_hand_fixes(result, hand_fixes)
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
    print(f"Applied hand fixes or row checks to {len(fixes)} volumes from {HAND_FIXES.relative_to(REPO_ROOT)}")
    print(f"Wrote {OUTPUT.relative_to(REPO_ROOT)}; inspect the gaps before seeding.")
