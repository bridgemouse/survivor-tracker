"""Story entries on an invented six-episode season (Ann, Ben on Tala; Cy, Dee, Eli on Moku).

  Ben is voted out in 2. Cy leaves for a medical reason in 3 and is back in 5.
  Episode 3 swaps Ann and Dee. Eli moves to Tala in 4. Episode 5 is the merge into Rakau.
"""
import json

import pytest
from episode_helpers import at, make_season

from survivor_tracker import spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def out(conn, ids, name, episode, how):
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (?, ?, 'out', ?)",
                 (ids[name], episode, how))


def back(conn, ids, name, episode):
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, 'back')",
                 (ids[name], episode))


def move(conn, ids, name, episode, key, merged=0):
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                 (ids[name], episode, key, merged))


@pytest.fixture
def season(conn):
    ids = make_season(conn, events=False)
    conn.execute("INSERT INTO tribes VALUES (1, 'c', 'Rakau', '#c77dff', '#10242a')")
    out(conn, ids, "Ben Beta", 2, "voted")
    out(conn, ids, "Cy Gamma", 3, "medical")
    back(conn, ids, "Cy Gamma", 5)
    move(conn, ids, "Ann Alpha", 3, "b")
    move(conn, ids, "Dee Delta", 3, "a")
    move(conn, ids, "Eli Eps", 4, "a")
    for name in ("Ann Alpha", "Cy Gamma", "Dee Delta", "Eli Eps"):
        move(conn, ids, name, 5, "c", merged=1)
    conn.commit()
    return conn


def ids_of(conn):
    return {r["name"]: r["id"] for r in conn.execute(
        "SELECT a.id, p.name FROM appearances a JOIN people p ON p.id = a.person_id")}


def entries(conn):
    return {e["episode"]: e["items"] for e in spoiler.story(conn, 1, 1)["entries"]}


@pytest.mark.parametrize("position, shown", [(1, []), (2, []), (3, [2]), (4, [3, 2]), (6, [5, 4, 3, 2])])
def test_entries_stop_before_the_saved_episode(season, position, shown):
    at(season, position)
    assert [e["episode"] for e in spoiler.story(season, 1, 1)["entries"]] == shown


def test_each_kind_of_item(season):
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[5]] == ["merge", "return"]
    assert found[5][0]["tribe"]["name"] == "Rakau" and found[5][0]["count"] == 4
    assert found[5][1]["person"]["name"] == "Cy Gamma"
    assert [i["kind"] for i in found[4]] == ["move"]
    assert found[4][0]["person"]["name"] == "Eli Eps" and found[4][0]["tribe"]["name"] == "Tala"
    assert [i["kind"] for i in found[3]] == ["swap", "exit"]
    swap = found[3][0]["tribes"]
    assert [(t["name"], [m["name"] for m in t["members"]]) for t in swap] == [
        ("Moku", ["Ann Alpha"]), ("Tala", ["Dee Delta"])]
    assert found[3][1]["person"]["name"] == "Cy Gamma" and found[3][1]["how"] == "medical"
    assert [(i["kind"], i["person"]["name"], i["how"]) for i in found[2]] == [("exit", "Ben Beta", "voted")]


def test_only_the_first_merge_episode_is_the_merge(season):
    move(season, ids_of(season), "Ann Alpha", 4, "c", merged=1)
    season.commit()
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[4]] == ["merge", "move"]
    assert found[4][0]["count"] == 1
    assert [i["kind"] for i in found[5]] == ["swap", "return"]


def test_a_returning_player_is_not_also_listed_as_a_move(season):
    ids = ids_of(season)
    back(season, ids, "Ben Beta", 4)
    move(season, ids, "Ben Beta", 4, "a")
    season.commit()
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[4]] == ["move", "return"]
    assert found[4][0]["person"]["name"] == "Eli Eps"
    assert found[4][1]["person"]["name"] == "Ben Beta"


def test_someone_who_never_leaves_is_never_an_exit(season):
    at(season, 6)
    exits = [i["person"]["name"] for items in entries(season).values() for i in items if i["kind"] == "exit"]
    assert "Ann Alpha" not in exits


def test_nothing_from_the_saved_episode_or_later_is_sent(season):
    at(season, 4)
    text = json.dumps(spoiler.story(season, 1, 1))
    assert "Rakau" not in text  # the merge is in episode 5
    assert "Eli" not in text  # his move is in episode 4


def test_no_outcome_fields_are_sent(season):
    at(season, 6)
    text = json.dumps(spoiler.story(season, 1, 1)).lower()
    assert not any(word in text for word in FORBIDDEN)


def test_missing_or_incomplete_data_gives_no_entries(conn):
    make_season(conn, data="incomplete")
    assert spoiler.story(conn, 1, 1) == {"episode": 1, "data": "incomplete", "entries": []}


def test_no_episode_data_at_all_reads_as_missing(conn):
    make_season(conn, data=None)
    assert spoiler.story(conn, 1, 1) == {"episode": 1, "data": "missing", "entries": []}


def test_an_unknown_season_is_none(conn):
    assert spoiler.story(conn, 1, 9) is None


def test_a_season_not_in_progress_is_refused(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError) as refused:
        spoiler.story(conn, 1, 1)
    assert refused.value.code == "not_in_progress"


def tribal(conn, episode, prize, key):
    conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key) VALUES (1, ?, ?, ?)",
                 (episode, prize, key))


def solo(conn, episode, prize, appearance_id):
    conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, appearance_id) VALUES (1, ?, ?, ?)",
                 (episode, prize, appearance_id))


def challenges(items):
    return [(i["prize"], [t["name"] for t in i["tribes"]], [p["name"] for p in i["people"]])
            for i in items if i["kind"] == "challenge"]


def test_challenge_wins_come_before_who_left(season):
    tribal(season, 2, "reward", "b")
    tribal(season, 2, "immunity", "a")
    season.commit()
    at(season, 3)
    found = entries(season)[2]
    assert [i["kind"] for i in found] == ["challenge", "challenge", "exit"]
    assert challenges(found) == [("reward", ["Moku"], []), ("immunity", ["Tala"], [])]


def test_one_winner_of_both_prizes_is_one_item(season):
    tribal(season, 1, "reward", "a")
    tribal(season, 1, "immunity", "a")
    season.commit()
    at(season, 2)
    assert challenges(entries(season)[1]) == [("both", ["Tala"], [])]


def test_player_wins_list_the_players(season):
    ids = ids_of(season)
    solo(season, 4, "immunity", ids["Ann Alpha"])
    solo(season, 4, "reward", ids["Eli Eps"])
    solo(season, 4, "reward", ids["Dee Delta"])
    season.commit()
    at(season, 5)
    assert challenges(entries(season)[4]) == [
        ("reward", [], ["Dee Delta", "Eli Eps"]), ("immunity", [], ["Ann Alpha"])]


def test_wins_from_the_saved_episode_or_later_are_not_sent(season):
    tribal(season, 3, "immunity", "c")
    solo(season, 4, "immunity", ids_of(season)["Eli Eps"])
    season.commit()
    at(season, 3)
    text = json.dumps(spoiler.story(season, 1, 1))
    assert "Rakau" not in text and "Eli" not in text


def test_a_tribe_win_and_a_player_win_for_one_prize_are_both_listed(season):
    tribal(season, 2, "immunity", "a")
    solo(season, 2, "immunity", ids_of(season)["Cy Gamma"])
    season.commit()
    at(season, 3)
    assert challenges(entries(season)[2]) == [("immunity", ["Tala"], []), ("immunity", [], ["Cy Gamma"])]
