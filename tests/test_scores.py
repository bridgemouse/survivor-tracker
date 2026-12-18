"""Scoreboard totals on the invented six-episode season (Ben leaves in 2; Cy leaves in 3 and is back in 5)."""
import json

import pytest
from episode_helpers import at, make_season
from fastapi.testclient import TestClient

from conftest import OWNER

from survivor_tracker import api, db, spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def tally(conn, ids, name, episode, immunity=0, reward=0, against=0, right=0, counted=0):
    conn.execute(
        "INSERT INTO player_tallies (season_number, episode, appearance_id, immunity_wins, reward_wins, "
        "votes_against, right_votes, counted_votes) VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
        (episode, ids[name], immunity, reward, against, right, counted))


@pytest.fixture
def season(conn):
    ids = make_season(conn)
    tally(conn, ids, "Ann Alpha", 1, immunity=1, right=1, counted=1)
    tally(conn, ids, "Ann Alpha", 2, against=2, counted=1)
    tally(conn, ids, "Ann Alpha", 3, immunity=1, reward=1, right=1, counted=1)
    conn.commit()
    return conn


def board(conn):
    return {p["name"]: p for p in spoiler.scores(conn, 1, 1)["players"]}


def numbers(player):
    return tuple(player[k] for k in ("immunity", "reward", "votes_against", "right", "counted"))


def test_totals_stop_before_the_saved_episode(season):
    at(season, 3)
    assert numbers(board(season)["Ann Alpha"]) == (1, 0, 2, 1, 2)
    at(season, 4)
    assert numbers(board(season)["Ann Alpha"]) == (2, 1, 2, 2, 3)


def test_every_player_is_listed_by_name_with_zeros(season):
    at(season, 1)
    data = spoiler.scores(season, 1, 1)
    assert [p["name"] for p in data["players"]] == ["Ann Alpha", "Ben Beta", "Cy Gamma", "Dee Delta", "Eli Eps"]
    assert all(numbers(p) == (0, 0, 0, 0, 0) for p in data["players"])


@pytest.mark.parametrize("position, gone", [(1, {}), (3, {"Ben Beta": 2}), (4, {"Ben Beta": 2, "Cy Gamma": 3}),
                                            (6, {"Ben Beta": 2})])
def test_players_who_are_out_say_when(season, position, gone):
    at(season, position)
    assert {n: p["left_episode"] for n, p in board(season).items() if p["left_episode"]} == gone


def test_a_season_with_no_tally_rows_says_so(conn):
    make_season(conn)
    assert spoiler.scores(conn, 1, 1)["tallied"] is False


def test_rows_from_later_episodes_still_count_as_tallied(season):
    at(season, 1)
    assert spoiler.scores(season, 1, 1)["tallied"] is True


def test_an_import_that_found_nothing_to_count_is_still_tallied(conn):
    make_season(conn)
    conn.execute("UPDATE episode_data_status SET tallied = 1 WHERE season_number = 1")
    assert spoiler.scores(conn, 1, 1)["tallied"] is True


@pytest.mark.parametrize("state", ["incomplete", None])
def test_unusable_data_gives_no_players(conn, state):
    make_season(conn, data=state)
    assert spoiler.scores(conn, 1, 1) == {"episode": 1, "data": state or "missing", "tallied": False, "players": []}


def test_an_unknown_season_is_none(conn):
    assert spoiler.scores(conn, 1, 9) is None


def test_a_season_not_in_progress_is_refused(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError):
        spoiler.scores(conn, 1, 1)


def test_no_outcome_fields_are_sent(season):
    at(season, 6)
    text = json.dumps(spoiler.scores(season, 1, 1)).lower()
    assert not any(word in text for word in FORBIDDEN)


def client(tmp_path, **season_args):
    path = tmp_path / "api.db"
    conn = db.connect(path)
    db.init(conn)
    make_season(conn, **season_args)
    conn.close()
    return TestClient(api.create_app(path, tmp_path / "images", runner=lambda: {}), headers=OWNER)


def test_the_endpoint_returns_the_board_uncached(tmp_path):
    response = client(tmp_path).get("/api/seasons/1/scores")
    assert response.status_code == 200 and response.json()["data"] == "ready"
    assert response.headers["Cache-Control"] == "no-store"


def test_the_endpoint_refuses_like_the_others(tmp_path):
    missing = client(tmp_path).get("/api/seasons/9/scores")
    assert missing.status_code == 404 and missing.json()["detail"] == "season not found"
    unwatched = client(tmp_path / "w", status="unwatched").get("/api/seasons/1/scores")
    assert unwatched.status_code == 409 and unwatched.json()["detail"] == "not_in_progress"
