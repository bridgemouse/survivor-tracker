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
    data = spoiler.whos_who(conn, 1, 1)
    assert [m["name"] for m in data["out"]] == ["Dee Delta", "Ben Beta", "Cy Gamma"]
    assert {t["name"]: [m["name"] for m in t["members"]] for t in data["tribes"]} == {"Tala": ["Ann Alpha"]}
    at(conn, 4)
    data = spoiler.whos_who(conn, 1, 1)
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


def win(cid, episode, tribe="", status="Original", **flags):
    row = {"castaway_id": cid, "episode": episode, "tribe": tribe, "tribe_status": status, "season": 1, "version": "US"}
    for name in ("tribal_immunity", "tribal_reward", "team_immunity", "team_reward",
                 "individual_immunity", "individual_reward"):
        row[f"won_{name}"] = int(flags.get(name, 0))
    return row


def wins(conn):
    return [tuple(r) for r in conn.execute(
        "SELECT episode, prize, tribe_key, appearance_id FROM challenge_wins ORDER BY 1, 2, 3, 4")]


def test_the_challenge_file_is_downloaded_with_the_others():
    assert "challenge_results" in episodes.FILES


def test_a_tribal_win_is_stored_once_for_the_tribe(seeded):
    conn, _ = seeded
    data = {**DATA, "challenge_results": [
        win("C1", 1, "Tala", tribal_immunity=1, tribal_reward=1), win("C2", 1, "Moku"),
        win("C3", 2, "Moku", tribal_immunity=1), win("C4", 2, "Moku", tribal_immunity=1),
    ]}
    episodes.import_season(conn, 1, data)
    assert wins(conn) == [(1, "immunity", "a", None), (1, "reward", "a", None), (2, "immunity", "b", None)]


def test_individual_and_team_wins_are_stored_per_player(seeded):
    conn, ids = seeded
    data = {**DATA, "challenge_results": [
        win("C1", 3, "Rakau", "Merged", individual_immunity=1),
        win("C2", 3, "Rakau", "Merged", team_reward=1), win("C3", 3, "Rakau", "Merged", team_reward=1),
    ]}
    episodes.import_season(conn, 1, data)
    assert wins(conn) == sorted([
        (3, "immunity", None, ids["Ann Alpha"]), (3, "reward", None, ids["Ben Beta"]),
        (3, "reward", None, ids["Cy Gamma"]),
    ], key=lambda r: (r[0], r[1], r[3]))


def test_duels_off_the_tribes_are_not_wins(seeded):
    conn, _ = seeded
    data = {**DATA, "challenge_results": [
        win("C3", 3, "Moku", "Redemption Island", individual_immunity=1),
        win("C4", 3, "Moku", "Edge of Extinction", tribal_reward=1),
    ]}
    episodes.import_season(conn, 1, data)
    assert wins(conn) == []


def test_importing_wins_twice_gives_the_same_rows(seeded):
    conn, _ = seeded
    data = {**DATA, "challenge_results": [win("C1", 1, "Tala", tribal_immunity=1),
                                          win("C1", 2, "Tala", individual_reward=1)]}
    episodes.import_season(conn, 1, data)
    first = wins(conn)
    episodes.import_season(conn, 1, data)
    assert wins(conn) == first and len(first) == 2


def ballot(cid, target, gone, episode=1):
    return {"castaway_id": cid, "vote_id": target, "voted_out_id": gone, "episode": episode, "sog_id": 1,
            "tribe": "Tala", "vote_order": 1, "season": 1, "version": "US"}


def tally_rows(conn):
    return [tuple(r) for r in conn.execute(
        "SELECT episode, appearance_id, immunity_wins, reward_wins, votes_against, right_votes, counted_votes "
        "FROM player_tallies ORDER BY 1, 2")]


def test_the_vote_file_is_downloaded_too():
    assert "vote_history" in episodes.FILES


def test_tallies_are_stored_against_the_matched_players(seeded):
    conn, ids = seeded
    data = {**DATA,
            "challenge_results": [win("C1", 2, "Tala", "Merged", individual_immunity=1)],
            "vote_history": [ballot("C1", "C2", "C2", 2), ballot("C3", "C2", "C2", 2), ballot("ZZ", "C1", "C2", 2)]}
    episodes.import_season(conn, 1, data)
    assert tally_rows(conn) == [
        (2, ids["Ann Alpha"], 1, 0, 1, 1, 1),
        (2, ids["Ben Beta"], 0, 0, 2, 0, 0),
        (2, ids["Cy Gamma"], 0, 0, 0, 1, 1),
    ]
    episodes.import_season(conn, 1, data)
    assert len(tally_rows(conn)) == 3


