"""The record book: ranking, and which seasons it may count."""
import pytest

from survivor_tracker import db, records, spoiler

PEOPLE = ["Ann Alpha", "Ben Beta", "Cy Gamma", "Dee Delta"]


@pytest.fixture
def book(conn):
    """Three seasons. 1: watched. 2: being watched. 3: not watched. Ann and Ben play in all three.

    Season 1: Ann wins two immunities (episode 2, 3) and gets 3 votes in episode 4 but stays; Cy takes 4 votes in
    episode 5 and goes home. Ann won the season. Season 2: Ann wins 5 immunities. Season 3: Ben wins 9.
    """
    ids = {}
    for number, status in ((1, "watched"), (2, "in_progress"), (3, "unwatched")):
        conn.execute("INSERT INTO seasons (number, title) VALUES (?, ?)", (number, f"Season {number} title"))
        db.ensure_watch_status(conn, number)
        db.set_status(conn, number, status)
        conn.execute("INSERT INTO episode_data_status (season_number, state, tallied) VALUES (?, 'ready', 1)", (number,))
    for name in PEOPLE:
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
    people = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM people")}
    for number, cast in ((1, PEOPLE), (2, ["Ann Alpha", "Ben Beta"]), (3, ["Ann Alpha", "Ben Beta"])):
        for name in cast:
            cur = conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (?, ?, 30)",
                               (number, people[name]))
            ids[number, name] = cur.lastrowid

    def tally(number, name, episode, imm=0, rew=0, votes=0, right=0, counted=0):
        conn.execute("INSERT INTO player_tallies (season_number, episode, appearance_id, immunity_wins, reward_wins, "
                     "votes_against, right_votes, counted_votes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (number, episode, ids[number, name], imm, rew, votes, right, counted))

    tally(1, "Ann Alpha", 2, imm=1)
    tally(1, "Ann Alpha", 3, imm=1, rew=1)
    tally(1, "Ann Alpha", 4, votes=3, right=2, counted=2)
    tally(1, "Cy Gamma", 5, votes=4, right=1, counted=3)
    tally(1, "Ben Beta", 4, right=2, counted=2)
    tally(2, "Ann Alpha", 2, imm=5)
    tally(3, "Ben Beta", 2, imm=9)
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 5, 'out')", (ids[1, "Cy Gamma"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 1)", (ids[1, "Ann Alpha"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 3)", (ids[1, "Cy Gamma"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 2)", (ids[3, "Ben Beta"],))
    conn.commit()
    return conn


def record(data, id_):
    return next(r for r in records.build(data)["records"] if r["id"] == id_)


def names(rec):
    return [(e["name"], e["value"]) for e in rec["entries"]]


def test_with_spoilers_on_only_watched_seasons_count(book):
    data = spoiler.record_data(book, 1)
    assert [s["number"] for s in data["seasons"]] == [1] and data["total_seasons"] == 3 and data["revealed"] is False
    assert names(record(data, "immunity-career")) == [("Ann Alpha", 2)]  # not the 5 in the season being watched
    assert names(record(data, "immunity-season")) == [("Ann Alpha", 2)]


def test_with_spoilers_off_every_season_counts(book):
    data = spoiler.record_data(book, 1, reveal=True)
    assert [s["number"] for s in data["seasons"]] == [1, 2, 3] and data["revealed"] is True
    assert names(record(data, "immunity-career")) == [("Ben Beta", 9), ("Ann Alpha", 7)]
    assert names(record(data, "immunity-season")) == [("Ben Beta", 9), ("Ann Alpha", 5), ("Ann Alpha", 2)]


def test_nothing_is_told_about_a_season_that_is_not_counted(book):
    blob = str(spoiler.record_data(book, 1))
    assert "Season 2 title" not in blob and "Season 3 title" not in blob
    assert 9 not in [p["immunity"] for p in spoiler.record_data(book, 1)["players"]]


def test_no_watched_seasons_means_an_empty_book(conn):
    data = spoiler.record_data(conn, 1)
    assert data["seasons"] == [] and all(r["entries"] == [] for r in records.build(data)["records"])


def test_other_households_have_their_own_watched_list(book):
    book.execute("INSERT INTO households (id, created_at) VALUES (2, 'now')")
    book.commit()
    assert spoiler.record_data(book, 2)["seasons"] == []


def test_a_season_played_by_a_returnee_counts_once_per_season_watched(book):
    data = spoiler.record_data(book, 1, reveal=True)
    most = names(record(data, "seasons-most"))
    assert ("Ann Alpha", 3) in most and ("Ben Beta", 3) in most
    assert names(record(spoiler.record_data(book, 1), "seasons-most")) == []  # one season is not a record


def test_votes_in_one_episode_say_whether_the_person_went_home(book):
    rec = record(spoiler.record_data(book, 1), "votes-episode")
    top = rec["entries"][0]
    assert (top["name"], top["value"]) == ("Cy Gamma", 4) and top["detail"].endswith("went home")
    assert rec["entries"][1]["detail"].endswith("stayed")
    assert names(record(spoiler.record_data(book, 1), "votes-survived")) == [("Ann Alpha", 3)]


def test_winners_who_took_the_most_votes_are_those_who_won(book):
    assert names(record(spoiler.record_data(book, 1), "winners-votes")) == [("Ann Alpha", 3)]


def test_accuracy_needs_enough_counted_votes(book):
    assert record(spoiler.record_data(book, 1), "accuracy-best")["entries"] == []  # nobody has 15 yet


def row(name, season=1, **extra):
    return {"person_key": name.lower(), "name": name, "image": None, "season": season, "finish": None,
            "immunity": 0, "reward": 0, "votes": 0, "right": 0, "counted": 0, **extra}


def test_ties_share_a_rank_and_the_list_is_cut(book):
    players = [row(f"P{i:02d}", immunity=5) for i in range(70)] + [row("Solo", immunity=6)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    entries = record(data, "immunity-season")["entries"]
    assert entries[0]["name"] == "Solo" and entries[0]["rank"] == 1
    assert {e["rank"] for e in entries[1:]} == {2}  # everyone tied on 5 shares second place
    assert len(entries) == records.LIMIT


def test_accuracy_ranks_best_and_worst_from_the_same_numbers():
    players = [row("Hi", right=18, counted=20), row("Lo", right=5, counted=20), row("Few", right=3, counted=3)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    assert [e["name"] for e in record(data, "accuracy-best")["entries"]] == ["Hi", "Lo"]
    assert [e["name"] for e in record(data, "accuracy-worst")["entries"]] == ["Lo", "Hi"]
    assert record(data, "accuracy-best")["entries"][0]["label"] == "90%"


def test_a_clean_season_of_votes_means_every_counted_vote_was_right():
    players = [row("Clean", right=6, counted=6), row("Mixed", right=5, counted=6), row("Short", right=2, counted=2)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    assert [(e["name"], e["value"]) for e in record(data, "no-wrong-votes")["entries"]] == [("Clean", 6)]


def test_every_entry_says_which_season_a_tap_on_the_name_opens(book):
    data = spoiler.record_data(book, 1, reveal=True)
    career = record(data, "immunity-career")["entries"]
    assert career[0]["bio_season"] == {"number": 3, "title": "Season 3 title"}  # their latest season
    one_season = record(data, "immunity-season")["entries"][0]
    assert one_season["bio_season"]["number"] == one_season["season"]
