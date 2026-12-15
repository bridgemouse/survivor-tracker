import json

import pytest

from survivor_tracker import db, scrape
from conftest import FakeWiki, META


def test_run_populates_seasons_people_appearances(conn, tmp_path):
    summary = scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert summary == {"seasons": 2, "people": 5, "images": 6}
    seasons = {r["number"]: r for r in conn.execute("SELECT * FROM seasons")}
    assert seasons[1]["title"] == "One"
    assert json.loads(seasons[2]["themes"]) == ["returnee"]
    assert seasons[2]["cast_reveals_winners"] == 1
    assert conn.execute("SELECT COUNT(*) c FROM appearances").fetchone()["c"] == 6
    # Bob appears in both seasons as one person
    assert conn.execute("SELECT COUNT(*) c FROM people WHERE name='Bob'").fetchone()["c"] == 1


def test_run_stores_placements_and_images(seeded, tmp_path):
    winner = seeded.execute(
        "SELECT p.name FROM placements pl JOIN appearances a ON a.id=pl.appearance_id "
        "JOIN people p ON p.id=a.person_id WHERE a.season_number=1 AND pl.finish_position=1"
    ).fetchone()
    assert winner["name"] == "Alice"
    paths = [r["image_path"] for r in seeded.execute("SELECT image_path FROM appearances")]
    assert all(p and (tmp_path / "images" / p).exists() for p in paths)


def test_run_creates_unwatched_status_and_keeps_existing(conn, tmp_path):
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert conn.execute("SELECT status FROM watch_status WHERE season_number=1").fetchone()["status"] == "unwatched"
    db.set_status(conn, 1, "watched")
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert conn.execute("SELECT status FROM watch_status WHERE season_number=1").fetchone()["status"] == "watched"


def test_second_run_downloads_no_new_images(conn, tmp_path):
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    second = scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert second["images"] == 0 and second["people"] == 0


def test_run_records_refresh_meta(conn, tmp_path):
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert db.get_meta(conn, "last_refresh_at")


def test_validation_fails_on_small_cast(conn, tmp_path):
    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=16)
    assert "season 1: only 3 castaways" in str(e.value)


def test_validation_requires_exactly_one_winner_in_complete_season(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = {**FakeWiki.SEASONS, 1: ("Survivor: One", ["Alice", "Bob", "Cara"],
                                            {"Alice": "2/3", "Bob": "2/3", "Cara": "3/3"})}
    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)
    assert "season 1: expected exactly 1 winner row, found 0" in str(e.value)
    assert "season 2" not in str(e.value)


def test_validation_rejects_two_winners_in_complete_season(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = {**FakeWiki.SEASONS, 1: ("Survivor: One", ["Alice", "Bob", "Cara"],
                                            {"Alice": "Winner", "Bob": "Winner", "Cara": "3/3"})}
    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)
    assert "season 1: expected exactly 1 winner row, found 2" in str(e.value)


def test_season_with_fewer_placements_than_cast_is_incomplete_and_exempt(conn, tmp_path):
    wiki = FakeWiki()
    # season 2 (latest) is still airing: only some placements known, no winner yet
    wiki.SEASONS = {**FakeWiki.SEASONS, 2: ("Survivor: Two", ["Dan", "Bob", "Eve"],
                                            {"Dan": "TBD", "Bob": "TBD", "Eve": "3/3"})}
    scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)


def test_incomplete_exemption_is_not_tied_to_latest_season(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = {**FakeWiki.SEASONS, 1: ("Survivor: One", ["Alice", "Bob", "Cara"],
                                            {"Alice": "TBD", "Bob": "TBD", "Cara": "TBD"})}
    scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)


def test_future_season_with_no_cast_and_no_winner_stops_loop(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = {**FakeWiki.SEASONS, 3: ("Survivor: Three", [], {})}
    counts = scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)
    assert counts["seasons"] == 2
    assert conn.execute("SELECT MAX(number) m FROM seasons").fetchone()["m"] == 2


def test_season_with_winner_but_no_cast_rows_still_fails(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = {**FakeWiki.SEASONS, 3: ("Survivor: Three", [], {})}
    wiki.declared = {3: "Someone"}
    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)
    assert "season 3: no cast rows parsed" in str(e.value)
    assert "Someone" not in str(e.value)


