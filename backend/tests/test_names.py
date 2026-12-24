from scripts.names import ALIASES, creator_slug, display_names, split_names


def test_splits_on_commas_ampersands_and_and():
    assert split_names("Stan Lee, Jack Kirby & Steve Ditko") == ["Stan Lee", "Jack Kirby", "Steve Ditko"]
    assert split_names("Chris Claremont and John Byrne") == ["Chris Claremont", "John Byrne"]


def test_splits_on_with():
    assert split_names("Mark Gruenwald, Ralph Macchio with Marv Wolfman") == [
        "Mark Gruenwald", "Ralph Macchio", "Marv Wolfman"]


def test_drops_placeholders():
    assert split_names("TBC") == []
    assert split_names("") == []
    assert split_names(None) == []
    assert split_names("Various & Stan Lee") == ["Stan Lee"]


def test_names_containing_separator_letters_survive():
    for name in ["Jose Kleber de Moura Jr.", "Roberto De La Torre", "Mike Sandoval", "Scott Withers"]:
        assert split_names(name) == [name]


def test_creator_slug_merges_spelling_variants():
    assert creator_slug("George Pérez") == creator_slug("George Perez") == "george-perez"
    assert creator_slug("John Romita Jr.") == creator_slug("John Romita Jr") == "john-romita-jr"
    assert creator_slug("M. C. Wyman") == creator_slug("M.C. Wyman")
    assert creator_slug("Dennis O’Neil") == creator_slug("Dennis O'Neil") == "dennis-o-neil"


def test_aliases_merge_two_names_for_one_person():
    assert split_names("Gill Kane, Walter Simonson") == ["Gil Kane", "Walt Simonson"]
    for slug, name in ALIASES.items():
        assert slug == creator_slug(slug)  # a key written any other way would never match
        assert creator_slug(name) not in ALIASES, f"{slug} points at another alias"


def _item(writers, artists=""):
    return {"writers": writers, "artists": artists}


def test_display_names_picks_the_most_common_spelling_per_person():
    items = [_item("John Romita Jr"), _item("John Romita Jr.", "John Romita Jr."), _item("George Pérez")]
    assert display_names(items) == {"john-romita-jr": "John Romita Jr.", "george-perez": "George Pérez"}


def test_display_names_prefers_an_accented_spelling():
    items = [_item("George Perez"), _item("George Perez"), _item("George Pérez")]
    assert display_names(items) == {"george-perez": "George Pérez"}
