import pytest
from survivor_tracker import db


def test_init_creates_tables(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init(conn)
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"seasons", "watch_status", "people", "appearances", "placements", "meta"} <= names


def test_set_status_validates_and_persists(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init(conn)
    conn.execute("INSERT INTO seasons (number, title) VALUES (1, 'Borneo')")
    db.ensure_watch_status(conn, 1)
    db.set_status(conn, 1, "watched")
    assert conn.execute("SELECT status FROM watch_status WHERE season_number=1").fetchone()["status"] == "watched"
    with pytest.raises(ValueError):
        db.set_status(conn, 1, "bogus")


def test_meta_roundtrip(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init(conn)
    assert db.get_meta(conn, "k") is None
    db.set_meta(conn, "k", "v")
    assert db.get_meta(conn, "k") == "v"


def test_connect_uses_wal_and_busy_timeout(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 15000


def test_bio_cache_roundtrip(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init(conn)
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Alice', 'Alice')")
    pid = conn.execute("SELECT id FROM people").fetchone()["id"]
    assert db.get_bio_cache(conn, pid) is None
    db.set_bio_cache(conn, pid, "first")
    db.set_bio_cache(conn, pid, "second")
    row = db.get_bio_cache(conn, pid)
    assert row["wikitext"] == "second" and row["fetched_at"]
