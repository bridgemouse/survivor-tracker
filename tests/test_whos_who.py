import json

import pytest
from episode_helpers import at, make_season

from survivor_tracker import db, spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def roster(conn):
    data = spoiler.whos_who(conn, 1, 1)
    tribes = {t["name"]: [m["name"] for m in t["members"]] for t in data["tribes"]}
    out = {m["name"]: m["left_episode"] for m in data["out"]}
    return tribes, out


@pytest.fixture
def season(conn):
    make_season(conn)
    return conn


def test_everyone_is_in_their_starting_tribe_at_episode_one(season):
    at(season, 1)
    tribes, out = roster(season)
    assert tribes == {"Moku": ["Cy Gamma", "Dee Delta", "Eli Eps"], "Tala": ["Ann Alpha", "Ben Beta"]}
    assert out == {}


def test_someone_who_leaves_stays_until_the_episode_after(season):
    at(season, 2)
    assert "Ben Beta" in roster(season)[0]["Tala"]
    at(season, 3)
    tribes, out = roster(season)
    assert "Ben Beta" not in tribes["Tala"]
    assert out == {"Ben Beta": 2}


def test_a_returnee_is_out_until_the_episode_after_they_return(season):
    at(season, 4)
    assert roster(season)[1] == {"Ben Beta": 2, "Cy Gamma": 3}
    at(season, 5)
    assert roster(season)[1] == {"Ben Beta": 2, "Cy Gamma": 3}
    at(season, 6)
    tribes, out = roster(season)
    assert out == {"Ben Beta": 2}
    assert "Cy Gamma" in tribes["Moku"]


def test_a_tribe_change_shows_from_the_episode_after(season):
    at(season, 4)
    assert "Eli Eps" in roster(season)[0]["Moku"]
    at(season, 5)
    assert "Eli Eps" in roster(season)[0]["Tala"]


def test_out_list_is_in_order_of_leaving(season):
    at(season, 5)
    data = spoiler.whos_who(season, 1, 1)
    assert [m["name"] for m in data["out"]] == ["Ben Beta", "Cy Gamma"]


def test_no_episode_at_or_after_the_position_shows(season):
    expected_out = {1: set(), 2: set(), 3: {"Ben Beta"}, 4: {"Ben Beta", "Cy Gamma"},
                    5: {"Ben Beta", "Cy Gamma"}, 6: {"Ben Beta"}}
    for episode, names in expected_out.items():
        at(season, episode)
        assert set(roster(season)[1]) == names, episode


def test_payload_has_no_outcome_fields(season):
    at(season, 3)
    blob = json.dumps(spoiler.whos_who(season, 1, 1)).lower()
    assert not any(word in blob for word in FORBIDDEN)


def test_member_shape_matches_the_cast(season):
    member = spoiler.whos_who(season, 1, 1)["tribes"][0]["members"][0]
    assert {"person_key", "name", "age", "image", "tribe", "other_watched_seasons"} <= set(member)


def test_a_season_that_is_not_in_progress_is_refused(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.whos_who(conn, 1, 1)
    assert err.value.code == "not_in_progress"


def test_an_unwatched_season_is_refused(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError):
        spoiler.whos_who(conn, 1, 1)


def test_unknown_season_is_none(conn):
    assert spoiler.whos_who(conn, 1, 9) is None


def test_missing_data_gives_an_empty_roster(conn):
    make_season(conn, data=None, events=False)
    assert spoiler.whos_who(conn, 1, 1) == {"episode": 1, "data": "missing", "tribes": [], "out": []}


def test_incomplete_data_gives_an_empty_roster(conn):
    make_season(conn, data="incomplete")
    data = spoiler.whos_who(conn, 1, 1)
    assert data["data"] == "incomplete" and data["tribes"] == [] and data["out"] == []


def test_no_saved_position_means_episode_one(conn):
    make_season(conn)
    conn.execute("DELETE FROM episode_position")
    conn.commit()
    assert spoiler.whos_who(conn, 1, 1)["episode"] == 1


def stored(conn):
    return conn.execute("SELECT episode FROM episode_position WHERE season_number = 1").fetchone()["episode"]


def test_forward_one_is_free(season):
    assert spoiler.set_episode(season, 1, 1, 2) == {"episode": 2, "season_complete": False}
    assert stored(season) == 2


def test_back_any_distance_is_free(season):
    at(season, 5)
    assert spoiler.set_episode(season, 1, 1, 1)["episode"] == 1


def test_skipping_ahead_needs_confirmation(season):
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(season, 1, 1, 4)
    assert err.value.code == "confirm_required"
    assert stored(season) == 1
    assert spoiler.set_episode(season, 1, 1, 4, confirm=True)["episode"] == 4


def test_an_episode_that_does_not_exist_is_refused(season):
    for bad in (0, -1, 8):
        with pytest.raises(spoiler.EpisodeError) as err:
            spoiler.set_episode(season, 1, 1, bad, confirm=True)
        assert err.value.code == "no_such_episode"


def test_finishing_the_last_episode_completes_the_season_and_stays_on_it(season):
    at(season, 6)
    assert spoiler.set_episode(season, 1, 1, 7) == {"episode": 6, "season_complete": True}
    assert stored(season) == 6


def test_skipping_to_the_end_needs_confirmation_and_lands_on_the_last_episode(season):
    with pytest.raises(spoiler.EpisodeError):
        spoiler.set_episode(season, 1, 1, 7)
    assert spoiler.set_episode(season, 1, 1, 7, confirm=True) == {"episode": 6, "season_complete": True}
    assert stored(season) == 6


def test_set_episode_refuses_a_season_that_is_not_in_progress(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(conn, 1, 1, 2)
    assert err.value.code == "not_in_progress"


def test_set_episode_refuses_without_episode_data(conn):
    make_season(conn, data=None, events=False)
    conn.execute("DELETE FROM episodes")
    conn.commit()
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(conn, 1, 1, 2)
    assert err.value.code == "no_episode_data"


def test_set_episode_unknown_season_is_none(conn):
    assert spoiler.set_episode(conn, 1, 9, 2) is None


@pytest.mark.parametrize("read", ["whos_who", "story", "scores"])
def test_a_locked_season_is_refused_even_while_being_watched(conn, read):
    make_season(conn)
    conn.execute("UPDATE seasons SET cast_reveals_winners = 1 WHERE number = 1")
    conn.commit()
    with pytest.raises(spoiler.EpisodeError) as refused:
        getattr(spoiler, read)(conn, 1, 1)
    assert refused.value.code == "locked"
    with pytest.raises(spoiler.EpisodeError):
        spoiler.set_episode(conn, 1, 1, 2)