def test_an_import_records_that_it_tallied_even_with_nothing_to_count(seeded):
    conn, _ = seeded
    flag = lambda: conn.execute("SELECT tallied FROM episode_data_status WHERE season_number = 1").fetchone()["tallied"]
    episodes.import_season(conn, 1, DATA)  # no vote file in this data
    assert flag() == 0
    episodes.import_season(conn, 1, {**DATA, "vote_history": []})
    assert flag() == 1


def complete_flag(conn):
    return conn.execute("SELECT complete FROM episode_data_status WHERE season_number = 1").fetchone()["complete"]


def test_a_season_is_complete_only_once_the_data_names_a_winner(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, DATA)
    assert complete_flag(conn) == 0
    won = {**DATA, "castaways": [{**DATA["castaways"][0], "result": "Sole Survivor"}, *DATA["castaways"][1:]]}
    episodes.import_season(conn, 1, won)
    assert complete_flag(conn) == 1


def outs(conn, appearance_id):
    return [r["episode"] for r in conn.execute(
        "SELECT episode FROM roster_events WHERE appearance_id = ? AND kind = 'out' ORDER BY episode",
        (appearance_id,))]


def test_the_latest_exit_is_taken_from_the_castaways_file_when_the_data_stops_there(seeded):
    conn, ids = seeded
    # Ben's exit is in the newest episode (4); there are no rows for episode 5 yet.
    castaways = [cast("C1", "Ann", "Ann Alpha", 30),
                 {**cast("C2", "Ben", "Benjamin Beta", 31), "result": "4th voted out", "episode": 4},
                 {**cast("C3", "Cy", "Cy Gamma", 32), "result": "", "episode": None}, cast("C4", "Dee", "Dee Delta", 33)]
    boots = [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C4") for e in (1, 2, 3, 4)]
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": boots, "tribe_mapping": []})
    assert outs(conn, ids["Ben Beta"]) == [4]
    assert outs(conn, ids["Cy Gamma"]) == [] and outs(conn, ids["Ann Alpha"]) == []


def test_a_winner_or_runner_up_is_never_marked_out(seeded):
    conn, ids = seeded
    castaways = [{**cast("C1", "Ann", "Ann Alpha", 30), "result": "Sole Survivor", "episode": 4},
                 {**cast("C2", "Ben", "Benjamin Beta", 31), "result": "Runner-up", "episode": 4},
                 cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33)]
    boots = [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C4") for e in (1, 2, 3, 4)]
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": boots, "tribe_mapping": []})
    assert outs(conn, ids["Ann Alpha"]) == [] and outs(conn, ids["Ben Beta"]) == []


def last_episode(conn):
    return conn.execute("SELECT MAX(number) AS n FROM episodes WHERE season_number = 1").fetchone()["n"]


def test_an_open_season_ends_where_its_results_do(seeded):
    conn, _ = seeded
    short = [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C4") for e in (1, 2, 3)]
    episodes.import_season(conn, 1, {**DATA, "boot_mapping": short, "tribe_mapping": []})  # episode 4 is only listed
    assert last_episode(conn) == 3
    full = [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C4") for e in (1, 2, 3, 4)]
    results = [win("C1", e, "Tala", tribal_immunity=1) for e in (1, 2)]
    episodes.import_season(conn, 1, {**DATA, "boot_mapping": full, "tribe_mapping": [], "challenge_results": results})
    assert last_episode(conn) == 2  # rows for who remains run ahead of the challenge and vote results


def test_a_finished_season_keeps_every_listed_episode(seeded):
    conn, _ = seeded
    castaways = [{**DATA["castaways"][0], "result": "Sole Survivor"}, *DATA["castaways"][1:]]
    short = [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C4") for e in (1, 2, 3)]
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": short, "tribe_mapping": []})
    assert last_episode(conn) == 4


def finale_data():
    """A finished season of three episodes. Dee is voted out in 2. In the finale (3) Eli goes, then Cy; Ben is the
    runner-up and Ann the Sole Survivor."""
    def row(cid, short, full, age, result, order, episode):
        return {**cast(cid, short, full, age), "result": result, "order": order, "episode": episode}
    return {
        "castaways": [
            {**row("C1", "Ann", "Ann Alpha", 30, "Sole Survivor", 5, 3), "finalist": True},
            {**row("C2", "Ben", "Ben Beta", 31, "Runner-up", 4, 3), "finalist": True},
            row("C3", "Cy", "Cy Gamma", 32, "3rd voted out", 3, 3), row("C4", "Dee", "Dee Delta", 33, "1st voted out", 1, 2),
            row("C5", "Eli", "Eli Eps", 34, "2nd voted out", 2, 3),
        ],
        "episodes": [{"season": 1, "episode": e, "version": "US"} for e in (1, 2, 3)],
        "boot_mapping": (
            [boot(c, e, "In the game") for c in ("C1", "C2", "C3", "C5") for e in (1, 2, 3)]
            + [boot("C4", e, "In the game") for e in (1, 2)]
        ),
        "tribe_mapping": [], "challenge_results": [], "vote_history": [],
    }


def test_those_voted_out_in_the_finale_are_out_and_only_the_finalists_are_not(seeded):
    conn, ids = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Eli Eps', 'Eli Eps')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Eli Eps'").fetchone()["id"]
    ids["Eli Eps"] = conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 34)", (pid,)).lastrowid
    conn.commit()
    assert episodes.import_season(conn, 1, finale_data()) == "ready"
    assert events(conn, "roster_events", ids["Dee Delta"]) == [(2, "out")]
    assert events(conn, "roster_events", ids["Cy Gamma"]) == [(3, "out")]  # voted out in the last episode
    assert events(conn, "roster_events", ids["Eli Eps"]) == [(3, "out")]
    assert events(conn, "roster_events", ids["Ann Alpha"]) == []  # the finalists never leave
    assert events(conn, "roster_events", ids["Ben Beta"]) == []
    assert conn.execute("SELECT complete FROM episode_data_status").fetchone()["complete"] == 1


def test_two_exits_in_one_episode_are_stored_in_the_order_they_left(seeded):
    conn, ids = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Eli Eps', 'Eli Eps')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Eli Eps'").fetchone()["id"]
    conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 34)", (pid,))
    conn.commit()
    episodes.import_season(conn, 1, finale_data())
    left = [r["name"] for r in conn.execute(
        "SELECT p.name FROM roster_events re JOIN appearances a ON a.id = re.appearance_id JOIN people p ON p.id = a.person_id "
        "WHERE re.episode = 3 ORDER BY re.rowid")]
    assert left == ["Eli Eps", "Cy Gamma"]  # not alphabetical, and not the order the players were added


def test_a_finale_exit_that_was_not_a_vote_still_counts_as_out(seeded):
    conn, ids = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Eli Eps', 'Eli Eps')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Eli Eps'").fetchone()["id"]
    ids["Eli Eps"] = conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 34)", (pid,)).lastrowid
    conn.commit()
    data = finale_data()
    for r in data["castaways"]:
        if r["castaway_id"] == "C3":
            r["result"] = "Lost the fire-making challenge"  # not a vote, not a quit
    episodes.import_season(conn, 1, data)
    assert events(conn, "roster_events", ids["Cy Gamma"]) == [(3, "out")]
    assert events(conn, "roster_events", ids["Ben Beta"]) == []


def test_without_finalists_in_the_data_nobody_is_marked_out_of_the_last_episode(seeded):
    conn, ids = seeded
    data = finale_data()
    for r in data["castaways"]:
        r.pop("finalist", None)
    episodes.import_season(conn, 1, data)
    assert events(conn, "roster_events", ids["Ben Beta"]) == [] and events(conn, "roster_events", ids["Ann Alpha"]) == []


def test_the_jury_votes_are_stored_for_the_matched_players_and_replaced_on_a_second_import(seeded):
    conn, ids = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Eli Eps', 'Eli Eps')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Eli Eps'").fetchone()["id"]
    ids["Eli Eps"] = conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 34)", (pid,)).lastrowid
    conn.commit()

    def vote(juror, finalist, value):
        return {"season": 1, "version": "US", "castaway_id": juror, "finalist_id": finalist, "vote": value}

    data = finale_data()
    data["jury_votes"] = [vote("C3", "C1", 1), vote("C3", "C2", 0), vote("C5", "C1", 0), vote("C5", "C2", 1),
                          vote("C9", "C1", 1)]  # a juror the cast does not have is left out
    episodes.import_season(conn, 1, data)
    rows = {(r["juror_id"], r["finalist_id"]): r["vote"] for r in conn.execute("SELECT * FROM jury_votes")}
    assert rows == {(ids["Cy Gamma"], ids["Ann Alpha"]): 1, (ids["Cy Gamma"], ids["Ben Beta"]): 0,
                    (ids["Eli Eps"], ids["Ann Alpha"]): 0, (ids["Eli Eps"], ids["Ben Beta"]): 1}
    data["jury_votes"] = [vote("C3", "C1", 0)]
    episodes.import_season(conn, 1, data)
    assert conn.execute("SELECT COUNT(*) FROM jury_votes").fetchone()[0] == 1


