from io import BytesIO

from PIL import Image

from scripts import fetch_covers


def _jpeg(width=400, height=600) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, height), "red").save(buffer, "JPEG")
    return buffer.getvalue()


def test_is_image_rejects_html_and_truncated_files():
    assert fetch_covers.is_image(_jpeg())
    assert not fetch_covers.is_image(b"<html>error</html>")
    assert not fetch_covers.is_image(_jpeg()[:200])


def test_publish_names_files_by_isbn_and_drops_an_unreadable_original(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_covers, "PUBLIC", tmp_path)
    good = tmp_path / "9780785188346.jpg"
    good.write_bytes(_jpeg())
    assert fetch_covers.publish(good, "9780785188346") == {
        "card": "covers/9780785188346-card.webp", "detail": "covers/9780785188346-detail.webp"}

    bad = tmp_path / "9781302900001.jpg"
    bad.write_bytes(b"<html>error</html>")
    assert fetch_covers.publish(bad, "9781302900001") is None
    assert not bad.exists()
