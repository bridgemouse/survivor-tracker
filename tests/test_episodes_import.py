import pytest
from episode_helpers import at

from survivor_tracker import db, episodes, spoiler


def cast(cid, short, full, age):
    return {"castaway_id": cid, "castaway": short, "full_name": full, "age": age, "season": 1, "version": "US"}


def boot(cid, episode, status):
    return {"castaway_id": cid, "episode": episode, "game_status": status, "season": 1, "version": "US"}


def tribe(cid, day, episode, name, status):
    return {"castaway_id": cid, "day": day, "episode": episode, "tribe": name, "tribe_status": status,
            "season": 1, "version": "US"}


DATA = {
    "castaways": [
        cast("C1", "Ann", "Ann Alpha", 30), cast("C2", "Ben", "Benjamin Beta", 31),
        cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33),
    ],
    "episodes": [{"season": 1, "episode": e, "version": "US"} for e in (1, 2, 3, 4)],
    "boot_mapping": (
        [boot("C1", e, "In the game") for e in (1, 2, 3, 4)]
        + [boot("C2", e, "In the game") for e in (1, 2)]
        + [boot("C3", 1, "In the game"), boot("C3", 2, "In the game"),
           boot("C3", 3, "Redemption Island"), boot("C3", 4, "Returned")]
        + [boot("C4", 1, "Never started")]
    ),
    "tribe_mapping": [
        tribe("C1", 1, 1, "Tala", "Original"), tribe("C1", 12, 3, "Rakau", "Merged"),
        tribe("C2", 1, 1, "Moku", "Original"), tribe("C2", 4, 2, "Moku", "Original"),
        tribe("C3", 1, 1, "Moku", "Original"), tribe("C3", 8, 3, "No Tribe", "Redemption Island"),
        tribe("C4", 1, 1, "None", "None"),
    ],
}


@pytest.fixture
def seeded(conn):
    conn.execute("INSERT INTO seasons (number, title) VALUES (1, 'Coral')")
    db.ensure_watch_status(conn, 1)
    conn.execute("INSERT INTO tribes VALUES (1, 'a', 'Tala', '#e07b39', '#ffffff')")
    conn.execute("INSERT INTO tribes VALUES (1, 'b', 'Moku', '#4ec0ce', '#10242a')")
    ids = {}
    for name, age in (("Ann Alpha", 30), ("Ben Beta", 31), ("Cy Gamma", 32), ("Dee Delta", 33)):
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        pid = conn.execute("SELECT id FROM people WHERE name = ?", (name,)).fetchone()["id"]
        ids[name] = conn.execute(
            "INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, ?)", (pid, age)).lastrowid
    conn.commit()
    return conn, ids


def events(conn, table, appearance_id):
    column = "kind" if table == "roster_events" else "tribe_key"
    return [tuple(r) for r in conn.execute(
        f"SELECT episode, {column} FROM {table} WHERE appearance_id = ? ORDER BY episode", (appearance_id,))]


def test_names_match_even_when_survivor_uses_a_longer_first_name(seeded):
    conn, ids = seeded
    apps = [{"id": i, "name": n, "age": 30} for n, i in ids.items()]
    matched, unmatched = episodes.match_cast(apps, DATA["castaways"])
    assert unmatched == 0
    assert matched[ids["Ben Beta"]] == "C2"


def test_two_people_with_the_same_name_are_told_apart_by_age():
    people = [cast("X1", "Sam", "Sam Roe", 25), cast("X2", "Sam", "Sam Roe", 41)]
    matched, unmatched = episodes.match_cast([{"id": 7, "name": "Sam Roe", "age": 41}], people)
    assert matched == {7: "X2"} and unmatched == 0


def test_someone_with_no_survivor_row_is_unmatched(seeded):
    matched, unmatched = episodes.match_cast([{"id": 1, "name": "Zed Zeta", "age": 20}], DATA["castaways"])
    assert matched == {} and unmatched == 1


def test_exits_and_returns_from_the_games_in_the_game_episodes(seeded):
    conn, ids = seeded
    assert episodes.import_season(conn, 1, DATA) == "ready"
    assert events(conn, "roster_events", ids["Ann Alpha"]) == []  # still playing in the last aired episode
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]
    assert events(conn, "roster_events", ids["Cy Gamma"]) == [(2, "out"), (4, "back")]
    assert events(conn, "roster_events", ids["Dee Delta"]) == [(1, "out")]  # never started


