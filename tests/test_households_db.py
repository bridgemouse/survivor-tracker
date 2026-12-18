import sqlite3

import pytest

from survivor_tracker import db, viewers

OLD = """
CREATE TABLE seasons (number INTEGER PRIMARY KEY, title TEXT NOT NULL, year INTEGER, location TEXT,
  themes TEXT NOT NULL DEFAULT '[]', cast_reveals_winners INTEGER NOT NULL DEFAULT 0);
CREATE TABLE watch_status (season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'unwatched' CHECK (status IN ('unwatched','in_progress','watched')),
  updated_at TEXT NOT NULL);
CREATE TABLE episode_position (season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL CHECK (episode >= 1), updated_at TEXT NOT NULL);
INSERT INTO seasons (number, title) VALUES (1, 'One'), (2, 'Two');
INSERT INTO watch_status VALUES (1, 'watched', '2026-01-01'), (2, 'in_progress', '2026-01-02');
INSERT INTO episode_position VALUES (2, 7, '2026-01-03');
"""

STATUS = "SELECT household_id, season_number, status, updated_at FROM watch_status ORDER BY 1, 2"
POSITION = "SELECT household_id, season_number, episode, updated_at FROM episode_position ORDER BY 1, 2"


def rows(conn, sql):
    return [tuple(r) for r in conn.execute(sql)]


def old_database(path):
    raw = sqlite3.connect(path)
    raw.executescript(OLD)
    raw.close()
    return db.connect(path)


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init(c)
    c.executemany("INSERT INTO seasons (number, title) VALUES (?, ?)", [(1, "One"), (2, "Two")])
    c.commit()
    yield c
    c.close()


def test_an_existing_list_moves_to_the_first_household_unchanged(tmp_path):
    conn = old_database(tmp_path / "t.db")
    db.init(conn)
    assert rows(conn, STATUS) == [(1, 1, "watched", "2026-01-01"), (1, 2, "in_progress", "2026-01-02")]
    assert rows(conn, POSITION) == [(1, 2, 7, "2026-01-03")]
    assert rows(conn, "SELECT id FROM households") == [(1,)]


def test_the_database_is_copied_before_it_is_changed(tmp_path):
    conn = old_database(tmp_path / "t.db")
    db.init(conn)
    copy = sqlite3.connect(tmp_path / "t.db.before-households")
    assert copy.execute("SELECT COUNT(*) FROM watch_status").fetchone()[0] == 2
    assert "household_id" not in [r[1] for r in copy.execute("PRAGMA table_info(watch_status)")]
    copy.close()


def test_starting_again_changes_nothing(tmp_path):
    conn = old_database(tmp_path / "t.db")
    db.init(conn)
    before = rows(conn, STATUS), rows(conn, POSITION)
    db.init(conn)
    assert (rows(conn, STATUS), rows(conn, POSITION)) == before


def test_a_failed_move_leaves_the_old_tables_alone(tmp_path):
    conn = old_database(tmp_path / "t.db")
    # A position the new table would refuse makes the copy fail part way.
    conn.execute("PRAGMA ignore_check_constraints=ON")
    conn.execute("UPDATE episode_position SET episode = 0")
    conn.commit()
    conn.execute("PRAGMA ignore_check_constraints=OFF")
    with pytest.raises(sqlite3.IntegrityError):
        db.init(conn)
    assert "household_id" not in [r[1] for r in conn.execute("PRAGMA table_info(watch_status)")]
    assert conn.execute("SELECT COUNT(*) FROM watch_status").fetchone()[0] == 2


