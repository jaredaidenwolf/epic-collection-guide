"""The HTML pages, against the Compose database (start it with `docker compose up -d --wait`).

Tables are created in a throwaway schema inside a transaction that is always rolled back,
so the seeded catalog is neither read nor changed.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.main import app
from app.models import (
    Creator,
    Edition,
    Publisher,
    Series,
    SeriesLine,
    Volume,
    VolumeCreator,
)
from app.routers import pages

TODAY = date.today()


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(text("CREATE SCHEMA test_pages"))
        connection.execute(text("SET LOCAL search_path TO test_pages"))
        Base.metadata.create_all(connection, checkfirst=False)
        with Session(connection, expire_on_commit=False) as session:
            _seed(session)
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _seed(db: Session) -> None:
    marvel = Publisher(name="Marvel", slug="marvel")
    epic = SeriesLine(name="Epic Collection", slug="epic", publisher=marvel)
    modern = SeriesLine(name="Modern Era Epic Collection", slug="modern", publisher=marvel)
    venom = Series(name="Venom", group_name="Venom", slug="venom-epic", line=epic)
    venom_modern = Series(name="Venom", group_name="Venom", slug="venom-modern", line=modern)
    symbiosis = Volume(slug="venom-1", series=venom, volume_number=1, number_label="1",
                       subtitle="Symbiosis", years_covered="1984-1991", issues_collected="ASM #258",
                       page_count=500, cover_card="covers/x-card.webp", cover_detail="covers/x-detail.webp")
    symbiosis.editions = [
        Edition(isbn="9781302900001", printing=1, release_date=date(2020, 3, 4),
                isbn_note="Venom #1 cover: 978-1302900001")]
    symbiosis.credits = [VolumeCreator(creator=Creator(name="Tom <b>", slug="tom"), role="writer")]
    due = Volume(slug="venom-m1", series=venom_modern, volume_number=1, number_label="1",
                 subtitle="Agent Venom", years_covered="1999–2005")
    due.editions = [Edition(isbn="9781302900002", printing=1, release_date=TODAY + timedelta(days=30))]
    # no number, printings, cover, credits, page count or years
    announced = Volume(slug="kanan", series=venom_modern, number_label="", subtitle="The Last Padawan")
    label_only = Volume(slug="droids", series=venom, number_label="Droids & Ewoks",
                        years_covered="1966, 1973–1976")
    label_only.editions = [Edition(isbn="9781302900003", printing=1, release_date=date(2016, 1, 1))]
    db.add_all([symbiosis, due, announced, label_only])
    db.flush()
    db.expunge_all()  # the pages should load everything themselves


def _slugs(client, query: str = "") -> list[str]:
    """The volumes on the grid, in order."""
    response = client.get(f"/{query}")
    assert response.status_code == 200
    return [part.split("'")[0] for part in response.text.split("volumeStatus('")[1:]]


def test_grid_orders_series_that_share_a_name_by_line(client):
    assert _slugs(client) == ["venom-1", "droids", "venom-m1", "kanan"]


def test_title_sort_goes_across_series_with_untitled_volumes_last(client):
    assert _slugs(client, "?sort=title") == ["venom-m1", "venom-1", "kanan", "droids"]


@pytest.mark.parametrize(("query", "expected"), [
    ("?line=epic", ["venom-1", "droids"]),
    ("?series=venom-modern", ["venom-m1", "kanan"]),
    ("?q=asm", ["venom-1"]),
    ("?q=100%25", []),
    ("?q=%00", ["venom-1", "droids", "venom-m1", "kanan"]),
    ("?decade=1990", ["venom-1", "venom-m1"]),
    ("?decade=2000", ["venom-m1"]),
    ("?decade=1970", ["droids"]),
    ("?upcoming=true", ["venom-m1", "kanan"]),  # kanan has no printings at all
    ("?q=&line=&series=&decade=&sort=number", ["venom-1", "droids", "venom-m1", "kanan"]),
])
def test_filters(client, query, expected):
    assert _slugs(client, query) == expected


@pytest.mark.parametrize("query", [
    "?page=", "?page=0", "?page=-3", "?page=abc", "?upcoming=", "?upcoming=maybe", "?sort=nope",
    "?decade=abc", "?decade=1995", "?decade=2147483640", "?decade=-99999999999999999999",
])
def test_values_that_make_no_sense_fall_back_to_the_defaults(client, query):
    assert _slugs(client, query) == ["venom-1", "droids", "venom-m1", "kanan"]


def test_paging_shows_each_volume_once_and_keeps_the_filters(client, monkeypatch):
    monkeypatch.setattr(pages, "PER_PAGE", 1)
    seen = [slug for page in range(1, 5) for slug in _slugs(client, f"?page={page}")]
    assert seen == ["venom-1", "droids", "venom-m1", "kanan"]
    assert _slugs(client, "?page=99") == ["kanan"]  # past the end shows the last page
    assert 'href="?line=epic&amp;page=2"' in client.get("/?line=epic").text


def test_a_volume_without_a_cover_gets_the_fallback(client):
    html = client.get("/?q=padawan").text
    assert "No cover yet" in html
    assert "<img" not in html
    assert "Announced" in html


def test_detail_page_shows_the_metadata_escaped(client):
    html = client.get("/volumes/venom-1").text
    for expected in ("/static/covers/x-detail.webp", "ASM #258", "9781302900001", "Released Mar 4, 2020",
                     "Venom #1 cover", "Tom &lt;b&gt;", "Droids &amp; Ewoks"):
        assert expected in html
    assert "Artists" not in html  # empty fields are left out
    assert "None" not in html


def test_detail_page_of_a_volume_with_almost_nothing(client):
    html = client.get("/volumes/kanan").text
    assert "The Last Padawan" in html
    assert "no ISBN or release date yet" in html
    assert "None" not in html


def test_status_buttons_name_the_exact_volume(client):
    # some series use one subtitle for every volume, so the label needs the line and number too
    html = client.get("/").text
    assert 'aria-label="Your status for Venom, Epic Collection Vol. 1: Symbiosis"' in html
    assert 'aria-label="Your status for Venom, Modern Era Epic Collection: The Last Padawan"' in html


def test_affiliate_links_appear_only_once_they_are_filled_in(client, db):
    assert "Affiliate links" not in client.get("/volumes/venom-1").text
    db.query(Volume).filter_by(slug="venom-1").update({"amazon_url": "https://example.com/buy"})
    db.expunge_all()
    html = client.get("/volumes/venom-1").text
    assert "Affiliate links" in html
    assert 'href="https://example.com/buy" rel="sponsored noopener"' in html
    assert "Bookshop.org" not in html


def test_asset_links_have_no_host(client):
    # behind Railway's HTTPS proxy an absolute link could come out as http:// and be blocked
    assert "http://testserver" not in client.get("/").text


def test_unknown_pages_are_html_and_unknown_api_paths_are_json(client):
    for path in ("/volumes/nope", "/volumes/a%00b", "/nope"):
        page = client.get(path)
        assert page.status_code == 404
        assert "Page not found" in page.text
    assert client.get("/api/v1/nope").json() == {"detail": "Not Found"}