def test_roster_events_pure_function():
    assert episodes.roster_events([1, 2, 3], last_aired=3) == []
    assert episodes.roster_events([1, 2], last_aired=3) == [(2, "out")]
    assert episodes.roster_events([1, 2, 5, 6], last_aired=6) == [(2, "out"), (5, "back")]
    assert episodes.roster_events([1, 2, 5, 6], last_aired=8) == [(2, "out"), (5, "back"), (6, "out")]
    assert episodes.roster_events([], last_aired=3) == [(1, "out")]


def test_tribe_changes_are_recorded_on_the_first_episode_of_the_new_tribe(seeded):
    conn, ids = seeded
    episodes.import_season(conn, 1, DATA)
    assert events(conn, "tribe_events", ids["Ann Alpha"]) == [(0, "a"), (3, "sv-rakau")]
    assert events(conn, "tribe_events", ids["Ben Beta"]) == [(0, "b")]  # same tribe again is not a change
    assert events(conn, "tribe_events", ids["Cy Gamma"]) == [(0, "b")]  # Redemption Island is not a tribe
    assert events(conn, "tribe_events", ids["Dee Delta"]) == []


def test_a_tribe_the_wiki_scrape_lacked_is_added_with_a_palette_colour(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, DATA)
    row = conn.execute("SELECT name, color FROM tribes WHERE season_number = 1 AND key = 'sv-rakau'").fetchone()
    assert row["name"] == "Rakau" and row["color"] == episodes.NEW_TRIBE_COLORS[0]


def test_importing_twice_gives_the_same_rows(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, DATA)
    first = [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")]
    first_tribes = [tuple(r) for r in conn.execute("SELECT * FROM tribes ORDER BY 1, 2")]
    episodes.import_season(conn, 1, DATA)
    assert [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")] == first
    assert [tuple(r) for r in conn.execute("SELECT * FROM tribes ORDER BY 1, 2")] == first_tribes
    assert conn.execute("SELECT COUNT(*) c FROM episodes").fetchone()["c"] == 4


def test_a_season_survivor_does_not_have_is_left_alone(seeded):
    conn, _ = seeded
    assert episodes.import_season(conn, 1, {**DATA, "episodes": []}) is None
    assert conn.execute("SELECT COUNT(*) c FROM episode_data_status").fetchone()["c"] == 0


def test_an_unmatched_player_makes_the_season_incomplete(seeded):
    conn, _ = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Zed Zeta', 'Zed Zeta')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Zed Zeta'").fetchone()["id"]
    conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 20)", (pid,))
    conn.commit()
    assert episodes.import_season(conn, 1, DATA) == "incomplete"
    assert conn.execute("SELECT state FROM episode_data_status").fetchone()["state"] == "incomplete"


def test_import_all_counts_seasons_by_state(seeded):
    conn, _ = seeded
    assert episodes.import_all(conn, DATA) == {"ready": 1, "incomplete": 0}


def test_imported_events_drive_the_roster(seeded):
    conn, ids = seeded
    episodes.import_all(conn, DATA)
    db.set_status(conn, 1, "in_progress")
    at(conn, 3)
    data = spoiler.whos_who(conn, 1)
    assert [m["name"] for m in data["out"]] == ["Dee Delta", "Ben Beta", "Cy Gamma"]
    assert {t["name"]: [m["name"] for m in t["members"]] for t in data["tribes"]} == {"Tala": ["Ann Alpha"]}
    at(conn, 4)
    data = spoiler.whos_who(conn, 1)
    assert [m["name"] for m in data["out"]] == ["Dee Delta", "Ben Beta", "Cy Gamma"]
    assert [t["name"] for t in data["tribes"]] == ["Rakau"]


def test_the_refresh_step_reports_counts(seeded):
    from survivor_tracker import scrape
    conn, _ = seeded
    assert scrape.import_episode_data(conn, fetch=lambda: DATA) == {"ready": 1, "incomplete": 0}


def test_a_failed_download_is_reported_without_raising_and_keeps_earlier_data(seeded):
    import httpx
    from survivor_tracker import scrape
    conn, ids = seeded
    episodes.import_all(conn, DATA)

    def broken():
        raise httpx.ConnectError("boom", request=httpx.Request("GET", "https://example.test/x.json"))

    result = scrape.import_episode_data(conn, fetch=broken)
    assert result == {"error": "network error contacting episode data"}
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]


