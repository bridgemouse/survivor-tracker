"""A watched season is read back: any episode, the end of the finale by default, nothing changed."""
import pytest
from episode_helpers import at, make_season

from survivor_tracker import db, game, spoiler, viewers


@pytest.fixture
def watched(conn):
    """A complete season of six episodes that the household has watched. Ben left in 2; Cy left in 3, back in 5."""
    make_season(conn)
    conn.execute("UPDATE episode_data_status SET complete = 1")
    at(conn, 6)
    db.set_status(conn, 1, "watched")
    conn.commit()
    return conn


def test_a_watched_season_opens_at_the_end_of_its_finale(watched):
    got = spoiler.whos_who(watched, 1, 1)
    assert got["episode"] == 7 and got["review"] is True and got["end"] == 7
    assert got["finished"] is False  # nothing here asks for the season to be marked watched
    assert got["over"] is True  # but it is read to the result
    assert [p["name"] for p in got["out"]] == ["Ben Beta"]  # Cy left in 3 and came back in 5


def test_any_episode_can_be_read_and_it_is_kept_within_the_season(watched):
    assert spoiler.whos_who(watched, 1, 1, 1)["out"] == [] and spoiler.whos_who(watched, 1, 1, 1)["over"] is False
    assert [p["name"] for p in spoiler.whos_who(watched, 1, 1, 3)["out"]] == ["Ben Beta"]
    assert spoiler.whos_who(watched, 1, 1, 99)["episode"] == 7
    assert spoiler.whos_who(watched, 1, 1, 1)["episode"] == 1


def test_the_story_and_scores_follow_the_episode_asked_for(watched):
    full = spoiler.story(watched, 1, 1)
    early = spoiler.story(watched, 1, 1, 2)
    assert full["episode"] == 7 and early["episode"] == 2
    assert len(full["entries"]) > len(early["entries"])
    assert spoiler.scores(watched, 1, 1)["episode"] == 7


def test_reading_back_never_moves_the_household(watched):
    before = spoiler._position(watched, 1, 1)
    spoiler.whos_who(watched, 1, 1, 2)
    assert spoiler._position(watched, 1, 1) == before
    with pytest.raises(spoiler.EpisodeError):
        spoiler.set_episode(watched, 1, 1, 3)  # a watched season is not played any more


def test_the_picks_tab_needs_games_to_have_been_played(watched):
    assert spoiler.whos_who(watched, 1, 1)["played"] is False
    ann = viewers.add(watched, "Ann", None)["id"]
    watched.execute("INSERT INTO votes (viewer_id, season_number, episode, step, tribe_key, updated_at) "
                    "VALUES (?, 1, 2, 'immunity', 'a', 'then')", (ann,))
    watched.execute("INSERT INTO game_episodes (household_id, season_number, episode, no_reward, opened) "
                    "VALUES (1, 1, 2, 1, 'immunity')")
    watched.commit()
    assert spoiler.whos_who(watched, 1, 1)["played"] is True


def test_the_game_of_a_watched_season_is_its_score_and_what_was_played(watched):
    ann = viewers.add(watched, "Ann", None)["id"]
    watched.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key) VALUES (1, 2, 'immunity', 'a')")
    watched.execute("INSERT INTO game_episodes (household_id, season_number, episode, no_reward, opened) "
                    "VALUES (1, 1, 2, 1, 'immunity')")
    watched.execute("INSERT INTO votes (viewer_id, season_number, episode, step, tribe_key, updated_at) "
                    "VALUES (?, 1, 2, 'immunity', 'a', 'then')", (ann,))
    watched.commit()
    data = game.board(watched, 1, ann, 1)
    assert data["review"] is True and data["open"] is False and data["steps"] == []
    assert data["totals"] == {ann: 1} and [e["episode"] for e in data["history"]] == [2]
    assert data["history"][0]["votes"][ann]["immunity"]["right"] is True
    assert data["history"][0]["can_tap"] is False


def test_the_story_of_a_watched_season_read_to_its_end_names_the_winner(watched):
    ann = watched.execute("SELECT a.id FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = 'Ann Alpha'").fetchone()["id"]
    watched.execute("INSERT OR REPLACE INTO placements (appearance_id, finish_position) VALUES (?, 1)", (ann,))
    watched.commit()
    end = spoiler.story(watched, 1, 1)
    finale = next(e for e in end["entries"] if e["episode"] == 3)  # the last episode with results; 4 to 6 have none
    assert finale["items"][0]["kind"] == "winner" and finale["items"][0]["person"]["name"] == "Ann Alpha"
    assert [e["episode"] for e in end["entries"]] == sorted((e["episode"] for e in end["entries"]), reverse=True)
    early = spoiler.story(watched, 1, 1, 3)  # an earlier episode does not tell it
    assert "winner" not in str(early)


def add_outcast(conn):
    """Ben (left in episode 2) is sent to the Outcasts, comes back in 4 and is out again in 5."""
    ben = conn.execute("SELECT a.id FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = 'Ben Beta'").fetchone()["id"]
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 4, 'back')", (ben,))
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 5, 'out')", (ben,))
    conn.commit()


def test_someone_out_back_and_out_again_is_shown_as_an_outcast(watched):
    add_outcast(watched)
    ben = next(p for p in spoiler.whos_who(watched, 1, 1)["out"] if p["name"] == "Ben Beta")
    assert ben["left_episode"] == 5 and (ben["outcast_from"], ben["outcast_until"]) == (2, 4)


def test_the_return_is_not_known_before_it_has_happened(watched):
    add_outcast(watched)
    early = spoiler.whos_who(watched, 1, 1, 4)  # shown at the start of episode 4: still out from episode 2
    ben = next(p for p in early["out"] if p["name"] == "Ben Beta")
    assert ben["left_episode"] == 2 and "outcast_from" not in ben
    back = spoiler.whos_who(watched, 1, 1, 5)  # back in 4, so on a tribe again
    assert "Ben Beta" in [p["name"] for t in back["tribes"] for p in t["members"]]


def test_someone_who_left_once_is_not_an_outcast(watched):
    assert all("outcast_from" not in p for p in spoiler.whos_who(watched, 1, 1)["out"])
