from scripts.seed_db import display_names


def _item(writers, artists=""):
    return {"writers": writers, "artists": artists}


def test_display_names_picks_the_most_common_spelling_per_person():
    items = [_item("John Romita Jr"), _item("John Romita Jr.", "John Romita Jr."), _item("George Pérez")]
    assert display_names(items) == {"john-romita-jr": "John Romita Jr.", "george-perez": "George Pérez"}


def test_display_names_prefers_an_accented_spelling():
    items = [_item("George Perez"), _item("George Perez"), _item("George Pérez")]
    assert display_names(items) == {"george-perez": "George Pérez"}