def test_a_failed_import_rolls_back_the_season(seeded):
    from survivor_tracker import scrape
    conn, ids = seeded
    episodes.import_all(conn, DATA)
    bad = {**DATA, "boot_mapping": [{"season": 1}]}  # no episode or status: the import raises midway
    result = scrape.import_episode_data(conn, fetch=lambda: bad)
    assert "error" in result
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]


def test_an_exact_match_wins_over_a_loose_one_whatever_the_order():
    people = [cast("X", "Sam", "Sam Rowe", 30)]
    apps = [{"id": 1, "name": "Sam Quinn", "age": 30}, {"id": 2, "name": "Sam Rowe", "age": 30}]
    matched, unmatched = episodes.match_cast(apps, people)
    assert matched == {2: "X"} and unmatched == 1


def test_a_first_name_alone_does_not_match_a_different_age():
    people = [cast("X", "Sam", "Sam Rowe", 41)]
    matched, unmatched = episodes.match_cast([{"id": 1, "name": "Sam Quinn", "age": 30}], people)
    assert matched == {} and unmatched == 1
    matched, unmatched = episodes.match_cast([{"id": 1, "name": "Sam Quinn", "age": None}], people)
    assert matched == {} and unmatched == 1


@pytest.mark.parametrize("text, how", [
    ("1st voted out", "voted"), ("12th voted out", "voted"), ("Quit", "quit"),
    ("Medically evacuated", "medical"), ("Removed from game", "other"), ("", None), (None, None),
])
def test_exit_how_reads_the_result_text(text, how):
    assert episodes.exit_how(text) == how


def test_how_is_stored_only_on_a_players_last_exit(seeded):
    conn, ids = seeded
    everyone = [boot(c, e, "In the game") for c in ("C1", "C3", "C4") for e in (1, 2, 3, 4)]
    data = {
        "castaways": [
            cast("C1", "Ann", "Ann Alpha", 30),
            {**cast("C2", "Ben", "Benjamin Beta", 31), "result": "5th voted out"},
            cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33),
        ],
        "episodes": DATA["episodes"],
        "boot_mapping": everyone + [boot("C2", 1, "In the game"), boot("C2", 2, "Redemption Island"),
                                    boot("C2", 3, "Returned")],
        "tribe_mapping": [],
    }
    assert episodes.import_season(conn, 1, data) == "ready"
    rows = [tuple(r) for r in conn.execute(
        "SELECT episode, kind, how FROM roster_events WHERE appearance_id = ? ORDER BY episode, kind",
        (ids["Ben Beta"],))]
    assert rows == [(1, "out", None), (3, "back", None), (3, "out", "voted")]


def test_only_merged_tribe_rows_set_the_merged_flag(seeded):
    conn, ids = seeded
    episodes.import_season(conn, 1, DATA)
    rows = [tuple(r) for r in conn.execute(
        "SELECT episode, merged FROM tribe_events WHERE appearance_id = ? ORDER BY episode", (ids["Ann Alpha"],))]
    assert rows == [(0, 0), (3, 1)]


def test_missing_result_text_leaves_how_empty_and_the_season_ready(seeded):
    conn, _ = seeded
    assert episodes.import_season(conn, 1, DATA) == "ready"
    assert conn.execute("SELECT COUNT(*) c FROM roster_events WHERE how IS NOT NULL").fetchone()["c"] == 0


def test_importing_twice_gives_the_same_how_and_merged_values(seeded):
    conn, _ = seeded
    data = {**DATA, "castaways": [{**r, "result": "2nd voted out"} for r in DATA["castaways"]]}

    def snapshot():
        return (
            [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")],
            [tuple(r) for r in conn.execute("SELECT * FROM tribe_events ORDER BY 1, 2")],
        )

    episodes.import_season(conn, 1, data)
    first = snapshot()
    episodes.import_season(conn, 1, data)
    assert snapshot() == first
    assert any(row[3] == "voted" for row in first[0])