def test_a_season_without_a_jury_file_keeps_working(seeded):
    conn, _ = seeded
    assert episodes.import_season(conn, 1, finale_data()) == "ready"
    assert conn.execute("SELECT COUNT(*) FROM jury_votes").fetchone()[0] == 0


def test_the_jury_file_is_downloaded_with_the_others():
    assert "jury_votes" in episodes.FILES


def test_season_numbers_ratings_and_confessionals_are_stored(seeded):
    conn, ids = seeded
    data = finale_data()
    data["season_summary"] = [{"season": 1, "version": "US", "n_cast": 4, "n_tribes": 2, "n_finalists": 2, "n_jury": 2,
                               "viewers_premiere": 5_000_000, "viewers_finale": 6_000_000, "viewers_mean": 5_500_000.5}]
    data["viewers"] = [{"season": 1, "version": "US", "episode": 1, "viewers": 5_000_000, "imdb_rating": 8.1, "n_ratings": 120},
                       {"season": 1, "version": "US", "episode": 2, "viewers": None, "imdb_rating": None, "n_ratings": None}]
    data["confessionals"] = [{"season": 1, "version": "US", "episode": 1, "castaway_id": "C1", "confessional_count": 3},
                             {"season": 1, "version": "US", "episode": 1, "castaway_id": "C1", "confessional_count": 2},
                             {"season": 1, "version": "US", "episode": 2, "castaway_id": "C2", "confessional_count": 4},
                             {"season": 1, "version": "US", "episode": 2, "castaway_id": "C9", "confessional_count": 9}]  # not in the cast
    episodes.import_season(conn, 1, data)
    stats = dict(conn.execute("SELECT * FROM season_stats").fetchone())
    assert (stats["n_cast"], stats["n_jury"], stats["viewers_mean"]) == (4, 2, 5_500_000.5)
    assert [tuple(r) for r in conn.execute("SELECT episode, viewers, rating, n_ratings FROM episode_ratings ORDER BY episode")] == [
        (1, 5_000_000, 8.1, 120), (2, None, None, None)]
    assert {(r["episode"], r["appearance_id"]): r["count"] for r in conn.execute("SELECT * FROM confessionals")} == {
        (1, ids["Ann Alpha"]): 5, (2, ids["Ben Beta"]): 4}  # two rows in one episode add up; an unknown player is skipped
    episodes.import_season(conn, 1, data)
    assert conn.execute("SELECT COUNT(*) FROM confessionals").fetchone()[0] == 2  # importing again replaces


