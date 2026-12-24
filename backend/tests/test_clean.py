import pytest

from scripts.clean_volumes import clean, parse_date, parse_isbn, slugify


def test_parse_date_handles_both_formats():
    assert parse_date("Sep 24, 2014") == "2014-09-24"
    assert parse_date("31 May 2022") == "2022-05-31"
    assert parse_date("TBA") is None


def test_parse_isbn_ignores_cover_notes():
    assert parse_isbn("Amazing Spider-Man Annual #1 cover: 978-0785188346") == "9780785188346"


def test_slugify():
    assert slugify("Star Wars (Legends): The Old Republic") == "star-wars-legends-the-old-republic"


def _row(**overrides):
    row = {"#": "1", "Subtitle": "Great Power", "Years covered": "1962", "Issues collected": "#1-5",
           "Writers": "Stan Lee", "Artists": "Steve Ditko", "Pages": "400", "Released": "Sep 24, 2014",
           "ISBN": "978-0785188346", "series_line": "Epic Collection", "series_group": "Amazing Spider-Man",
           "series": "Amazing Spider-Man", "spine_lettering": "Red"}
    return row | overrides


def test_clean_groups_printings_and_numbers_them_by_date():
    rows = [_row(Released="May 1, 2020", ISBN="978-1302900001"), _row()]
    [volume] = clean(rows)
    assert volume["slug"] == "amazing-spider-man-epic-1"
    assert [(e["isbn"], e["printing"]) for e in volume["editions"]] == [
        ("9780785188346", 1), ("9781302900001", 2)]


def test_clean_keys_an_unnumbered_volume_by_subtitle():
    [volume] = clean([_row(**{"#": "", "Subtitle": "The Last Padawan"})])
    assert volume["slug"] == "amazing-spider-man-epic-the-last-padawan"
    assert volume["volume_number"] is None


def test_clean_skips_cancelled_printings_and_drops_all_cancelled_volumes():
    rows = [
        _row(Released="Cancelled", ISBN="978-1302900001"),  # volume 1: one cancelled, one real
        _row(),
        _row(**{"#": "2", "Released": "Cancelled", "ISBN": "978-1302900002"}),  # volume 2: all cancelled
    ]
    [volume] = clean(rows)
    assert volume["slug"] == "amazing-spider-man-epic-1"
    assert [e["isbn"] for e in volume["editions"]] == ["9780785188346"]


def test_clean_applies_hand_fixes():
    fixes = {"amazing-spider-man-epic-1": {"artists": "Steve Ditko, Jack Kirby", "_note": "why"}}
    [volume] = clean([_row()], fixes)
    assert volume["artists"] == "Steve Ditko, Jack Kirby"
    assert "_note" not in volume


def test_hand_fix_for_a_missing_slug_fails_loudly():
    with pytest.raises(ValueError, match="no volume"):
        clean([_row()], {"amazing-spider-man-epic-99": {"artists": "X"}})
    with pytest.raises(ValueError, match="no field"):
        clean([_row()], {"amazing-spider-man-epic-1": {"artsts": "X"}})