def test_refresh_meta_not_advanced_when_validation_fails(conn, tmp_path):
    with pytest.raises(scrape.ScrapeError):
        scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=16)
    assert db.get_meta(conn, "last_refresh_at") is None
    assert db.get_meta(conn, "last_refresh_summary") is None


def test_load_meta(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text("returnee_seasons: [8, 40]\ncast_reveals_winners: [40]\n")
    assert scrape.load_meta(p) == {"returnee": {8, 40}, "cast_reveals_winners": {40}}


def test_image_files_are_named_by_opaque_appearance_key(seeded, tmp_path):
    import re
    rows = seeded.execute("SELECT key, image_path FROM appearances").fetchall()
    assert rows
    for r in rows:
        assert re.fullmatch(r"[0-9a-f]{16}", r["key"])
        assert r["image_path"] == r["key"] + ".jpg"
        assert (tmp_path / "images" / r["image_path"]).exists()


def test_no_write_transaction_is_held_during_downloads(conn, tmp_path):
    """Status changes from another connection must not block while images download."""
    seen = []

    class WatchingWiki(FakeWiki):
        def download(self, url, dest):
            seen.append(conn.in_transaction)
            other = db.connect(tmp_path / "t.db")
            other.execute("PRAGMA busy_timeout=0")
            db.set_status(other, 1, "in_progress")
            other.close()
            super().download(url, dest)

    scrape.run(conn, WatchingWiki(), META, tmp_path / "images", min_cast=3)
    assert seen and not any(seen)
    assert conn.execute("SELECT status FROM watch_status WHERE season_number=1").fetchone()["status"] == "in_progress"


def test_rows_are_stored_alphabetically_not_in_wiki_order(conn, tmp_path):
    wiki = FakeWiki()
    # wiki table order is reverse finish order: Zed out first, Abe last (the winner)
    wiki.SEASONS = {1: ("Survivor: One", ["Zed", "Mia", "Abe"], {"Zed": "3/3", "Mia": "2/3", "Abe": "Winner"})}
    scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)
    assert [r["name"] for r in conn.execute("SELECT name FROM people ORDER BY id")] == ["Abe", "Mia", "Zed"]
    names = [r["name"] for r in conn.execute(
        "SELECT p.name FROM appearances a JOIN people p ON p.id=a.person_id ORDER BY a.id")]
    assert names == ["Abe", "Mia", "Zed"]


class MentorWiki(FakeWiki):
    """Season 1 table also lists 'Mentor', whose page has no infobox entry for season 1."""

    def __init__(self):
        super().__init__()
        self.SEASONS = {1: ("Survivor: One", ["Alice", "Bob", "Cara", "Mentor"],
                            {"Alice": "Winner", "Bob": "2/3", "Cara": "3/3", "Mentor": "x"})}

    def _castaway(self, name):
        if name == "Mentor":
            return "{{Contestant\n| image = Mentor.jpg\n| season = {{S2|9}}\n| place = 1/1\n}}\n"
        return super()._castaway(name)


def test_row_whose_page_has_no_entry_for_this_season_is_skipped(conn, tmp_path):
    counts = scrape.run(conn, MentorWiki(), META, tmp_path / "images", min_cast=3)
    assert counts["people"] == 3
    assert conn.execute("SELECT COUNT(*) c FROM people WHERE name='Mentor'").fetchone()["c"] == 0
    assert conn.execute("SELECT COUNT(*) c FROM appearances").fetchone()["c"] == 3
    assert conn.execute("SELECT COUNT(*) c FROM placements").fetchone()["c"] == 3


def test_row_with_missing_castaway_page_is_kept(conn, tmp_path):
    class MissingPageWiki(FakeWiki):
        def pages(self, titles):
            out = super().pages(titles)
            out.pop("Cara", None)
            return out
    scrape.run(conn, MissingPageWiki(), META, tmp_path / "images", min_cast=3)
    assert conn.execute("SELECT COUNT(*) c FROM people WHERE name='Cara'").fetchone()["c"] == 1


def _request_error(code=429):
    import httpx
    request = httpx.Request("GET", "https://wiki.test/api.php?titles=Alice%7CBob")
    return httpx.HTTPStatusError(f"x {request.url}", request=request,
                                 response=httpx.Response(code, request=request))


