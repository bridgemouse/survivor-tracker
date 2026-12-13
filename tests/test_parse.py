from pathlib import Path

from survivor_tracker import parse

FIX = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIX / name).read_text()


def test_season_page_title_from_expanded_template():
    assert parse.season_page_title("''[[Survivor: Borneo]]''") == "Survivor: Borneo"
    assert parse.season_page_title("") is None


def test_season_title_from_page():
    assert parse.season_title_from_page("Survivor: Tocantins", 18) == "Tocantins"
    assert parse.season_title_from_page("Survivor 50: In the Hands of the Fans", 50) == "In the Hands of the Fans"
    assert parse.season_title_from_page("Survivor 51", 51) == "Season 51"


def test_parse_season_infobox():
    s = parse.parse_season(fixture("season.wiki"), "Survivor: Sample Cove", 3)
    assert s == {"number": 3, "title": "Sample Cove", "year": 2030, "location": "Sample Island, Testland",
                 "winner_declared": True, "logo": "SampleCoveLogo.png"}


def test_parse_season_winner_declared_only_when_field_non_empty():
    base = "{{Season\n| seasonrun = January 1, 2030 - May 1, 2030\n%s}}\n"
    assert parse.parse_season(base % "", "Survivor: X", 50)["winner_declared"] is False
    assert parse.parse_season(base % "| winner =\n", "Survivor: X", 50)["winner_declared"] is False
    assert parse.parse_season(base % "| winner = [[Alice]]\n", "Survivor: X", 50)["winner_declared"] is True
    assert "Alice" not in str(parse.parse_season(base % "| winner = [[Alice]]\n", "Survivor: X", 50))


def test_parse_season_missing_infobox_returns_none():
    assert parse.parse_season("no infobox here", "Survivor: X", 1) is None


def test_parse_cast_rows():
    rows = parse.parse_cast_rows(fixture("season.wiki"))
    assert len(rows) == 16
    first = rows[0]
    assert first["name"] == "Rowan Vale"
    assert first["wiki_title"] == "Rowan Vale"
    assert first["age"] == 27
    assert first["hometown"] == "Springfield, ZZ"
    assert first["occupation"] == "Baker"
    assert first["thumb"] == "S3 rowan t.png"


def test_parse_place_variants():
    assert parse.parse_place("Winner") == 1
    assert parse.parse_place("Runner-Up (2/16)") == 2
    assert parse.parse_place("16/16") == 16
    assert parse.parse_place("3/16") == 3
    assert parse.parse_place("15th") == 15
    assert parse.parse_place("") is None


def test_parse_castaway_single_season():
    info = parse.parse_castaway(fixture("castaway_single.wiki"), 3)
    assert info["image"] == "S3 Rowan Vale.jpg"
    assert info["place"] == 16
    assert info["occupation"] == "Baker"


def test_parse_castaway_multi_season_picks_matching_season():
    text = fixture("castaway_returnee.wiki")
    seven = parse.parse_castaway(text, 7)
    forty = parse.parse_castaway(text, 40)
    assert seven["image"] == "S7 Sky Marlowe.jpg"
    assert seven["place"] == 1
    assert forty["image"] == "S40 Sky Marlowe.jpg"
    assert forty["place"] == 16
    assert parse.parse_castaway(text, 3) is None


def test_parse_castaway_runner_up_place():
    assert parse.parse_castaway(fixture("castaway_runnerup.wiki"), 3)["place"] == 2


def test_clean_wiki_joins_br_cleanly():
    assert parse.clean_wiki("Office Assistant;<br />Case Manager") == "Office Assistant; Case Manager"


def test_clean_wiki_drops_editor_comments():
    assert parse.clean_wiki("Guide;<br />Designer<!-- from the\n<br> chyron -->") == "Guide; Designer"
