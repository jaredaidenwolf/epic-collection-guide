import pytest
from bs4 import BeautifulSoup

from scripts.scrape_wikipedia import (
    SERIES_LINES,
    check_rows,
    parse_table,
    table_to_grid,
)


def _table(html: str):
    return BeautifulSoup(html, "html.parser").table


def test_rowspans_are_expanded_into_one_row_per_printing():
    table = _table("""<table>
      <tr><td rowspan="2">1</td><td>Jan 1, 2014</td></tr>
      <tr><td>Feb 2, 2020</td></tr></table>""")
    assert table_to_grid(table) == [["1", "Jan 1, 2014"], ["1", "Feb 2, 2020"]]


def test_footnote_markers_are_dropped():
    table = _table('<table><tr><td>Stan Lee<sup class="reference">[12]</sup></td></tr></table>')
    assert table_to_grid(table) == [["Stan Lee"]]


CAPTIONED = """<table class="wikitable">
  <tr><th colspan="3">{caption}</th></tr>
  <tr><th>#</th><th>Subtitle</th><th>ISBN</th></tr>
  <tr><td>1</td><td>Great Power</td><td>978-0785188346</td></tr></table>"""


def test_every_colour_caption_wording_is_read():
    for caption in ("Spine lettering: Red", "Title lettering: Red", "Spine color: Red"):
        [record] = parse_table(_table(CAPTIONED.format(caption=caption)), "Epic Collection", "ASM", "ASM")
        assert record["spine_lettering"] == "Red", caption


def test_a_table_without_a_number_column_is_kept():
    table = _table("""<table class="wikitable">
      <tr><th>Subtitle</th><th>ISBN</th></tr>
      <tr><td>The Last Padawan</td><td>978-1302959470</td></tr></table>""")
    [record] = parse_table(table, "Modern Era Epic Collection", "Star Wars (canon)", "Kanan")
    assert record["#"] == "" and record["Subtitle"] == "The Last Padawan"


def test_a_caption_without_a_colon_leaves_the_colour_empty():
    [record] = parse_table(_table(CAPTIONED.format(caption="Spine lettering Red")), "Epic Collection", "ASM", "ASM")
    assert record["spine_lettering"] is None


def test_repeated_column_names_keep_every_value():
    table = _table("""<table class="wikitable">
      <tr><th>#</th><th colspan="2">ISBN</th></tr>
      <tr><td>1</td><td>978-0785188346</td><td>978-1302900001</td></tr></table>""")
    [record] = parse_table(table, "Epic Collection", "ASM", "ASM")
    assert record["ISBN"] == "978-0785188346" and record["ISBN (2)"] == "978-1302900001"


def test_a_row_with_missing_or_extra_cells_is_flagged():
    table = _table("""<table class="wikitable">
      <tr><th>#</th><th>Subtitle</th><th>ISBN</th></tr>
      <tr><td>7</td><td>Origin</td></tr>
      <tr><td>8</td><td>Origin</td><td>TBA</td><td>extra</td></tr></table>""")
    short, long = parse_table(table, "Epic Collection", "ASM", "ASM")
    assert (short["cells_off"], long["cells_off"]) == (-1, 1)


def _rows(**counts):
    lines = dict.fromkeys(SERIES_LINES.values(), 10) | {k.replace("_", " "): n for k, n in counts.items()}
    return [{"series_line": line} for line, n in lines.items() for _ in range(n)]


def test_a_scrape_that_lost_rows_is_refused():
    check_rows(_rows(), previous=[])
    check_rows(_rows(Epic_Collection=9), previous=_rows())
    with pytest.raises(ValueError, match="no rows found"):
        check_rows([], previous=[])
    with pytest.raises(ValueError, match="no rows found"):
        check_rows(_rows(Epic_Collection=0), previous=_rows(), allow_fewer=True)
    with pytest.raises(ValueError, match="from 10 rows to 5"):
        check_rows(_rows(Epic_Collection=5), previous=_rows())
    check_rows(_rows(Epic_Collection=5), previous=_rows(), allow_fewer=True)
