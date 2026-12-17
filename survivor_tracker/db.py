import sqlite3
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("unwatched", "in_progress", "watched")

SCHEMA = """
CREATE TABLE IF NOT EXISTS seasons (
  number INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  year INTEGER,
  location TEXT,
  themes TEXT NOT NULL DEFAULT '[]',
  cast_reveals_winners INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS watch_status (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'unwatched' CHECK (status IN ('unwatched','in_progress','watched')),
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS people (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE DEFAULT (lower(hex(randomblob(8)))),
  name TEXT NOT NULL,
  wiki_title TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS appearances (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE DEFAULT (lower(hex(randomblob(8)))),
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  person_id INTEGER NOT NULL REFERENCES people(id),
  age INTEGER,
  hometown TEXT,
  occupation TEXT,
  image_path TEXT,
  UNIQUE (season_number, person_id)
);
CREATE TABLE IF NOT EXISTS placements (
  appearance_id INTEGER PRIMARY KEY REFERENCES appearances(id) ON DELETE CASCADE,
  finish_position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tribes (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  color TEXT NOT NULL,
  text_color TEXT NOT NULL,
  PRIMARY KEY (season_number, key)
);
CREATE TABLE IF NOT EXISTS starting_tribes (
  appearance_id INTEGER PRIMARY KEY REFERENCES appearances(id) ON DELETE CASCADE,
  key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bio_cache (
  person_id INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
  fetched_at TEXT NOT NULL,
  wikitext TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS episodes (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  number INTEGER NOT NULL,
  PRIMARY KEY (season_number, number)
);
CREATE TABLE IF NOT EXISTS roster_events (
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('out','back')),
  how TEXT CHECK (how IS NULL OR how IN ('voted','quit','medical','other')),
  PRIMARY KEY (appearance_id, episode, kind)
);
CREATE TABLE IF NOT EXISTS tribe_events (
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  tribe_key TEXT NOT NULL,
  merged INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (appearance_id, episode)
);
CREATE TABLE IF NOT EXISTS episode_position (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL CHECK (episode >= 1),
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS episode_data_status (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('ready','incomplete')),
  tallied INTEGER NOT NULL DEFAULT 0,
  complete INTEGER
);
CREATE TABLE IF NOT EXISTS challenge_wins (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  prize TEXT NOT NULL CHECK (prize IN ('immunity','reward')),
  tribe_key TEXT,
  appearance_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  CHECK ((tribe_key IS NULL) != (appearance_id IS NULL))
);
CREATE TABLE IF NOT EXISTS player_tallies (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  immunity_wins INTEGER NOT NULL DEFAULT 0 CHECK (immunity_wins >= 0),
  reward_wins INTEGER NOT NULL DEFAULT 0 CHECK (reward_wins >= 0),
  votes_against INTEGER NOT NULL DEFAULT 0 CHECK (votes_against >= 0),
  right_votes INTEGER NOT NULL DEFAULT 0 CHECK (right_votes >= 0),
  counted_votes INTEGER NOT NULL DEFAULT 0 CHECK (counted_votes >= 0),
  PRIMARY KEY (season_number, episode, appearance_id)
);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


# Columns added after a table first shipped. CREATE TABLE IF NOT EXISTS leaves an older table alone,
# so init adds any that are missing. Names and definitions are constants, never user input.
NEW_COLUMNS = (
    ("roster_events", "how", "TEXT CHECK (how IS NULL OR how IN ('voted','quit','medical','other'))"),
    ("tribe_events", "merged", "INTEGER NOT NULL DEFAULT 0"),
    ("episode_data_status", "tallied", "INTEGER NOT NULL DEFAULT 0"),
    ("episode_data_status", "complete", "INTEGER"),
)


def init(conn):
    conn.executescript(SCHEMA)
    for table, column, definition in NEW_COLUMNS:
        if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()


def ensure_watch_status(conn, season_number):
    conn.execute(
        "INSERT OR IGNORE INTO watch_status (season_number, status, updated_at) VALUES (?, 'unwatched', ?)",
        (season_number, now_iso()),
    )
    conn.commit()


def set_status(conn, season_number, status):
    if status not in STATUSES:
        raise ValueError(f"invalid status: {status}")
    ensure_watch_status(conn, season_number)
    conn.execute(
        "UPDATE watch_status SET status=?, updated_at=? WHERE season_number=?",
        (status, now_iso(), season_number),
    )
    if status == "in_progress":
        conn.execute(
            "INSERT OR IGNORE INTO episode_position (season_number, episode, updated_at) VALUES (?, 1, ?)",
            (season_number, now_iso()),
        )
    else:
        conn.execute("DELETE FROM episode_position WHERE season_number = ?", (season_number,))
    conn.commit()


def get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()


def get_bio_cache(conn, person_id):
    return conn.execute(
        "SELECT fetched_at, wikitext FROM bio_cache WHERE person_id=?", (person_id,)
    ).fetchone()


def set_bio_cache(conn, person_id, wikitext):
    conn.execute(
        "INSERT INTO bio_cache (person_id, fetched_at, wikitext) VALUES (?, ?, ?) "
        "ON CONFLICT(person_id) DO UPDATE SET fetched_at=excluded.fetched_at, wikitext=excluded.wikitext",
        (person_id, now_iso(), wikitext),
    )
    conn.commit()
