import sqlite3

import pytest

from survivor_tracker import db

NEW_TABLES = {"episodes", "roster_events", "tribe_events", "episode_position", "episode_data_status"}


def season(conn, number=1):
    conn.execute("INSERT INTO seasons (number, title) VALUES (?, 'One')", (number,))
    db.ensure_watch_status(conn, number)


def position(conn):
    row = conn.execute("SELECT episode FROM episode_position WHERE season_number = 1").fetchone()
    return row["episode"] if row else None


def test_new_tables_exist(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert NEW_TABLES <= names


def test_marking_in_progress_starts_at_episode_one(conn):
    season(conn)
    db.set_status(conn, 1, "in_progress")
    assert position(conn) == 1


def test_marking_in_progress_again_keeps_the_position(conn):
    season(conn)
    db.set_status(conn, 1, "in_progress")
    conn.execute("UPDATE episode_position SET episode = 4 WHERE season_number = 1")
    db.set_status(conn, 1, "in_progress")
    assert position(conn) == 4


def test_leaving_in_progress_clears_the_position(conn):
    season(conn)
    for status in ("unwatched", "watched"):
        db.set_status(conn, 1, "in_progress")
        db.set_status(conn, 1, status)
        assert position(conn) is None


def columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def test_new_columns_exist_on_a_fresh_database(conn):
    assert "how" in columns(conn, "roster_events")
    assert "merged" in columns(conn, "tribe_events")


def test_how_only_accepts_known_values(conn):
    season(conn)
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('A', 'A')")
    conn.execute("INSERT INTO appearances (season_number, person_id) VALUES (1, 1)")
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (1, 1, 'out', 'voted')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (1, 2, 'out', 'banished')")


def test_merged_defaults_to_zero(conn):
    season(conn)
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('A', 'A')")
    conn.execute("INSERT INTO appearances (season_number, person_id) VALUES (1, 1)")
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (1, 2, 'a')")
    assert conn.execute("SELECT merged FROM tribe_events").fetchone()["merged"] == 0


def test_an_older_database_is_migrated_and_keeps_its_rows(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.executescript("""
        CREATE TABLE roster_events (appearance_id INTEGER NOT NULL, episode INTEGER NOT NULL,
          kind TEXT NOT NULL CHECK (kind IN ('out','back')), PRIMARY KEY (appearance_id, episode, kind));
        CREATE TABLE tribe_events (appearance_id INTEGER NOT NULL, episode INTEGER NOT NULL,
          tribe_key TEXT NOT NULL, PRIMARY KEY (appearance_id, episode));
        INSERT INTO roster_events VALUES (7, 2, 'out');
        INSERT INTO tribe_events VALUES (7, 3, 'a');
    """)
    raw.commit()
    raw.close()
    conn = db.connect(path)
    db.init(conn)
    db.init(conn)  # running it again changes nothing
    assert tuple(conn.execute("SELECT episode, kind, how FROM roster_events").fetchone()) == (2, "out", None)
    assert tuple(conn.execute("SELECT episode, tribe_key, merged FROM tribe_events").fetchone()) == (3, "a", 0)
