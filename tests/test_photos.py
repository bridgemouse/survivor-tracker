from pathlib import Path

from fastapi.testclient import TestClient

from survivor_tracker import api, db, photos, scrape, spoiler
from conftest import OWNER, FakeWiki, META

PAGE = "{{Contestant\n| image = S1 Alice.jpg\n| season = {{S2|1}}\n}}\n"


class PhotoWiki(FakeWiki):
    def __init__(self):
        super().__init__()
        self.fetched = []

    def pages(self, titles):
        return {t: (t, PAGE) for t in titles}

    def download(self, url, dest):
        self.fetched.append(url)
        Path(dest).write_bytes(b"FULL")


def test_full_photo_downloads_once_at_full_width(tmp_path):
    wiki = PhotoWiki()
    first = photos.full_photo(tmp_path, wiki, "abc", 1, lambda: PAGE)
    second = photos.full_photo(tmp_path, wiki, "abc", 1, lambda: PAGE)
    assert first == second and first.read_bytes() == b"FULL"
    assert len(wiki.fetched) == 1 and "scale-to-width-down/1600" in wiki.fetched[0]


def test_full_photo_failures_return_none(tmp_path):
    assert photos.full_photo(tmp_path, PhotoWiki(), "a", 1, lambda: None) is None
    assert photos.full_photo(tmp_path, PhotoWiki(), "b", 9, lambda: PAGE) is None

    class Broken(PhotoWiki):
        def download(self, url, dest):
            raise RuntimeError("x")
    assert photos.full_photo(tmp_path, Broken(), "c", 1, lambda: PAGE) is None


def test_photo_route_and_locked_season(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    keys = {r["name"]: r["key"] for r in conn.execute("SELECT name, key FROM people")}
    client = TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}, wiki=PhotoWiki()), headers=OWNER)
    assert client.get(f"/api/people/{keys['Alice']}/photo?season=1").content == b"FULL"
    assert client.get(f"/api/people/{keys['Dan']}/photo?season=2").status_code == 404   # locked
    assert client.get(f"/api/people/{keys['Alice']}/photo?season=2").status_code == 404
    assert client.get("/api/people/nope/photo?season=1").status_code == 404


def test_winner_image_only_for_watched_seasons(seeded):
    assert all("winner_image" not in s for s in spoiler.list_seasons(seeded, 1))
    db.set_status(seeded, 1, "in_progress")
    assert all("winner_image" not in s for s in spoiler.list_seasons(seeded, 1))
    db.set_status(seeded, 1, "watched")
    one, two = spoiler.list_seasons(seeded, 1)
    alice = next(c for c in spoiler.get_season(seeded, 1, 1)["cast"] if c["is_winner"])
    assert one["winner_image"] == alice["image"] and "winner_image" not in two


def test_winner_name_is_sent_only_with_watched_seasons(seeded):
    assert all("winner_name" not in s for s in spoiler.list_seasons(seeded, 1))
    db.set_status(seeded, 1, "in_progress")
    assert all("winner_name" not in s for s in spoiler.list_seasons(seeded, 1))
    db.set_status(seeded, 1, "watched")
    one, two = spoiler.list_seasons(seeded, 1)
    assert one["winner_name"] == "Alice" and "winner_name" not in two
