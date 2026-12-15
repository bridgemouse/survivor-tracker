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
