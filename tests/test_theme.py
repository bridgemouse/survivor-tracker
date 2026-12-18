from pathlib import Path

from survivor_tracker import db, parse, scrape, spoiler
from conftest import OWNER, FakeWiki, META


def test_cast_rows_carry_the_starting_tribe_only():
    text = ("==Castaways==\n{|\n|-\n| {{tribebox2|drake}}[[image:a t.png|70px|link=A]]\n"
            "|'''[[A]]'''\n| {{tribebox|drake}}\n| {{tribebox|outcasts}}\n|-\n| {{tribebox2|outrow}}\n|'''[[B]]'''\n|}\n==End==\n")
    assert [r["tribe"] for r in parse.parse_cast_rows(text)] == ["drake", None]


def test_logo_is_the_first_image_even_inside_a_tabber():
    page = "{{Season\n| image = <center><tabber>Updated=[[File:New Logo.png]]|-|Old=[[File:Old.png]]</tabber>\n}}"
    assert parse.parse_season(page, "Survivor: X", 1)["logo"] == "New Logo.png"
    assert parse.parse_season("{{Season\n| image = OneLogo.png\n}}", "Survivor: X", 1)["logo"] == "OneLogo.png"
    assert parse.parse_season("{{Season\n| location = x\n}}", "Survivor: X", 1)["logo"] is None


class TribeWiki(FakeWiki):
    def tribe_styles(self, keys):
        return {k: {"name": k.upper(), "color": "#123456", "text_color": "white"} for k in keys}


def test_scrape_stores_tribes_and_cast_shows_them(conn, tmp_path):
    scrape.run(conn, TribeWiki(), META, tmp_path / "images", min_cast=3)
    for status in ("unwatched", "watched"):
        db.set_status(conn, 1, status)
        cast = spoiler.get_season(conn, 1, 1)["cast"]
        assert cast[0]["tribe"] == {"name": "X", "color": "#123456", "text_color": "white"}


def test_tribe_style_parsing():
    from survivor_tracker.wiki import parse_tribe_line
    line = ('x|[[Jalapao|<font style="bordercolor:background:#b00407; color:white; background:#b00407; color:white;">'
            'Jalapao</font>]]')
    assert parse_tribe_line(line) == {"name": "Jalapao", "color": "#b00407", "text_color": "white"}
    assert parse_tribe_line("x|") is None
    bad = '[[T|<font style="background:url(evil); color:white;">T</font>]]'
    assert parse_tribe_line(bad) is None


def test_season_responses_carry_the_logo_when_downloaded(tmp_path):
    from fastapi.testclient import TestClient
    from survivor_tracker import api
    db_path = tmp_path / "t.db"
    c = db.connect(db_path)
    db.init(c)
    scrape.run(c, FakeWiki(), META, tmp_path / "images", min_cast=3)
    client = TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}), headers=OWNER)
    assert "logo" not in client.get("/api/seasons/1").json()
    logo = scrape.logo_path(tmp_path / "images", 1)
    logo.parent.mkdir()
    logo.write_bytes(b"PNG")
    assert client.get("/api/seasons/1").json()["logo"] == "/img/logos/1.png"
    assert client.get("/api/seasons").json()[0]["logo"] == "/img/logos/1.png"
