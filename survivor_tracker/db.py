import sqlite3
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("unwatched", "in_progress", "watched")
FIRST_HOUSEHOLD = 1  # takes over a list kept before there were households, and looks after the data

# Kept apart from SCHEMA: an older database has these two without a household, and init rebuilds them.
WATCH_STATUS = """CREATE TABLE IF NOT EXISTS watch_status (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'unwatched' CHECK (status IN ('unwatched','in_progress','watched')),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (household_id, season_number)
)"""
EPISODE_POSITION = """CREATE TABLE IF NOT EXISTS episode_position (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL CHECK (episode >= 1),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (household_id, season_number)
)"""
# AUTOINCREMENT: a removed person's cookie must never come to mean someone else.
HOUSEHOLDS = """
CREATE TABLE IF NOT EXISTS households (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS viewers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  created_at TEXT NOT NULL
);
-- The voting game. A vote goes with its person and the step it was for; tapped results and the
-- curveball switches go with their household.
CREATE TABLE IF NOT EXISTS votes (
  viewer_id INTEGER NOT NULL REFERENCES viewers(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  step TEXT NOT NULL,
  tribe_key TEXT,
  person_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  updated_at TEXT NOT NULL,
  CHECK ((tribe_key IS NULL) != (person_id IS NULL)),
  PRIMARY KEY (viewer_id, season_number, episode, step)
);
CREATE TABLE IF NOT EXISTS game_episodes (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  no_reward INTEGER NOT NULL DEFAULT 0,
  nobody_home INTEGER NOT NULL DEFAULT 0,
  extra TEXT NOT NULL DEFAULT '',
  opened TEXT NOT NULL DEFAULT 'reward',
  PRIMARY KEY (household_id, season_number, episode)
);
CREATE TABLE IF NOT EXISTS manual_episodes (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (household_id, season_number, episode)
);
CREATE TABLE IF NOT EXISTS manual_results (
  household_id INTEGER NOT NULL,
  season_number INTEGER NOT NULL,
  episode INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('reward','immunity','exit','winner')),
  tribe_key TEXT,
  appearance_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  CHECK ((tribe_key IS NULL) != (appearance_id IS NULL)),
  FOREIGN KEY (household_id, season_number, episode)
    REFERENCES manual_episodes (household_id, season_number, episode) ON DELETE CASCADE
);
-- The furthest episode a household has been at. Stepping back must not reopen voting.
CREATE TABLE IF NOT EXISTS episode_reached (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  undone INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (household_id, season_number)
);
-- A step the household has finished, and what it typed in for it when the data did not have the result.
CREATE TABLE IF NOT EXISTS step_done (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  step TEXT NOT NULL,
  PRIMARY KEY (household_id, season_number, episode, step)
);
CREATE TABLE IF NOT EXISTS step_results (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  step TEXT NOT NULL,
  tribe_key TEXT,
  appearance_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  CHECK ((tribe_key IS NULL) != (appearance_id IS NULL))
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS seasons (
  number INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  year INTEGER,
  location TEXT,
  themes TEXT NOT NULL DEFAULT '[]',
  cast_reveals_winners INTEGER NOT NULL DEFAULT 0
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
-- The final tribal council: one row per juror and finalist, vote 1 where the juror voted for that finalist.
CREATE TABLE IF NOT EXISTS jury_votes (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  juror_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  finalist_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  vote INTEGER NOT NULL CHECK (vote IN (0, 1)),
  PRIMARY KEY (juror_id, finalist_id)
);
-- A season's numbers from survivoR: cast, tribes, jury, viewers; each episode's viewers and rating; confessionals.
CREATE TABLE IF NOT EXISTS season_stats (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  n_cast INTEGER, n_tribes INTEGER, n_finalists INTEGER, n_jury INTEGER,
  viewers_premiere INTEGER, viewers_finale INTEGER, viewers_mean REAL
);
CREATE TABLE IF NOT EXISTS episode_ratings (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  viewers INTEGER, rating REAL, n_ratings INTEGER,
  PRIMARY KEY (season_number, episode)
);
CREATE TABLE IF NOT EXISTS confessionals (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  count INTEGER NOT NULL CHECK (count >= 0),
  PRIMARY KEY (season_number, episode, appearance_id)
);
-- Every vote at every tribal council: one row per attendee and round. target_id is null where nobody was voted for
-- (a shot in the dark, a fire challenge), left_id is who left the council, if anyone did.
CREATE TABLE IF NOT EXISTS tribal_votes (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  council INTEGER NOT NULL,
  round INTEGER NOT NULL DEFAULT 1,
  voter_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  target_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  left_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  nullified INTEGER NOT NULL DEFAULT 0,
  tie INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS tribal_votes_season ON tribal_votes (season_number, episode, council);
-- Hidden advantages (idols and the rest) and what happened to each: found, played, passed on, lost with the player.
CREATE TABLE IF NOT EXISTS advantages (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  advantage_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  PRIMARY KEY (season_number, advantage_id)
);
CREATE TABLE IF NOT EXISTS advantage_events (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  advantage_id INTEGER NOT NULL,
  sequence INTEGER,
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  event TEXT NOT NULL,
  episode INTEGER,
  played_for_id INTEGER REFERENCES appearances(id) ON DELETE CASCADE,
  success INTEGER,
  votes_nullified INTEGER
);
CREATE INDEX IF NOT EXISTS advantage_events_season ON advantage_events (season_number, advantage_id);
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
    ("episode_reached", "undone", "INTEGER NOT NULL DEFAULT 0"),
    ("votes", "second_id", "INTEGER REFERENCES appearances(id) ON DELETE CASCADE"),  # the second pick of two winners
    ("game_episodes", "two_winners", "TEXT NOT NULL DEFAULT ''"),  # the steps won by two players
)


def _without_household(conn):
    columns = {row[1] for row in conn.execute("PRAGMA table_info(watch_status)")}
    return bool(columns) and "household_id" not in columns


def _claim_name(wanted):
    """Create an empty file that no one else has: an earlier copy is never written over."""
    path, n = wanted, 1
    while True:
        try:
            open(path, "xb").close()
            return path
        except FileExistsError:
            n += 1
            path = f"{wanted}-{n}"


def _move_to_households(conn):
    """Give a list kept before there were households to the first one. All of it moves, or none."""
    path = conn.execute("PRAGMA database_list").fetchone()["file"]
    copy = sqlite3.connect(_claim_name(path + ".before-households"))
    try:
        conn.backup(copy)
    finally:
        copy.close()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if _without_household(conn):  # another process may have moved it while this one waited
            for table, create, columns in (
                    ("watch_status", WATCH_STATUS, "season_number, status, updated_at"),
                    ("episode_position", EPISODE_POSITION, "season_number, episode, updated_at")):
                conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
                conn.execute(create)
                conn.execute(f"INSERT INTO {table} (household_id, {columns}) "
                             f"SELECT {FIRST_HOUSEHOLD}, {columns} FROM {table}_old")
                conn.execute(f"DROP TABLE {table}_old")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _update_game_tables(conn):
    """The game as first shipped had one vote of two calls and no reward results: carry that over."""
    manual = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'manual_results'").fetchone()
    if manual and "'winner'" not in manual["sql"]:  # the Sole Survivor can be typed in too
        kept = conn.execute("SELECT * FROM manual_results").fetchall()
        conn.execute("DROP TABLE manual_results")
        conn.executescript(HOUSEHOLDS)
        conn.executemany("INSERT INTO manual_results VALUES (?, ?, ?, ?, ?, ?)", [tuple(r) for r in kept])
    # Steps beyond the first four (more challenges, fire-making, the final) are allowed.
    voted = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'votes'").fetchone()
    if voted and "step IN" in voted["sql"]:
        conn.execute("ALTER TABLE votes RENAME TO votes_old")
        conn.executescript(HOUSEHOLDS)
        conn.execute("INSERT INTO votes SELECT * FROM votes_old")
        conn.execute("DROP TABLE votes_old")
    # The second Tribal Council switch became an added step; the steps added so far are listed in `extra`.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(game_episodes)")}
    if "extra" not in columns:
        conn.execute("ALTER TABLE game_episodes ADD COLUMN extra TEXT NOT NULL DEFAULT ''")
        if "second_vote" in columns:
            conn.execute("UPDATE game_episodes SET extra = 'tribal2' WHERE second_vote = 1")
    # The Reward Challenge became the first step of every episode: an episode played without one stays without.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(game_episodes)")}
    if "no_reward" not in columns:
        conn.execute("ALTER TABLE game_episodes ADD COLUMN no_reward INTEGER NOT NULL DEFAULT 0")
        if "reward" in columns:
            conn.execute("UPDATE game_episodes SET no_reward = 1 WHERE reward = 0")
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'picks'").fetchone():
        conn.execute("INSERT OR IGNORE INTO votes SELECT viewer_id, season_number, episode, 'immunity', tribe_key, "
                     "immunity_id, updated_at FROM picks")
        conn.execute("INSERT OR IGNORE INTO votes SELECT viewer_id, season_number, episode, 'tribal', NULL, "
                     "exit_id, updated_at FROM picks")
        # The Tribal Council vote must sit on a step that is open
        conn.execute("INSERT OR IGNORE INTO game_episodes (household_id, season_number, episode, no_reward, opened) "
                     "SELECT DISTINCT v.household_id, p.season_number, p.episode, 1, 'immunity,tribal' "
                     "FROM picks p JOIN viewers v ON v.id = p.viewer_id")
        conn.execute("DROP TABLE picks")
    conn.commit()


def init(conn):
    conn.executescript(SCHEMA + HOUSEHOLDS)
    _update_game_tables(conn)
    conn.execute("INSERT OR IGNORE INTO households (id, created_at) VALUES (?, ?)", (FIRST_HOUSEHOLD, now_iso()))
    conn.commit()
    # An older database may have watched seasons but no position table yet.
    conn.execute(EPISODE_POSITION)
    if _without_household(conn):
        _move_to_households(conn)
    conn.execute(WATCH_STATUS)
    for table, column, definition in NEW_COLUMNS:
        if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()


def ensure_watch_status(conn, season_number, household=FIRST_HOUSEHOLD):
    conn.execute(
        "INSERT OR IGNORE INTO watch_status (household_id, season_number, status, updated_at) "
        "VALUES (?, ?, 'unwatched', ?)", (household, season_number, now_iso()),
    )
    conn.commit()


def set_status(conn, season_number, status, household=FIRST_HOUSEHOLD):
    if status not in STATUSES:
        raise ValueError(f"invalid status: {status}")
    ensure_watch_status(conn, season_number, household)
    conn.execute(
        "UPDATE watch_status SET status=?, updated_at=? WHERE household_id=? AND season_number=?",
        (status, now_iso(), household, season_number),
    )
    if status == "in_progress":
        conn.execute(
            "INSERT OR IGNORE INTO episode_position (household_id, season_number, episode, updated_at) "
            "VALUES (?, ?, 1, ?)", (household, season_number, now_iso()),
        )
    else:
        conn.execute("DELETE FROM episode_position WHERE household_id = ? AND season_number = ?",
                     (household, season_number))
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
