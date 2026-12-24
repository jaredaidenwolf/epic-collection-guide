import json
from io import BytesIO

import httpx2
import pytest
from PIL import Image

from scripts import fetch_covers

ISBN = "9780785188346"


def _jpeg(width=400, height=600) -> bytes:
    buffer = BytesIO()
    Image.effect_noise((width, height), 50).convert("RGB").save(buffer, "JPEG")
    return buffer.getvalue()


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """Point the script at temporary folders and a one-volume JSON, without the 1 s waits."""
    for name in ("ORIGINALS", "PUBLIC"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(fetch_covers, name, tmp_path / name)
    volumes = tmp_path / "volumes.json"
    volumes.write_text(json.dumps([{"slug": "asm-epic-1", "editions": [{"isbn": ISBN}]}]))
    monkeypatch.setattr(fetch_covers, "VOLUMES", volumes)
    monkeypatch.setattr(fetch_covers.time, "sleep", lambda _: None)
    return tmp_path


def _serve(monkeypatch, handler):
    """Answer every request with handler(request) instead of the network."""
    real_client = httpx2.Client

    def client(**_):
        return real_client(transport=httpx2.MockTransport(handler))
    monkeypatch.setattr(fetch_covers.httpx2, "Client", client)
    return client()


def test_is_image_rejects_html_and_truncated_files():
    data = _jpeg()
    assert fetch_covers.is_image(data)
    assert not fetch_covers.is_image(b"<html>error</html>")
    assert not fetch_covers.is_image(data[:200])  # cut in the header
    assert not fetch_covers.is_image(data[:len(data) // 2])  # cut in the image data


def test_publish_names_files_by_isbn_and_drops_an_unreadable_original(dirs):
    good = dirs / "good.jpg"
    good.write_bytes(_jpeg())
    assert fetch_covers.publish(good, ISBN) == {
        "card": f"covers/{ISBN}-card.webp", "detail": f"covers/{ISBN}-detail.webp"}

    bad = dirs / "bad.jpg"
    bad.write_bytes(b"<html>error</html>")
    with pytest.raises(fetch_covers.FetchFailed):
        fetch_covers.publish(bad, "9781302900001")
    assert not bad.exists()


def test_a_small_original_uses_one_file_for_both_sizes(dirs):
    small = dirs / "small.jpg"
    small.write_bytes(_jpeg(width=300, height=450))
    card = f"covers/{ISBN}-card.webp"
    assert fetch_covers.publish(small, ISBN) == {"card": card, "detail": card}


def test_an_outage_changes_nothing(dirs, monkeypatch):
    _serve(monkeypatch, lambda request: httpx2.Response(503))
    before = fetch_covers.VOLUMES.read_text()
    other = fetch_covers.PUBLIC / "9781302900001-card.webp"
    other.write_bytes(b"x")
    with pytest.raises(SystemExit, match="1 volumes failed"):
        fetch_covers.main()
    assert fetch_covers.VOLUMES.read_text() == before
    assert other.exists()


def test_committed_covers_are_reused_without_a_request(dirs, monkeypatch):
    def no_requests(request):
        raise AssertionError(f"unexpected request: {request.url}")
    _serve(monkeypatch, no_requests)
    (fetch_covers.PUBLIC / f"{ISBN}-card.webp").write_bytes(b"x")
    fetch_covers.main()
    [volume] = json.loads(fetch_covers.VOLUMES.read_text())
    assert volume["cover"]["card"] == f"covers/{ISBN}-card.webp"


def test_a_hi_res_failure_does_not_cache_the_small_cover(dirs, monkeypatch):
    client = _serve(monkeypatch, lambda request: httpx2.Response(503) if "700jpg" in request.url.path
                    else httpx2.Response(200, content=_jpeg()))
    with pytest.raises(fetch_covers.FetchFailed, match="503"):
        fetch_covers.download(client, ISBN)
    assert not list(fetch_covers.ORIGINALS.iterdir())


def test_rebuild_remakes_existing_files(dirs, monkeypatch):
    _serve(monkeypatch, lambda request: httpx2.Response(200, content=_jpeg()))
    fetch_covers.main()
    monkeypatch.setattr(fetch_covers, "SIZES", {"card": 100, "detail": 200})
    card = fetch_covers.PUBLIC / f"{ISBN}-card.webp"
    fetch_covers.main()
    assert Image.open(card).width == 300
    fetch_covers.main(rebuild=True)
    assert Image.open(card).width == 100
