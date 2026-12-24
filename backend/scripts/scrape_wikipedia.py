"""Scrape the Marvel Epic Collection Wikipedia page into raw JSON.

Fetches once and caches the HTML; parsing runs from the cache.
"""
import json
import sys
from datetime import date
from pathlib import Path

import httpx
from bs4 import BeautifulSoup, Tag

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
HTML_CACHE = RAW_DIR / "wikipedia_epic_collection.html"
OUTPUT = RAW_DIR / "wikipedia_volumes.json"

WIKIPEDIA_URL = "https://en.wikipedia.org/wiki/Marvel_Epic_Collection"
# Wikimedia blocks generic client User-Agents. Identify the project and a contact.
USER_AGENT = "epic-collection-guide/0.1 (https://github.com/jaredaidenwolf/epic-collection-guide)"

# h2 section id -> series line. Sections not listed here are skipped:
# "Cancelled", "Recent and upcoming releases" and "Statistics" repeat volumes
# listed elsewhere.
SERIES_LINES = {
    "Epic_Collections": "Epic Collection",
    "Modern_Era_Epic_Collections": "Modern Era Epic Collection",
    "Ultimate_Epic_Collections": "Ultimate Epic Collection",
}
# Each table's caption row names the book's colour. The wording differs by line
# (checked 2026-12-24): Epic uses "Spine lettering", Modern Era "Title lettering",
# Ultimate "Spine color". All three land in the spine_lettering field.
COLOUR_CAPTIONS = ("Spine lettering", "Title lettering", "Spine color")


def fetch_html(refresh: bool = False) -> str:
    if HTML_CACHE.exists() and not refresh:
        return HTML_CACHE.read_text()
    response = httpx.get(
        WIKIPEDIA_URL,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=30,
    )
    response.raise_for_status()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    HTML_CACHE.write_text(response.text)
    return response.text


def cell_text(cell: Tag) -> str:
    for ref in cell.select("sup.reference"):  # drop [1]-style footnote markers
        ref.decompose()
    return " ".join(cell.get_text(" ", strip=True).split())


def table_to_grid(table: Tag) -> list[list[str]]:
    """Expand rowspan/colspan so every row has one entry per column."""
    grid: list[list[str]] = []
    pending: dict[tuple[int, int], str] = {}  # (row, col) -> text carried down
    for r, tr in enumerate(table.find_all("tr")):
        row: list[str] = []
        col = 0
        for cell in tr.find_all(["th", "td"], recursive=False):
            while (r, col) in pending:
                row.append(pending.pop((r, col)))
                col += 1
            text = cell_text(cell)
            rowspan = int(cell.get("rowspan", 1) or 1)
            colspan = int(cell.get("colspan", 1) or 1)
            for c in range(colspan):
                row.append(text)
                for extra in range(1, rowspan):
                    pending[(r + extra, col + c)] = text
            col += colspan
        while (r, col) in pending:
            row.append(pending.pop((r, col)))
            col += 1
        grid.append(row)
    return grid


def caption_colour(caption: str, series: str) -> str | None:
    """"Spine lettering: Red" -> "Red". A caption without a colon is warned about, not fatal."""
    _, sep, colour = caption.partition(":")
    if not sep:
        print(f"warning: {series}: colour caption {caption!r} has no colon; colour left empty",
              file=sys.stderr)
        return None
    return colour.strip() or None


def unique_header(header: list[str], series: str) -> list[str]:
    """Suffix repeated column names ("ISBN", "ISBN (2)") so zipping a row keeps every value."""
    seen: dict[str, int] = {}
    result = []
    for name in header:
        seen[name] = seen.get(name, 0) + 1
        result.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    if result != header:
        print(f"warning: {series}: repeated column names {header}; check this table by hand",
              file=sys.stderr)
    return result


def parse_table(table: Tag, line: str, group: str, series: str) -> list[dict]:
    grid = table_to_grid(table)
    # The header row has "ISBN" and either "#" or, for a one-book series with no
    # volume number (Star Wars: Kanan), "Subtitle".
    header_idx = next(
        (i for i, row in enumerate(grid)
         if "ISBN" in row and ("#" in row or "Subtitle" in row)), None
    )
    if header_idx is None:
        return []
    header = unique_header(grid[header_idx], series)
    # Rows above the header carry the colour, e.g. "Spine lettering: Red"
    caption = next(
        (row[0] for row in grid[:header_idx] if row and row[0].startswith(COLOUR_CAPTIONS)), None
    )
    spine = caption_colour(caption, series) if caption else None
    records = []
    for row in grid[header_idx + 1:]:
        if len(set(row)) <= 1:  # full-width notes such as "Jump to: ..."
            continue
        record = {"#": ""} | dict(zip(header, row))  # "" when the table has no "#"
        if len(row) < len(header):
            # A cell is missing in the page's own HTML, so later columns shift
            # left. The flag makes clean_volumes refuse the row until a hand fix
            # in data/hand_fixes.json says someone has checked it.
            record["cells_missing"] = len(header) - len(row)
            print(f"warning: {series} {row[0]!r}: {len(row)} cells for "
                  f"{len(header)} columns; check this row by hand", file=sys.stderr)
        record.update({
            "series_line": line,
            "series_group": group,  # the h3, e.g. "Star Wars (Legends)"
            "series": series,       # h3, or "h3: h4" when the h3 has sub-sections
            "spine_lettering": spine,
        })
        records.append(record)
    return records


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one("#mw-content-text") or soup
    line = group = sub = None
    results: list[dict] = []
    # Document order: h2 = series line, h3 = series, h4 = sub-series
    # (Conan and Star Wars split into several numbered runs).
    for el in content.find_all(["h2", "h3", "h4", "table"]):
        if el.name == "h2":
            line = SERIES_LINES.get(el.get("id", ""))
            group = sub = None
        elif el.name == "h3":
            group, sub = el.get_text(" ", strip=True), None
        elif el.name == "h4":
            sub = el.get_text(" ", strip=True)
        elif line and group and "wikitable" in (el.get("class") or []):
            series = f"{group}: {sub}" if sub else group
            results.extend(parse_table(el, line, group, series))
    return results


if __name__ == "__main__":
    html = fetch_html(refresh="--refresh" in sys.argv)
    rows = scrape(html)
    OUTPUT.write_text(json.dumps(
        {"source": WIKIPEDIA_URL, "scraped_on": date.today().isoformat(), "rows": rows},
        indent=2, ensure_ascii=False,
    ))
    print(f"Scraped {len(rows)} rows -> {OUTPUT.relative_to(REPO_ROOT)}")