def test_the_season_files_are_downloaded_with_the_others():
    assert {"season_summary", "viewers", "confessionals"} <= set(episodes.FILES)


def test_every_vote_of_a_council_is_stored_with_its_round_and_who_left(seeded):
    conn, ids = seeded
    revote = {**ballot("C2", "C1", "C1", 2), "vote_order": 2, "tie": True, "sog_id": 7}
    data = {**DATA, "vote_history": [
        ballot("C1", "C2", "C2", 2), ballot("C3", "C2", "C2", 2),
        {**ballot("C4", None, "C2", 2), "vote_id": None},  # there, but nobody to vote for
        ballot("ZZ", "C1", "C2", 2),                       # not in the cast: left out
        revote]}
    episodes.import_season(conn, 1, data)
    rows = [tuple(r) for r in conn.execute(
        "SELECT episode, council, round, voter_id, target_id, left_id, tie FROM tribal_votes ORDER BY council, voter_id")]
    assert rows == [
        (2, 1, 1, ids["Ann Alpha"], ids["Ben Beta"], ids["Ben Beta"], 0),
        (2, 1, 1, ids["Cy Gamma"], ids["Ben Beta"], ids["Ben Beta"], 0),
        (2, 1, 1, ids["Dee Delta"], None, ids["Ben Beta"], 0),
        (2, 7, 2, ids["Ben Beta"], ids["Ann Alpha"], ids["Ann Alpha"], 1),
    ]
    episodes.import_season(conn, 1, data)
    assert conn.execute("SELECT COUNT(*) FROM tribal_votes").fetchone()[0] == 4  # importing again replaces them


