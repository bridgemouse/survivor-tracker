"""An invented in-progress season with episode events, for the who's who tests.

Six episodes. Tribes: Tala (a) and Moku (b).
  Ann, Ben start on Tala; Cy, Dee, Eli start on Moku.
  Ben leaves in episode 2. Cy leaves in episode 3 and is back in episode 5.
  Eli changes to Tala in episode 4.
"""
from survivor_tracker import db

TRIBES = {"a": ("Tala", "#e07b39", "#ffffff"), "b": ("Moku", "#4ec0ce", "#10242a")}
CAST = [("Ann Alpha", "a"), ("Ben Beta", "a"), ("Cy Gamma", "b"), ("Dee Delta", "b"), ("Eli Eps", "b")]
EPISODES = 6
ROSTER = [("Ben Beta", 2, "out"), ("Cy Gamma", 3, "out"), ("Cy Gamma", 5, "back")]
TRIBE_CHANGES = [("Eli Eps", 4, "a")]


def make_season(conn, number=1, status="in_progress", data="ready", events=True):
    conn.execute("INSERT INTO seasons (number, title) VALUES (?, 'Coral')", (number,))
    db.ensure_watch_status(conn, number)
    for key, (name, color, text) in TRIBES.items():
        conn.execute("INSERT INTO tribes VALUES (?, ?, ?, ?, ?)", (number, key, name, color, text))
    ids = {}
    for name, start in CAST:
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        person = conn.execute("SELECT id FROM people WHERE wiki_title = ?", (name,)).fetchone()["id"]
        cur = conn.execute(
            "INSERT INTO appearances (season_number, person_id, age) VALUES (?, ?, 30)", (number, person))
        ids[name] = cur.lastrowid
        conn.execute("INSERT INTO starting_tribes VALUES (?, ?)", (cur.lastrowid, start))
    for episode in range(1, EPISODES + 1):
        conn.execute("INSERT INTO episodes VALUES (?, ?)", (number, episode))
    if events:
        for name, episode, kind in ROSTER:
            conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, ?)",
                         (ids[name], episode, kind))
        for name, episode, key in TRIBE_CHANGES:
            conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, ?, ?)",
                         (ids[name], episode, key))
    if data:
        conn.execute("INSERT INTO episode_data_status (season_number, state) VALUES (?, ?)", (number, data))
    db.set_status(conn, number, status)
    conn.commit()
    return ids


def at(conn, episode, number=1):
    conn.execute(
        "INSERT INTO episode_position (household_id, season_number, episode, updated_at) VALUES (1, ?, ?, 'now') "
        "ON CONFLICT(household_id, season_number) DO UPDATE SET episode = excluded.episode", (number, episode))
    conn.commit()
