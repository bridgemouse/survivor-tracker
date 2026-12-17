"""Updating only the airing season, against the two invented wiki seasons and invented episode data."""
import json

import httpx
import pytest

from conftest import META, FakeWiki
from survivor_tracker import current, db, episodes, scrape, spoiler


def data(season=2, winner=False):
    names = ["Dan", "Bob", "Eve"]
    return {
        "castaways": [{"castaway_id": n, "castaway": n, "full_name": n, "age": 30, "season": season, "version": "US",
                       "result": "Sole Survivor" if winner and n == "Dan" else ""} for n in names],
        "episodes": [{"season": season, "episode": e, "version": "US"} for e in (1, 2)],
        "boot_mapping": [{"castaway_id": n, "episode": e, "game_status": "In the game", "season": season,
                          "version": "US"} for n in names for e in (1, 2)],
        "tribe_mapping": [],
    }


class Source:
    """A stand-in for survivoR: a version tag and the files behind it."""

    def __init__(self, files=None):
        self.tag, self.files, self.downloads = "v1", files or data(), 0

    def etags(self):
        return {name: self.tag for name in episodes.FILES}

    def fetch(self):
        self.downloads += 1
        return self.files


class Wiki(FakeWiki):
    def __init__(self):
        super().__init__()
        self.requests = 0

    def season_page_title(self, n):
        self.requests += 1
        return super().season_page_title(n)

    def pages(self, titles):
        self.requests += 1
        return super().pages(titles)


@pytest.fixture
def world(conn, tmp_path):
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    wiki, source = Wiki(), Source()

    def update(**options):
        return current.update_current(conn, wiki, META, tmp_path / "images",
                                      **{"etags": source.etags, "fetch": source.fetch, **options})

    return conn, wiki, source, update


def test_the_first_update_imports_the_newest_season_only(world):
    conn, _, source, update = world
    assert update() == {"mode": "current", "season": 2, "through": 2, "changed": True}
    assert spoiler.data_span(conn, 2) == (0, 2)
    assert spoiler.data_span(conn, 1) == (None, None)
    assert source.downloads == 1


def test_unchanged_data_costs_no_wiki_request_and_no_download(world):
    _, wiki, source, update = world
    update()
    wiki.requests = 0
    assert update() == {"mode": "current", "season": 2, "through": 2, "changed": False}
    assert wiki.requests == 0 and source.downloads == 1


def test_a_forced_update_rereads_the_wiki_season_but_not_unchanged_files(world):
    _, wiki, source, update = world
    update()
    wiki.requests = 0
    update(force=True)
    assert wiki.requests > 0 and source.downloads == 1


def test_changed_data_is_downloaded_again(world):
    _, _, source, update = world
    update()
    source.tag = "v2"
    assert update()["changed"] is True and source.downloads == 2


def test_nothing_is_airing_once_the_season_has_a_winner_and_no_next_one_exists(world):
    conn, _, source, update = world
    source.files = data(winner=True)
    assert update()["through"] is None  # a finished season's episode count is not reported
    assert update() == {"mode": "current", "season": None, "through": None, "changed": False}
    assert source.downloads == 1 and current.status(conn) is None


def test_a_new_season_is_picked_up_after_the_last_one_ends(world):
    conn, wiki, source, update = world
    source.files = data(winner=True)
    update()
    wiki.SEASONS = {**FakeWiki.SEASONS, 3: ("Survivor: Three", ["Fay", "Gus", "Hil"],
                                           {"Fay": "", "Gus": "", "Hil": ""})}
    assert update()["season"] == 3
    assert conn.execute("SELECT COUNT(*) c FROM appearances WHERE season_number = 3").fetchone()["c"] == 3
    wiki.requests = 0
    update()
    assert wiki.requests == 0  # survivoR has nothing for it yet; no daily re-reading


def test_a_failed_download_is_reported_without_names_and_retried_next_time(world):
    conn, _, _, update = world

    def broken():
        raise httpx.ConnectError("boom", request=httpx.Request("GET", "https://example.test/x.json"))

    with pytest.raises(scrape.ScrapeError) as refused:
        update(fetch=broken)
    assert str(refused.value) == "network error contacting episode data"
    assert db.get_meta(conn, "episode_etags") is None
    assert update()["changed"] is True


def test_a_failed_version_check_is_reported_too(world):
    conn, wiki, _, _ = world

    def broken():
        raise httpx.ConnectError("boom", request=httpx.Request("HEAD", "https://example.test/x.json"))

    with pytest.raises(scrape.ScrapeError, match="network error contacting episode data"):
        current.update_current(conn, wiki, META, None, etags=broken)


def test_with_no_seasons_yet_a_full_refresh_is_asked_for(conn, tmp_path):
    with pytest.raises(scrape.ScrapeError, match="Refresh data"):
        current.update_current(conn, Wiki(), META, tmp_path / "images", etags=Source().etags)


def test_the_status_line_describes_an_open_season(world):
    conn, _, _, update = world
    assert current.status(conn) is None
    update()
    line = current.status(conn)
    assert (line["season"], line["through"]) == (2, 2) and line["checked_at"]


def test_a_full_refresh_stores_the_versions_it_imported(world):
    conn, _, source, update = world
    scrape.import_episode_data(conn, fetch=source.fetch, etags=source.etags)
    assert json.loads(db.get_meta(conn, "episode_etags")) == source.etags()
    assert update()["changed"] is False


def test_checking_versions_downloads_nothing():
    seen = []

    def handler(request):
        seen.append(request.method)
        return httpx.Response(200, headers={"etag": f'"{request.url.path.rsplit("/", 1)[1]}"'})

    tags = episodes.current_etags(httpx.Client(transport=httpx.MockTransport(handler)))
    assert set(tags) == set(episodes.FILES) and set(seen) == {"HEAD"}


THREE = {**FakeWiki.SEASONS, 3: ("Survivor: Three", ["Fay", "Gus", "Hil"], {"Fay": "", "Gus": "", "Hil": ""})}


def announce_season_three(conn, tmp_path):
    wiki = FakeWiki()
    wiki.SEASONS = THREE
    scrape.run(conn, wiki, META, tmp_path / "images", min_cast=3)


def test_an_announced_next_season_does_not_take_over_the_airing_one(world, tmp_path):
    conn, _, source, update = world
    update()
    announce_season_three(conn, tmp_path)
    source.tag = "v2"
    assert update()["season"] == 2
    assert current.status(conn)["season"] == 2


def test_a_new_season_left_without_a_cast_is_read_again(world):
    conn, wiki, source, update = world
    source.files = data(winner=True)
    update()
    conn.execute("INSERT INTO seasons (number, title) VALUES (3, 'Three')")  # a first read that stopped halfway
    conn.commit()
    wiki.SEASONS = THREE
    update()  # nothing changed at survivoR, but the season still has no cast
    assert conn.execute("SELECT COUNT(*) c FROM appearances WHERE season_number = 3").fetchone()["c"] == 3


def test_late_data_for_a_finished_season_is_still_imported(world):
    conn, _, source, update = world
    source.files = data(winner=True)
    update()
    assert conn.execute("SELECT COUNT(*) c FROM challenge_wins").fetchone()["c"] == 0
    source.tag = "v2"
    source.files = {**data(winner=True), "challenge_results": [
        {"castaway_id": "Dan", "episode": 2, "tribe": "", "tribe_status": "Merged", "season": 2, "version": "US",
         "won_individual_immunity": 1}]}
    update()
    assert conn.execute("SELECT COUNT(*) c FROM challenge_wins").fetchone()["c"] == 1
