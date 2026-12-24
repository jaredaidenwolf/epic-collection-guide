"""Download each volume's cover once, then serve our own resized copies.

Never hot-link: the site serves covers from app/static/covers/.
Originals are kept (git-ignored) so you can re-crop or re-size without
downloading again.
"""
import hashlib
import json
import sys
import time
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
VOLUMES = REPO_ROOT / "data" / "processed" / "volumes_clean.json"
ORIGINALS = REPO_ROOT / "data" / "covers" / "original"         # git-ignored
PUBLIC = REPO_ROOT / "backend" / "app" / "static" / "covers"   # committed

# PRH covers by ISBN, tried in order: hi-res (700 px tall), then standard (~450 px)
COVER_URLS = [
    "https://images3.penguinrandomhouse.com/cover/700jpg/{isbn}",
    "https://images.penguinrandomhouse.com/cover/{isbn}",
]
USER_AGENT = "epic-collection-guide/0.1 (https://github.com/jaredaidenwolf/epic-collection-guide)"
# PRH answers 200 with a placeholder image when it has no cover. Seen 2026-12-13, rechecked 2026-12-24:
PLACEHOLDER_MD5S = {
    "4ed9b9b391a745bf7366f18104383292",  # ~2 KB grey square: ISBN unknown to PRH
    "c1a67558e54b0456b6165400f50cf3c6",  # "Cover Coming Soon"
}
SIZES = {"card": 300, "detail": 600}  # output widths in px


def download(client: httpx.Client, isbn: str) -> Path | None:
    path = ORIGINALS / f"{isbn}.jpg"
    if path.exists():
        return path
    for url in COVER_URLS:
        try:
            response = client.get(url.format(isbn=isbn))
        except httpx.HTTPError as exc:
            # One timeout shouldn't end a 15-minute run; the next run retries this ISBN
            print(f"warning: {isbn}: {exc!r}")
            continue
        finally:
            time.sleep(1)  # be polite: one request a second
        if (response.status_code == 200
                and response.headers.get("content-type", "").startswith("image/")
                and hashlib.md5(response.content).hexdigest() not in PLACEHOLDER_MD5S
                and is_image(response.content)):
            path.write_bytes(response.content)
            return path
    return None


def is_image(data: bytes) -> bool:
    """False for an HTML error page or a truncated download, so neither gets cached."""
    try:
        Image.open(BytesIO(data)).verify()
    except (OSError, SyntaxError):  # PIL raises SyntaxError for some broken files
        return False
    return True


def publish(original: Path, isbn: str) -> dict[str, str] | None:
    """Write the card and detail WebP files, named by the ISBN they come from.

    Naming by ISBN rather than slug means a volume whose newest printing gets a
    cover later switches to it, instead of keeping a stale file. Returns None
    (and deletes the cached original) if the original can't be read.
    """
    try:
        image = Image.open(BytesIO(original.read_bytes())).convert("RGB")
    except (OSError, SyntaxError) as exc:
        print(f"warning: {original.name} is not a readable image ({exc}); deleted")
        original.unlink()
        return None
    paths = {}
    for name, width in SIZES.items():
        if paths and image.width <= SIZES["card"]:
            paths[name] = paths["card"]  # small original: one file serves both
            continue
        out = PUBLIC / f"{isbn}-{name}.webp"
        if not out.exists():
            copy = image.copy()
            if copy.width > width:  # never upscale
                copy.thumbnail((width, width * 2))
            copy.save(out, "WEBP", quality=82)
        paths[name] = f"covers/{out.name}"
    return paths


def main(limit: int | None = None) -> None:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    volumes = json.loads(VOLUMES.read_text())[:limit]
    missing = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30) as client:
        for volume in volumes:
            volume["cover"] = None
            # Newest printing first: it's the one currently on sale
            for edition in reversed(volume["editions"]):
                original = download(client, edition["isbn"])
                if original and (cover := publish(original, edition["isbn"])):
                    volume["cover"] = cover
                    break
            if volume["cover"] is None:
                missing.append(volume["slug"])
    if limit is None:
        VOLUMES.write_text(json.dumps(volumes, indent=2, ensure_ascii=False))
        # Remove files no volume uses any more (a newer printing's cover replaced them)
        used = {Path(p).name for v in volumes if v["cover"] for p in v["cover"].values()}
        stale = [f for f in PUBLIC.glob("*.webp") if f.name not in used]
        for f in stale:
            f.unlink()
        print(f"Removed {len(stale)} unused cover files")
    print(f"Covers: {len(volumes) - len(missing)}/{len(volumes)}; missing: {missing[:20]}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
