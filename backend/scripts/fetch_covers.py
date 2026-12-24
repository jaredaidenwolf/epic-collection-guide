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

import httpx2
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


class FetchFailed(Exception):
    """PRH didn't give a clear answer, so this ISBN may still have a cover."""


def download(client: httpx2.Client, isbn: str) -> Path | None:
    """The cached original, downloading it if needed. None means PRH has no cover.

    Anything unclear (timeout, 5xx, HTML page, cut-off image) raises FetchFailed
    instead. That includes a hi-res failure: falling back to the standard size
    would cache the small file for good.
    """
    path = ORIGINALS / f"{isbn}.jpg"
    if path.exists():
        return path
    for url in COVER_URLS:
        try:
            response = client.get(url.format(isbn=isbn))
        except httpx2.HTTPError as exc:
            raise FetchFailed(repr(exc)) from exc
        finally:
            time.sleep(1)  # be polite: one request a second
        if response.status_code == 404:
            continue
        if response.status_code != 200:
            raise FetchFailed(f"HTTP {response.status_code} from {response.url}")
        if hashlib.md5(response.content).hexdigest() in PLACEHOLDER_MD5S:
            continue
        if not is_image(response.content):
            raise FetchFailed(f"not a complete image: {response.url}")
        path.write_bytes(response.content)
        return path
    return None


def is_image(data: bytes) -> bool:
    """False for an HTML error page or a truncated download, so neither gets cached.

    load() decodes every pixel. verify() isn't enough: it accepts a JPEG cut off
    partway through its image data.
    """
    try:
        Image.open(BytesIO(data)).load()
    except (OSError, SyntaxError):  # PIL raises SyntaxError for some broken files
        return False
    return True


def published(isbn: str) -> dict[str, str] | None:
    """Paths of the WebP files already made for this ISBN, if any.

    They're committed, so a fresh clone needs no downloads for them. A card
    without a detail file means the original was small and one file serves both.
    """
    card, detail = (PUBLIC / f"{isbn}-{name}.webp" for name in ("card", "detail"))
    if not card.exists():
        return None
    return {"card": f"covers/{card.name}",
            "detail": f"covers/{(detail if detail.exists() else card).name}"}


def publish(original: Path, isbn: str) -> dict[str, str]:
    """Write the card and detail WebP files, named by the ISBN they come from.

    Naming by ISBN rather than slug means a volume whose newest printing gets a
    cover later switches to it, instead of keeping a stale file. Raises FetchFailed
    (and deletes the cached original) if the original can't be read.
    """
    try:
        image = Image.open(BytesIO(original.read_bytes())).convert("RGB")
    except (OSError, SyntaxError) as exc:
        original.unlink()
        raise FetchFailed(f"cached original was unreadable, deleted it: {exc}") from exc
    # Card last: published() takes a card on its own to mean "small original", so
    # an interrupted run must not leave a card without its detail file.
    names = ["detail", "card"] if image.width > SIZES["card"] else ["card"]
    if names == ["card"]:
        (PUBLIC / f"{isbn}-detail.webp").unlink(missing_ok=True)  # from an earlier size setting
    for name in names:
        copy = image.copy()
        if copy.width > SIZES[name]:  # never upscale
            copy.thumbnail((SIZES[name], SIZES[name] * 2))
        buffer = BytesIO()
        copy.save(buffer, "WEBP", quality=82)
        (PUBLIC / f"{isbn}-{name}.webp").write_bytes(buffer.getvalue())
    return published(isbn)


def find_cover(client: httpx2.Client, volume: dict, rebuild: bool) -> dict[str, str] | None:
    # Newest printing first: it's the one currently on sale
    for edition in reversed(volume["editions"]):
        isbn = edition["isbn"]
        if not rebuild and (cover := published(isbn)):
            return cover
        if original := download(client, isbn):
            return publish(original, isbn)
    return None


def main(limit: int | None = None, rebuild: bool = False) -> None:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    volumes = json.loads(VOLUMES.read_text())[:limit]
    if not volumes:
        sys.exit(f"{VOLUMES.name} is empty: re-run scripts.clean_volumes")
    missing, failed = [], []
    with httpx2.Client(headers={"User-Agent": USER_AGENT}, timeout=30) as client:
        for volume in volumes:
            try:
                volume["cover"] = find_cover(client, volume, rebuild)
            except FetchFailed as exc:
                # One timeout shouldn't end a 15-minute run
                print(f"warning: {volume['slug']}: {exc}", file=sys.stderr)
                failed.append(volume["slug"])
                continue
            if volume["cover"] is None:
                missing.append(volume["slug"])
    if failed:
        # Writing now would record "no cover" for these, and the cleanup below would
        # delete their files. Downloads so far are cached, so a re-run is quick.
        sys.exit(f"{len(failed)} volumes failed, so {VOLUMES.name} wasn't changed and no covers "
                 f"were deleted. Re-run to retry: {failed[:20]}")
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
    # --rebuild remakes every WebP file, e.g. after changing SIZES or the quality
    args = [a for a in sys.argv[1:] if a != "--rebuild"]
    main(int(args[0]) if args else None, rebuild="--rebuild" in sys.argv)
