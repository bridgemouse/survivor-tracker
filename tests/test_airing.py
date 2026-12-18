"""An open season (no winner in the data yet) on the invented six-episode season."""
import pytest
from episode_helpers import at, make_season

from survivor_tracker import spoiler


def season(conn, complete):
    make_season(conn)
    conn.execute("UPDATE episode_data_status SET complete = ? WHERE season_number = 1", (complete,))
    conn.commit()
    return conn


def position(conn):
    return spoiler.whos_who(conn, 1, 1)["episode"]


def test_finishing_the_last_episode_in_the_data_is_not_the_end(conn):
    season(conn, 0)
    at(conn, 6)
    assert spoiler.set_episode(conn, 1, 1, 7) == {"episode": 7, "season_complete": False}
    assert position(conn) == 7


def test_the_user_may_run_three_episodes_ahead_of_the_data(conn):
    season(conn, 0)
    at(conn, 9)
    assert spoiler.set_episode(conn, 1, 1, 10)["episode"] == 10
    with pytest.raises(spoiler.EpisodeError) as refused:
        spoiler.set_episode(conn, 1, 1, 11)
    assert refused.value.code == "no_such_episode"


@pytest.mark.parametrize("saved, waiting", [(6, None), (7, None), (8, {"through": 6}), (10, {"through": 6})])
def test_being_ahead_of_the_data_is_reported_to_every_screen(conn, saved, waiting):
    season(conn, 0)
    at(conn, saved)
    for read in (spoiler.whos_who, spoiler.story, spoiler.scores):
        assert read(conn, 1, 1)["waiting"] == waiting


@pytest.mark.parametrize("complete", [1, None])
def test_a_complete_or_old_season_still_ends_at_its_last_episode(conn, complete):
    season(conn, complete)
    at(conn, 6)
    assert spoiler.set_episode(conn, 1, 1, 7) == {"episode": 6, "season_complete": True}
    with pytest.raises(spoiler.EpisodeError):
        spoiler.set_episode(conn, 1, 1, 8, confirm=True)
    assert spoiler.whos_who(conn, 1, 1)["waiting"] is None


def test_a_season_that_completes_while_the_user_is_ahead_reads_as_finished(conn):
    season(conn, 1)
    at(conn, 9)
    data = spoiler.whos_who(conn, 1, 1)
    assert data["finished"] is True and data["episode"] == 7 and data["waiting"] is None


@pytest.mark.parametrize("complete, saved", [(0, 7), (1, 6), (None, 6)])
def test_otherwise_nothing_reads_as_finished(conn, complete, saved):
    season(conn, complete)
    at(conn, saved)
    assert spoiler.whos_who(conn, 1, 1)["finished"] is False