def test_a_season_without_votes_stores_no_council(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, finale_data())
    assert conn.execute("SELECT COUNT(*) FROM tribal_votes").fetchone()[0] == 0


def test_advantages_are_stored_with_what_happened_to_each(seeded):
    conn, ids = seeded
    data = finale_data()
    data["advantage_details"] = [{"season": 1, "version": "US", "advantage_id": 1, "advantage_type": "Hidden Immunity Idol"},
                                 {"season": 1, "version": "US", "advantage_id": 2, "advantage_type": "Extra Vote"}]

    def event(adv, cid, name, episode, **more):
        return {"season": 1, "version": "US", "advantage_id": adv, "castaway_id": cid, "event": name, "episode": episode,
                "sequence_id": 1, **more}

    data["advantage_movement"] = [
        event(1, "C1", "Found", 1), event(1, "C1", "Played", 2, played_for_id="C2", success="Yes", votes_nullified=3),
        event(2, "C3", "Voted out with advantage", 3), event(1, "C9", "Found", 1)]  # C9 is not in the cast
    episodes.import_season(conn, 1, data)
    assert [tuple(r) for r in conn.execute("SELECT advantage_id, kind FROM advantages ORDER BY 1")] == [
        (1, "Hidden Immunity Idol"), (2, "Extra Vote")]
    rows = [tuple(r) for r in conn.execute(
        "SELECT advantage_id, appearance_id, event, episode, played_for_id, success, votes_nullified FROM advantage_events "
        "ORDER BY episode, advantage_id")]
    assert rows == [
        (1, ids["Ann Alpha"], "Found", 1, None, None, None),
        (1, ids["Ann Alpha"], "Played", 2, ids["Ben Beta"], 1, 3),
        (2, ids["Cy Gamma"], "Voted out with advantage", 3, None, None, None)]
    episodes.import_season(conn, 1, data)
    assert conn.execute("SELECT COUNT(*) FROM advantage_events").fetchone()[0] == 3  # importing again replaces them


def test_the_advantage_files_are_downloaded_with_the_others():
    assert {"advantage_details", "advantage_movement"} <= set(episodes.FILES)


def test_an_episode_the_file_has_no_who_remains_rows_for_does_not_empty_the_game(seeded):
    conn, ids = seeded
    # The file has no rows at all for episode 3; everyone who is in at 2 and at 4 was in at 3 as well.
    castaways = [cast("C1", "Ann", "Ann Alpha", 30),
                 {**cast("C2", "Ben", "Benjamin Beta", 31), "result": "3rd voted out", "episode": 3},
                 cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33)]
    boots = ([boot(c, e, "In the game") for c in ("C1", "C3", "C4") for e in (1, 2, 4)]
             + [boot("C2", e, "In the game") for e in (1, 2)])
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": boots, "tribe_mapping": []})
    for name in ("Ann Alpha", "Cy Gamma", "Dee Delta"):
        assert events(conn, "roster_events", ids[name]) == []  # no exit and no return
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(3, "out")]  # left in the episode with no rows


def test_someone_gone_after_an_episode_with_no_rows_and_no_exit_episode_is_out_before_it(seeded):
    conn, ids = seeded
    boots = ([boot(c, e, "In the game") for c in ("C1", "C3", "C4") for e in (1, 2, 4)]
             + [boot("C2", e, "In the game") for e in (1, 2)])
    castaways = [cast("C1", "Ann", "Ann Alpha", 30), cast("C2", "Ben", "Benjamin Beta", 31),
                 cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33)]
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": boots, "tribe_mapping": []})
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]
    assert events(conn, "roster_events", ids["Ann Alpha"]) == []


def test_a_return_across_an_episode_with_no_rows_is_still_a_return(seeded):
    conn, ids = seeded
    # Cy is out at episode 2, and back at 4; episode 3 has no rows: Cy was out for 3 too, as the file's last row said
    castaways = [cast("C1", "Ann", "Ann Alpha", 30), cast("C2", "Ben", "Benjamin Beta", 31),
                 cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33)]
    boots = ([boot(c, e, "In the game") for c in ("C1", "C2", "C4") for e in (1, 2, 4)]
             + [boot("C3", 1, "In the game"), boot("C3", 4, "Returned")])
    episodes.import_season(conn, 1, {**DATA, "castaways": castaways, "boot_mapping": boots, "tribe_mapping": []})
    assert events(conn, "roster_events", ids["Cy Gamma"]) == [(1, "out"), (4, "back")]
