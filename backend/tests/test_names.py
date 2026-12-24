from scripts.names import creator_slug, split_names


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