def test_a_new_database_needs_no_copy(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init(conn)
    assert not (tmp_path / "t.db.before-households").exists()
    assert rows(conn, "SELECT id FROM households") == [(1,)]


def test_each_household_has_its_own_status_and_position(conn):
    robin = viewers.add(conn, "Ann", None)
    other = viewers.add(conn, "Robin", None)
    db.set_status(conn, 1, "watched", household=robin["household_id"])
    db.set_status(conn, 1, "in_progress", household=other["household_id"])
    assert [r[:3] for r in rows(conn, STATUS)] == [(1, 1, "watched"), (other["household_id"], 1, "in_progress")]
    assert [r[:3] for r in rows(conn, POSITION)] == [(other["household_id"], 1, 1)]


def test_the_first_person_takes_the_existing_list_whatever_they_choose(conn):
    assert viewers.add(conn, "Ann", None)["household_id"] == 1


def test_later_people_start_their_own_list_or_join_one(conn):
    viewers.add(conn, "Ann", None)
    own = viewers.add(conn, "Ben", None)
    joined = viewers.add(conn, "Cat", own["household_id"])
    assert own["household_id"] != 1 and joined["household_id"] == own["household_id"]
    assert viewers.households(conn) == [
        {"id": 1, "viewers": [{"id": 1, "name": "Ann", "owner": True}]},
        {"id": own["household_id"], "viewers": [{"id": own["id"], "name": "Ben"}, {"id": joined["id"], "name": "Cat"}]},
    ]


@pytest.mark.parametrize("name, code", [("  ", "bad_name"), ("x" * 25, "bad_name"), (" ann ", "name_taken")])
def test_names_are_short_and_unique(conn, name, code):
    viewers.add(conn, "Ann", None)
    with pytest.raises(viewers.ViewerError) as refused:
        viewers.add(conn, name, None)
    assert refused.value.code == code


def test_joining_a_household_that_is_not_there_is_refused(conn):
    viewers.add(conn, "Ann", None)
    with pytest.raises(viewers.ViewerError) as refused:
        viewers.add(conn, "Ben", 99)
    assert refused.value.code == "no_such_household"


def test_removing_the_last_person_takes_the_households_list_with_them(conn):
    viewers.add(conn, "Ann", None)
    ben = viewers.add(conn, "Ben", None)
    cat = viewers.add(conn, "Cat", ben["household_id"])
    db.set_status(conn, 2, "in_progress", household=ben["household_id"])
    viewers.remove(conn, ben["id"])
    assert len(rows(conn, STATUS)) == 1
    viewers.remove(conn, cat["id"])
    assert rows(conn, STATUS) == [] and rows(conn, POSITION) == []
    assert rows(conn, "SELECT id FROM households") == [(1,)]
    assert viewers.get(conn, ben["id"]) is None


def test_a_removed_persons_number_is_not_given_out_again(conn):
    viewers.add(conn, "Ann", None)
    ben = viewers.add(conn, "Ben", None)
    viewers.remove(conn, ben["id"])
    again = viewers.add(conn, "Cat", None)
    assert again["id"] > ben["id"] and again["household_id"] > ben["household_id"]


def test_the_first_person_is_the_owner_and_cannot_be_removed(conn):
    ann = viewers.add(conn, "Ann", None)
    partner = viewers.add(conn, "Sam", ann["household_id"])
    with pytest.raises(viewers.ViewerError) as refused:
        viewers.remove(conn, ann["id"])
    assert refused.value.code == "owner"
    assert viewers.get(conn, ann["id"]) is not None
    assert viewers.households(conn)[0]["viewers"] == [
        {"id": ann["id"], "name": "Ann", "owner": True}, {"id": partner["id"], "name": "Sam"}]
    assert viewers.remove(conn, partner["id"])


def test_an_earlier_copy_is_never_written_over(tmp_path):
    (tmp_path / "t.db.before-households").write_bytes(b"the first copy")
    conn = old_database(tmp_path / "t.db")
    db.init(conn)
    assert (tmp_path / "t.db.before-households").read_bytes() == b"the first copy"
    copy = sqlite3.connect(tmp_path / "t.db.before-households-2")
    assert copy.execute("SELECT COUNT(*) FROM watch_status").fetchone()[0] == 2
    copy.close()