@pytest.mark.parametrize("make_exc,kind", [
    (lambda: _request_error(429), "HTTP 429"),
    (lambda: __import__("httpx").ConnectError("Alice Bob"), "network error"),
    (lambda: KeyError("Alice"), "parse error"),
])
def test_season_failure_is_isolated_and_message_is_name_free(conn, tmp_path, make_exc, kind):
    class FlakyWiki(FakeWiki):
        def pages(self, titles):
            if titles == ["Survivor: One"]:
                raise make_exc()
            return super().pages(titles)

    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, FlakyWiki(), META, tmp_path / "images", min_cast=3)
    msg = str(e.value)
    assert f"season 1: failed ({kind})" in msg
    assert "Alice" not in msg and "Bob" not in msg
    # season 2 was still scraped
    assert conn.execute("SELECT COUNT(*) c FROM appearances WHERE season_number=2").fetchone()["c"] == 3
    assert db.get_meta(conn, "last_refresh_at") is None


def test_multiple_season_failures_are_all_listed(conn, tmp_path):
    class AllFail(FakeWiki):
        def pages(self, titles):
            raise _request_error(500)

    with pytest.raises(scrape.ScrapeError) as e:
        scrape.run(conn, AllFail(), META, tmp_path / "images", min_cast=3)
    assert "season 1: failed (HTTP 500)" in str(e.value) and "season 2: failed (HTTP 500)" in str(e.value)


def test_run_reports_progress_counts_only(conn, tmp_path):
    seen = []
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", progress=seen.append, min_cast=3)
    assert seen == ["season 1", "season 2"]


def test_run_default_forwards_progress(tmp_path, monkeypatch):
    got = {}
    monkeypatch.setattr(scrape, "load_meta", lambda p: META)
    monkeypatch.setattr(scrape, "WikiClient", lambda: FakeWiki())
    monkeypatch.setattr(scrape, "run", lambda conn, wiki, meta, images_dir, progress=None, **k: got.setdefault("p", progress) and {"seasons": 0})
    monkeypatch.setattr(scrape, "import_episode_data", lambda conn, fetch=None, progress=None: {"ready": 0, "incomplete": 0})
    cb = lambda m: None  # noqa: E731
    scrape.run_default(tmp_path / "t.db", tmp_path / "images", "ignored.yaml", progress=cb)
    assert got["p"] is cb


def test_run_default_adds_episode_counts_to_the_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(scrape, "load_meta", lambda p: META)
    monkeypatch.setattr(scrape, "WikiClient", lambda: FakeWiki())
    monkeypatch.setattr(scrape, "run", lambda conn, wiki, meta, images_dir, progress=None, **k: {"seasons": 2})
    monkeypatch.setattr(scrape, "import_episode_data", lambda conn, fetch=None, progress=None: {"ready": 1, "incomplete": 0})
    monkeypatch.setattr(scrape, "_make_face_crops", lambda images_dir: None)
    counts = scrape.run_default(tmp_path / "t.db", tmp_path / "images", "ignored.yaml")
    assert counts == {"seasons": 2, "episodes": {"ready": 1, "incomplete": 0}}


def test_load_meta_missing_file_fails_closed(tmp_path):
    with pytest.raises(scrape.ScrapeError):
        scrape.load_meta(tmp_path / "nope.yaml")


@pytest.mark.parametrize("content", [
    "",
    "# only a comment\n",
    "returnee_seasons: [8]\n",
    "cast_reveals_winners: [40]\n",
    "returnee_seasons: 8\ncast_reveals_winners: [40]\n",
    "returnee_seasons: [8]\ncast_reveals_winners: null\n",
    "- just\n- a list\n",
    "key: [unclosed\n",
])
def test_load_meta_rejects_empty_or_incomplete_config(tmp_path, content):
    p = tmp_path / "m.yaml"
    p.write_text(content)
    with pytest.raises(scrape.ScrapeError):
        scrape.load_meta(p)


def test_cast_reveals_winners_is_never_downgraded_by_upsert(conn, tmp_path):
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    assert conn.execute("SELECT cast_reveals_winners c FROM seasons WHERE number=2").fetchone()["c"] == 1
    broken = {"returnee": set(), "cast_reveals_winners": set()}
    scrape.run(conn, FakeWiki(), broken, tmp_path / "images", min_cast=3)
    assert conn.execute("SELECT cast_reveals_winners c FROM seasons WHERE number=2").fetchone()["c"] == 1
