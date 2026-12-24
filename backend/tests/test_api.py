"""The JSON API, against the Compose database (see conftest.py)."""
from typing import get_args

import pytest

from app import services
from app.models import Creator, Volume, VolumeCreator
from app.routers import api

SERIES = "/api/v1/series"
VOLUMES = "/api/v1/volumes"


def _slugs(client, url: str) -> list[str]:
    response = client.get(url)
    assert response.status_code == 200
    return [volume["slug"] for volume in response.json()]


def test_series_that_share_a_name_are_told_apart_and_ordered_by_line(client):
    assert client.get(SERIES).json() == [
        {"slug": "venom-epic", "name": "Venom", "line": {"slug": "epic", "name": "Epic Collection"}},
        {"slug": "venom-modern", "name": "Venom",
         "line": {"slug": "modern", "name": "Modern Era Epic Collection"}},
    ]


def test_volume_detail(client):
    assert client.get(f"{VOLUMES}/venom-1").json() == {
        "slug": "venom-1",
        "series": {"slug": "venom-epic", "name": "Venom",
                   "line": {"slug": "epic", "name": "Epic Collection"}},
        "number_label": "1", "subtitle": "Symbiosis", "years_covered": "1984-1991",
        "page_count": 500, "cover_card": "covers/x-card.webp",
        "cover_detail": "covers/x-detail.webp", "issues_collected": "ASM #258", "synopsis": None,
        "editions": [{"isbn": "9781302900001", "printing": 1, "release_date": "2020-03-04"}],
        "credits": [{"name": "Tom <b>", "role": "writer"}],
    }


def test_credits_are_sorted_by_role_then_name(client, db):
    volume = db.query(Volume).filter_by(slug="venom-1").one()
    volume.credits += [VolumeCreator(creator=Creator(name=name, slug=name.lower()), role=role)
                       for name, role in [("Zeb", "artist"), ("Al", "writer"), ("Bo", "artist")]]
    db.flush()
    db.expunge_all()
    credits = client.get(f"{VOLUMES}/venom-1").json()["credits"]
    assert [(c["role"], c["name"]) for c in credits] == [
        ("artist", "Bo"), ("artist", "Zeb"), ("writer", "Al"), ("writer", "Tom <b>")]


def test_lists_leave_out_the_detail_fields(client):
    volume = client.get(f"{VOLUMES}/search?q=asm").json()[0]
    assert not {"editions", "credits", "issues_collected"} & volume.keys()


def test_a_volume_with_almost_nothing_has_nulls(client):
    volume = client.get(f"{VOLUMES}/kanan").json()
    assert volume["number_label"] == ""
    assert volume["years_covered"] is volume["page_count"] is volume["cover_card"] is None
    assert volume["editions"] == volume["credits"] == []


@pytest.mark.parametrize(("query", "expected"), [
    ("", ["venom-1", "droids"]),
    ("?limit=1", ["venom-1"]),
    ("?limit=1&offset=1", ["droids"]),
    ("?offset=2", []),
])
def test_series_volumes(client, query, expected):
    assert _slugs(client, f"{SERIES}/venom-epic/volumes{query}") == expected


def test_series_volumes_by_title(client, db):
    # as seeded, both orders give the same result
    db.query(Volume).filter_by(slug="venom-m1").update({"subtitle": "Zeal"})
    url = f"{SERIES}/venom-modern/volumes"
    assert _slugs(client, url) == ["venom-m1", "kanan"]
    assert _slugs(client, f"{url}?sort=title") == ["kanan", "venom-m1"]


@pytest.mark.parametrize(("query", "expected"), [
    ("q=asm", ["venom-1"]),
    ("q=%20asm%20", ["venom-1"]),
    ("q=100%25", []),
    ("q=venom", ["venom-1", "droids", "venom-m1", "kanan"]),
    ("q=venom&limit=1", ["venom-1"]),
    ("q=venom&limit=2&offset=2", ["venom-m1", "kanan"]),
])
def test_search(client, query, expected):
    assert _slugs(client, f"{VOLUMES}/search?{query}") == expected


@pytest.mark.parametrize("url", [
    f"{SERIES}/venom-epic/volumes?limit=0",
    f"{SERIES}/venom-epic/volumes?limit=-1",
    f"{SERIES}/venom-epic/volumes?limit=201",
    f"{SERIES}/venom-epic/volumes?offset=-1",
    f"{SERIES}/venom-epic/volumes?offset=99999999999999999999",
    f"{SERIES}/venom-epic/volumes?sort=nope",
    f"{SERIES}/a%00b/volumes",
    f"{VOLUMES}/a%00b",
    f"{VOLUMES}/search",
    f"{VOLUMES}/search?q=a",
    f"{VOLUMES}/search?q=%20%20%20",
    f"{VOLUMES}/search?q=asm%00",
    f"{VOLUMES}/search?q={'a' * 101}",
    f"{VOLUMES}/search?q=asm&limit=-1",
])
def test_bad_values_are_422(client, url):
    assert client.get(url).status_code == 422


def test_unknown_slugs_are_404(client):
    series = client.get(f"{SERIES}/nope/volumes")
    volume = client.get(f"{VOLUMES}/nope")
    assert (series.status_code, series.json()) == (404, {"detail": "Series not found"})
    assert (volume.status_code, volume.json()) == (404, {"detail": "Volume not found"})


def test_the_api_offers_every_sort_order():
    assert set(get_args(api.Sort)) == set(services.SORTS)
