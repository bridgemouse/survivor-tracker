"""The voting game: steps, what is sealed, and how votes are scored."""
import pytest
from episode_helpers import at, make_season

from survivor_tracker import db, game, spoiler, viewers

H = 1  # the household playing


@pytest.fixture
def season(conn):
    """An airing season: data for episodes 1 to 3, the household about to watch episode 2.

    Episode 1: Moku (b) wins immunity, nobody leaves. Episode 2: Moku wins the reward, Tala (a) wins immunity,
    Ben leaves. Episode 3: Ann wins immunity alone, Cy leaves.
    """
    ids = make_season(conn)
    conn.execute("DELETE FROM episodes WHERE number > 3")
    conn.execute("DELETE FROM roster_events WHERE episode > 3")
    conn.execute("DELETE FROM tribe_events")
    conn.execute("UPDATE episode_data_status SET complete = 0")
    for episode, prize, tribe, person in ((1, "immunity", "b", None), (2, "immunity", "a", None),
                                          (2, "reward", "b", None), (3, "immunity", None, ids["Ann Alpha"])):
        conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key, appearance_id) "
                     "VALUES (1, ?, ?, ?, ?)", (episode, prize, tribe, person))
    conn.commit()
    at(conn, 2)
    return conn


@pytest.fixture
def pair(season):
    return viewers.add(season, "Ann", None)["id"], viewers.add(season, "Sam", H)["id"]


def key(conn, name):
    return conn.execute("SELECT key FROM people WHERE name = ?", (name,)).fetchone()["key"]


def pick(conn, who, step="immunity", choice="a", episode=2):
    """A vote: a one-letter choice is a tribe, a name is a player."""
    game.vote(conn, H, who, 1, episode, step, {"tribe": choice} if len(choice) == 1 else {"person": key(conn, choice)})


def board(conn, who):
    return game.board(conn, H, who, 1)


def refused(code, run):
    with pytest.raises(game.GameError) as error:
        run()
    assert error.value.code == code


def step(data, name):
    return next(s for s in data["steps"] if s["key"] == name)


def fin(conn, step, episode=2, tribes=(), people=()):
    """Finish a step: the result is read from the data, or is what was typed in."""
    game.finish_step(conn, H, 1, episode, step, {"tribes": list(tribes), "people": [key(conn, n) for n in people]})


def no_reward(conn, episode=2):
    game.set_curveballs(conn, H, 1, episode, no_reward=True)


def both_read_immunity(conn, ann, sam):
    no_reward(conn)
    pick(conn, ann)
    pick(conn, sam, choice="b")
    fin(conn, "immunity")


def test_an_episode_starts_with_the_reward_challenge_open_and_the_rest_waiting(season, pair):
    data = board(season, pair[0])
    assert data["episode"] == 2 and data["open"] is True and data["official"] is True
    assert [(s["label"], s["opened"]) for s in data["steps"]] == [
        ("Reward Challenge", True), ("Immunity Challenge", False), ("Tribal Council", False)]
    names = sorted(p["name"] for t in data["tribes"] for p in t["members"])
    assert names == ["Ann Alpha", "Ben Beta", "Cy Gamma", "Dee Delta", "Eli Eps"]
    assert [m["name"] for m in data["members"]] == ["Ann", "Sam"]
    refused("not_ready", lambda: pick(season, pair[0], "immunity", "a"))
    refused("not_ready", lambda: pick(season, pair[0], "tribal", "Ben Beta"))


def test_a_step_stays_sealed_until_everyone_has_locked_it(season, pair):
    no_reward(season)
    ann, sam = pair
    pick(season, ann)
    assert board(season, ann)["votes"]["immunity"][ann]["label"] == "Tala"
    waiting = board(season, sam)
    assert step(waiting, "immunity")["locked"] == [ann] and waiting["votes"]["immunity"] == {}
    assert step(waiting, "immunity")["read"] is False
    pick(season, sam, choice="b")
    both = board(season, sam)
    assert step(both, "immunity")["read"] is True and set(both["votes"]["immunity"]) == {ann, sam}


def test_a_vote_can_be_changed_until_both_are_in(season, pair):
    no_reward(season)
    ann, sam = pair
    pick(season, ann)
    pick(season, ann, choice="b")
    assert board(season, ann)["votes"]["immunity"][ann]["label"] == "Moku"
    pick(season, sam)
    refused("frozen", lambda: pick(season, ann))


def test_someone_playing_alone_can_change_their_mind_until_the_episode_is_finished(season):
    no_reward(season)
    ann = viewers.add(season, "Ann", None)["id"]
    pick(season, ann)
    pick(season, ann, choice="b")
    assert board(season, ann)["open"] is True
    spoiler.set_episode(season, H, 1, 3)
    refused("closed", lambda: pick(season, ann))


def test_a_step_finishes_only_when_everyone_has_locked_it_and_then_the_next_opens(season, pair):
    no_reward(season)
    ann, sam = pair
    assert step(board(season, ann), "immunity")["done"] is False
    pick(season, ann)
    refused("not_ready", lambda: fin(season, "immunity"))
    pick(season, sam, choice="b")
    fin(season, "immunity")
    data = board(season, ann)
    assert step(data, "immunity")["done"] is True and step(data, "immunity")["result"] == ["Tala"]
    assert step(data, "tribal")["opened"] is True
    refused("already_done", lambda: fin(season, "immunity"))
    pick(season, ann, "tribal", "Cy Gamma")
    assert board(season, sam)["votes"]["tribal"] == {}
    refused("not_ready", lambda: fin(season, "tribal"))  # the other vote is not in
    refused("frozen", lambda: pick(season, ann, "immunity", "b"))  # a finished step cannot be voted again


def test_a_tribal_council_vote_is_a_player_never_a_tribe(season, pair):
    ann, sam = pair
    both_read_immunity(season, ann, sam)
    refused("not_offered", lambda: pick(season, ann, "tribal", "a"))
    refused("not_offered", lambda: game.vote(season, H, ann, 1, 2, "tribal", {"person": "nobody"}))


def test_the_reward_challenge_comes_first_and_the_immunity_challenge_opens_after_it(season, pair):
    ann, sam = pair
    pick(season, ann, "reward", "b")
    pick(season, sam, "reward", "Cy Gamma")  # a player on the winning team
    assert set(board(season, ann)["votes"]["reward"]) == {ann, sam}
    fin(season, "reward")
    assert [(s["key"], s["opened"]) for s in board(season, ann)["steps"]] == [
        ("reward", True), ("immunity", True), ("tribal", False)]


def test_there_being_no_reward_challenge_opens_the_immunity_challenge_at_once(season, pair):
    ann, _ = pair
    game.set_curveballs(season, H, 1, 2, no_reward=True)
    data = board(season, ann)
    assert [(s["key"], s["opened"]) for s in data["steps"]] == [("immunity", True), ("tribal", False)]
    assert data["flags"]["no_reward"] is True
    game.set_curveballs(season, H, 1, 2, no_reward=False)  # a mistake can be undone
    assert [s["key"] for s in board(season, ann)["steps"]] == ["reward", "immunity", "tribal"]
    assert step(board(season, ann), "reward")["opened"] is True


def test_an_added_tribal_council_waits_for_its_turn_and_nobody_going_home_removes_the_councils(season, pair):
    no_reward(season)
    ann, sam = pair
    game.set_curveballs(season, H, 1, 2, add="tribal")
    assert [s["key"] for s in board(season, ann)["steps"]] == ["immunity", "tribal", "tribal2"]
    assert step(board(season, ann), "tribal2")["opened"] is False  # the council before it has not opened
    refused("not_ready", lambda: pick(season, ann, "tribal2", "Ben Beta"))
    game.set_curveballs(season, H, 1, 2, nobody_home=True)
    assert [s["key"] for s in board(season, ann)["steps"]] == ["immunity"]
    refused("no_such_step", lambda: pick(season, ann, "tribal", "Ben Beta"))
    game.set_curveballs(season, H, 1, 2, nobody_home=False)
    assert [s["key"] for s in board(season, ann)["steps"]] == ["immunity", "tribal", "tribal2"]


def test_curveballs_are_for_the_episode_being_played(season, pair):
    spoiler.set_episode(season, H, 1, 3)
    refused("closed", lambda: game.set_curveballs(season, H, 1, 2, no_reward=True))
    refused("closed", lambda: fin(season, "reward"))


def test_only_the_episode_about_to_be_watched_can_be_voted_on(season, pair):
    refused("closed", lambda: pick(season, pair[0], episode=1))
    refused("closed", lambda: pick(season, pair[0], episode=3))


def test_stepping_back_does_not_reopen_voting(season, pair):
    ann, _ = pair
    spoiler.set_episode(season, H, 1, 3)
    spoiler.set_episode(season, H, 1, 2)
    assert board(season, ann)["open"] is False
    refused("closed", lambda: pick(season, ann))


def test_a_household_from_before_the_game_still_cannot_reopen_voting_by_stepping_back(season, pair):
    ann, _ = pair
    at(season, 3)
    assert season.execute("SELECT COUNT(*) FROM episode_reached").fetchone()[0] == 0
    spoiler.set_episode(season, H, 1, 2)
    assert board(season, ann)["open"] is False


def test_a_choice_must_be_one_that_was_offered(season, pair):
    ann, _ = pair
    at(season, 3)
    no_reward(season, 3)
    refused("not_offered", lambda: pick(season, ann, choice="z", episode=3))
    refused("not_ready", lambda: pick(season, ann, "tribal", "Cy Gamma", episode=3))


def test_finishing_scores_each_vote_against_the_official_results(season, pair):
    ann, sam = pair
    pick(season, ann, "reward", "b")
    pick(season, sam, "reward", "a")
    fin(season, "reward")
    pick(season, ann)
    pick(season, sam, choice="b")
    fin(season, "immunity")
    pick(season, ann, "tribal", "Ben Beta")
    pick(season, sam, "tribal", "Cy Gamma")
    live = board(season, ann)["history"]  # what the finished steps settled, scored as they were finished
    assert [(e["episode"], e["source"], e["steps"]) for e in live] == [(2, "live", ["reward", "immunity"])]
    assert live[0]["points"] == {ann: 2, sam: 0} and board(season, ann)["totals"] == {ann: 2, sam: 0}
    assert live[0]["exits"] == []  # the tribal council is not finished, so nobody has been told who went home
    spoiler.set_episode(season, H, 1, 3)
    data = board(season, ann)
    entry = data["history"][0]
    assert entry["episode"] == 2 and entry["source"] == "official" and entry["can_tap"] is False
    assert entry["steps"] == ["reward", "immunity", "tribal"]
    assert (entry["reward"], entry["immunity"], entry["exits"]) == (["Moku"], ["Tala"], ["Ben Beta"])
    assert entry["votes"][ann]["reward"] == {"label": "Moku", "right": True}
    assert entry["votes"][sam]["tribal"] == {"label": "Cy Gamma", "right": False}
    assert entry["points"] == {ann: 3, sam: 0}  # Ann was right on all three; Sam on none
    assert data["totals"] == {ann: 3, sam: 0}


def test_a_vote_on_a_step_that_was_switched_off_does_not_count(season, pair):
    ann, _ = pair
    pick(season, ann, "reward", "b")
    game.set_curveballs(season, H, 1, 2, no_reward=True)
    spoiler.set_episode(season, H, 1, 3)
    assert board(season, ann)["totals"][ann] == 0


def test_two_votes_at_tribal_council_each_count(season, pair):
    ann, sam = pair
    at(season, 3)
    no_reward(season, 3)
    game.set_curveballs(season, H, 1, 3, add="tribal")
    pick(season, ann, "immunity", "Ann Alpha", episode=3)
    pick(season, sam, "immunity", "Ann Alpha", episode=3)
    fin(season, "immunity", 3)
    pick(season, ann, "tribal", "Cy Gamma", episode=3)
    pick(season, sam, "tribal", "Dee Delta", episode=3)
    fin(season, "tribal", 3, people=["Cy Gamma"])  # the data has one leaver; the second council is typed in
    pick(season, ann, "tribal2", "Dee Delta", episode=3)
    pick(season, sam, "tribal2", "Eli Eps", episode=3)
    fin(season, "tribal2", 3, people=["Dee Delta"])
    spoiler.set_episode(season, H, 1, 4)
    entry = board(season, ann)["history"][0]
    assert entry["points"] == {ann: 3, sam: 1}


def test_someone_who_went_home_or_has_immunity_is_not_offered_at_the_next_council(season, pair):
    ann, sam = pair
    at(season, 3)
    no_reward(season, 3)
    game.set_curveballs(season, H, 1, 3, add="tribal")
    pick(season, ann, "immunity", "Ann Alpha", episode=3)
    pick(season, sam, "immunity", "Ann Alpha", episode=3)
    fin(season, "immunity", 3)
    pick(season, ann, "tribal", "Cy Gamma", episode=3)
    pick(season, sam, "tribal", "Dee Delta", episode=3)
    fin(season, "tribal", 3)  # the data has Cy leaving
    second = step(board(season, ann), "tribal2")
    assert second["opened"] is True
    assert set(second["excluded"]) == {key(season, "Cy Gamma"), key(season, "Ann Alpha")}
    refused("not_offered", lambda: pick(season, ann, "tribal2", "Cy Gamma", episode=3))
    refused("not_offered", lambda: pick(season, ann, "tribal2", "Ann Alpha", episode=3))  # immune
    pick(season, ann, "tribal2", "Dee Delta", episode=3)
    pick(season, ann, "tribal2", "Eli Eps", episode=3)  # changing it is fine


def tap(conn, episode, tribes=(), people=(), exits=(), reward_tribes=(), reward_people=()):
    game.result(conn, H, 1, episode, list(tribes), [key(conn, n) for n in people], [key(conn, n) for n in exits],
                list(reward_tribes), [key(conn, n) for n in reward_people])


def test_results_cannot_be_typed_over_official_ones(season, pair):
    refused("official", lambda: tap(season, 2, tribes=["a"]))


def test_tapped_results_finish_the_episode_and_score_it(season, pair):
    ann, sam = pair
    at(season, 4)
    pick(season, ann, "reward", "Dee Delta", episode=4)
    pick(season, sam, "reward", "a", episode=4)
    fin(season, "reward", 4, people=["Dee Delta"])
    pick(season, ann, "immunity", "a", episode=4)
    pick(season, sam, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    pick(season, ann, "tribal", "Dee Delta", episode=4)
    assert board(season, ann)["official"] is False
    tap(season, 4, tribes=["a"], exits=["Dee Delta"], reward_people=["Dee Delta"])
    data = board(season, sam)
    assert data["episode"] == 5
    entry = data["history"][0]
    assert entry["source"] == "tapped" and entry["can_tap"] is True and entry["reward"] == ["Dee Delta"]
    assert entry["points"] == {ann: 3, sam: 1} and data["totals"] == {ann: 3, sam: 1}
    assert "Dee Delta" not in [p["name"] for t in data["tribes"] for p in t["members"]]
    who = spoiler.whos_who(season, H, 1)
    assert [(p["name"], p["left_episode"]) for p in who["out"] if p["name"] == "Dee Delta"] == [("Dee Delta", 4)]


def test_a_tapped_result_can_be_corrected(season, pair):
    ann, _ = pair
    at(season, 4)
    tap(season, 4, tribes=["a"], exits=["Dee Delta"])
    tap(season, 4, tribes=["b"], exits=[])
    entry = board(season, ann)["history"][0]
    assert entry["immunity"] == ["Moku"] and entry["exits"] == []
    assert board(season, ann)["episode"] == 5  # correcting does not move on again


def test_official_results_replace_tapped_ones_when_they_arrive(season, pair):
    ann, _ = pair
    at(season, 4)
    no_reward(season, 4)
    pick(season, ann, "immunity", "a", episode=4)
    tap(season, 4, tribes=["a"], exits=["Dee Delta"])
    season.execute("INSERT INTO episodes VALUES (1, 4)")
    season.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key) VALUES (1, 4, 'immunity', 'b')")
    season.commit()
    data = board(season, ann)
    entry = data["history"][0]
    assert entry["source"] == "official" and entry["immunity"] == ["Moku"] and entry["exits"] == []
    assert data["totals"][ann] == 0
    assert "Dee Delta" in [p["name"] for t in data["tribes"] for p in t["members"]]


def test_a_result_cannot_be_entered_for_an_episode_not_reached(season, pair):
    at(season, 4)
    refused("not_reached", lambda: tap(season, 5, tribes=["a"]))


def test_an_episode_finished_without_results_waits_for_them(season, pair):
    ann, _ = pair
    at(season, 4)
    no_reward(season, 4)
    pick(season, ann, "immunity", "a", episode=4)
    spoiler.set_episode(season, H, 1, 5)
    entry = board(season, ann)["history"][0]
    assert entry["source"] is None and entry["can_tap"] is True and entry["points"] == {}
    assert entry["votes"][ann]["immunity"] == {"label": "Tala", "right": None}
    assert [t["key"] for t in entry["tribes"]] == ["b", "a"]


def test_a_result_that_cannot_finish_the_episode_is_not_kept(season, pair):
    at(season, 8)
    with pytest.raises(spoiler.EpisodeError):
        tap(season, 8, tribes=["a"])
    assert season.execute("SELECT COUNT(*) FROM manual_episodes").fetchone()[0] == 0
    assert season.execute("SELECT COUNT(*) FROM manual_results").fetchone()[0] == 0


def test_another_household_sees_none_of_it(season, pair):
    ann, _ = pair
    other = viewers.add(season, "Robin", None)
    db.set_status(season, 1, "in_progress", household=other["household_id"])
    at(season, 4)
    no_reward(season, 4)
    pick(season, ann, "immunity", "a", episode=4)
    tap(season, 4, tribes=["a"], exits=["Dee Delta"])
    theirs = game.board(season, other["household_id"], other["id"], 1)
    assert theirs["votes"]["immunity"] == {} and theirs["history"] == [] and theirs["totals"] == {other["id"]: 0}
    spoiler.set_episode(season, other["household_id"], 1, 5, confirm=True)
    theirs = game.board(season, other["household_id"], other["id"], 1)
    assert theirs["history"] == []
    assert "Dee Delta" in [p["name"] for t in theirs["tribes"] for p in t["members"]]


def test_the_game_is_refused_like_the_other_episode_views(season, pair):
    db.set_status(season, 1, "unwatched")
    with pytest.raises(spoiler.EpisodeError):
        board(season, pair[0])


def test_an_unknown_season_has_no_game(season, pair):
    assert game.board(season, H, pair[0], 99) is None


def test_the_last_episode_of_a_complete_season_is_scored_when_finished(season, pair):
    ann, _ = pair
    season.execute("UPDATE episode_data_status SET complete = 1")
    season.commit()
    at(season, 3)
    no_reward(season, 3)
    pick(season, ann, "immunity", "Ann Alpha", episode=3)
    spoiler.set_episode(season, H, 1, 4)  # the position stays on the last episode
    data = board(season, ann)
    assert data["episode"] == 3 and data["open"] is False
    assert [e["episode"] for e in data["history"]] == [3] and data["totals"][ann] == 1


def test_a_game_saved_before_steps_is_carried_over(tmp_path):
    path = tmp_path / "old.db"
    conn = db.connect(path)
    db.init(conn)
    make_season(conn)
    ann = viewers.add(conn, "Ann", None)
    person = conn.execute("SELECT id FROM appearances LIMIT 1").fetchone()["id"]
    other = conn.execute("SELECT id FROM appearances LIMIT 1 OFFSET 1").fetchone()["id"]
    # The tables as they were when the game had one vote of two calls
    conn.execute("DROP TABLE votes")
    conn.execute("CREATE TABLE picks (viewer_id INTEGER, season_number INTEGER, episode INTEGER, tribe_key TEXT, "
                 "immunity_id INTEGER, exit_id INTEGER NOT NULL, updated_at TEXT NOT NULL)")
    conn.execute("INSERT INTO picks VALUES (?, 1, 2, 'a', NULL, ?, 'then')", (ann["id"], other))
    conn.execute("INSERT INTO picks VALUES (?, 1, 3, NULL, ?, ?, 'then')", (ann["id"], person, other))
    conn.execute("DROP TABLE manual_results")
    conn.execute("CREATE TABLE manual_results (household_id INTEGER NOT NULL, season_number INTEGER NOT NULL, "
                 "episode INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('immunity','exit')), tribe_key TEXT, "
                 "appearance_id INTEGER)")
    conn.execute("INSERT INTO manual_episodes VALUES (1, 1, 2, 'then')")
    conn.execute("INSERT INTO manual_results VALUES (1, 1, 2, 'immunity', 'a', NULL)")
    conn.commit()
    db.init(conn)
    got = [tuple(r) for r in conn.execute("SELECT episode, step, tribe_key, person_id FROM votes ORDER BY 1, 2")]
    assert got == [(2, "immunity", "a", None), (2, "tribal", None, other), (3, "immunity", None, person),
                   (3, "tribal", None, other)]
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'picks'").fetchone()
    assert [tuple(r) for r in conn.execute("SELECT kind, tribe_key FROM manual_results")] == [("immunity", "a")]
    # A vote already made at the Tribal Council is not left on a step that is not open
    assert {tuple(r) for r in conn.execute("SELECT episode, opened FROM game_episodes")} == {(2, "immunity,tribal"), (3, "immunity,tribal")}
    assert {r["no_reward"] for r in conn.execute("SELECT no_reward FROM game_episodes")} == {1}
    conn.execute("INSERT INTO manual_results VALUES (1, 1, 2, 'reward', 'b', NULL)")  # the new kind is accepted
    db.init(conn)  # and starting again changes nothing
    assert conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 4


def test_a_game_saved_with_the_reward_switch_keeps_what_each_episode_had(tmp_path):
    conn = db.connect(tmp_path / "old.db")
    db.init(conn)
    conn.execute("DROP TABLE game_episodes")
    conn.execute("CREATE TABLE game_episodes (household_id INTEGER NOT NULL, season_number INTEGER NOT NULL, "
                 "episode INTEGER NOT NULL, reward INTEGER NOT NULL DEFAULT 0, second_vote INTEGER NOT NULL DEFAULT 0, "
                 "nobody_home INTEGER NOT NULL DEFAULT 0, opened TEXT NOT NULL DEFAULT 'immunity', "
                 "PRIMARY KEY (household_id, season_number, episode))")
    conn.execute("INSERT INTO game_episodes VALUES (1, 1, 2, 0, 0, 0, 'immunity')")
    conn.execute("INSERT INTO game_episodes VALUES (1, 1, 3, 1, 0, 0, 'reward,immunity')")
    conn.commit()
    db.init(conn)
    got = {r["episode"]: r["no_reward"] for r in conn.execute("SELECT episode, no_reward FROM game_episodes")}
    assert got == {2: 1, 3: 0}  # the episode with no reward step stays without one
    db.init(conn)
    assert {r["episode"]: r["no_reward"] for r in conn.execute("SELECT episode, no_reward FROM game_episodes")} == got


def test_finishing_by_mistake_can_be_undone_and_voting_reopens(season, pair):
    ann, sam = pair
    no_reward(season)
    pick(season, ann)
    spoiler.set_episode(season, H, 1, 3)  # the finished button, pressed too soon
    data = board(season, ann)
    assert data["episode"] == 3 and data["undo"] == {"kind": "undo", "episode": 2}
    refused("closed", lambda: pick(season, ann, episode=2))
    game.undo(season, H, 1)
    data = board(season, ann)
    assert data["episode"] == 2 and data["open"] is True and data["undo"] is None
    assert data["votes"]["immunity"][ann]["label"] == "Tala"  # the vote made before is still there
    pick(season, ann, choice="b")  # and can still be changed
    assert spoiler.whos_who(season, H, 1)["episode"] == 2


def test_an_undone_finish_forgets_the_results_typed_in(season, pair):
    ann, _ = pair
    at(season, 4)
    tap(season, 4, tribes=["a"], exits=["Dee Delta"])
    assert board(season, ann)["undo"]["kind"] == "undo"
    game.undo(season, H, 1)
    data = board(season, ann)
    assert data["episode"] == 4 and data["history"] == []
    assert "Dee Delta" in [p["name"] for t in data["tribes"] for p in t["members"]]


def test_there_is_nothing_to_undo_once_the_next_episode_has_been_played(season, pair):
    ann, _ = pair
    spoiler.set_episode(season, H, 1, 3)
    game.set_curveballs(season, H, 1, 3, no_reward=True)
    assert board(season, ann)["undo"] is None
    refused("nothing_to_undo", lambda: game.undo(season, H, 1))


def test_the_last_episode_of_a_complete_season_can_be_reopened(season, pair):
    ann, _ = pair
    season.execute("UPDATE episode_data_status SET complete = 1")
    season.commit()
    at(season, 3)
    no_reward(season, 3)
    pick(season, ann, "immunity", "Ann Alpha", episode=3)
    spoiler.set_episode(season, H, 1, 4)
    assert board(season, ann)["undo"]["episode"] == 3
    game.undo(season, H, 1)
    data = board(season, ann)
    assert data["episode"] == 3 and data["open"] is True and data["history"] == []


def test_a_new_household_has_nothing_to_undo(season, pair):
    at(season, 1)
    assert board(season, pair[0])["undo"] is None




def test_stepping_back_to_a_finished_episode_can_be_reopened(season, pair):
    ann, sam = pair
    no_reward(season)
    pick(season, ann)
    spoiler.set_episode(season, H, 1, 3)
    spoiler.set_episode(season, H, 1, 2)  # the back arrow, after finishing
    data = board(season, ann)
    assert data["open"] is False and data["undo"] == {"kind": "reopen", "episode": 2}
    refused("closed", lambda: pick(season, ann, choice="b"))
    game.undo(season, H, 1)
    data = board(season, ann)
    assert data["episode"] == 2 and data["open"] is True and data["undo"] is None
    assert data["votes"]["immunity"][ann]["label"] == "Tala"
    pick(season, sam, choice="b")  # and the household can vote again


def test_reopening_works_however_far_back_the_household_stepped(season, pair):
    ann, _ = pair
    at(season, 4)
    spoiler.set_episode(season, H, 1, 5)
    spoiler.set_episode(season, H, 1, 3)
    assert board(season, ann)["undo"] == {"kind": "reopen", "episode": 3}
    game.undo(season, H, 1)
    assert board(season, ann)["open"] is True
    spoiler.set_episode(season, H, 1, 4)  # moving on again
    spoiler.set_episode(season, H, 1, 5)
    assert board(season, ann)["undo"] == {"kind": "undo", "episode": 4}


def test_walking_back_with_undo_stops_where_something_was_played(season, pair):
    ann, _ = pair
    no_reward(season)
    pick(season, ann)
    spoiler.set_episode(season, H, 1, 3)
    game.undo(season, H, 1)  # back to episode 2, which has a vote in it
    assert board(season, ann)["undo"] is None


def finale(conn, winner_known=False):
    """The last episode of a complete season: Ann Alpha is the Sole Survivor, and Cy leaves in the fire-making."""
    conn.execute("UPDATE episode_data_status SET complete = ?", (1 if winner_known else 0,))
    ann = conn.execute("SELECT a.id FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = 'Ann Alpha'").fetchone()["id"]
    conn.execute("INSERT OR REPLACE INTO placements (appearance_id, finish_position) VALUES (?, 1)", (ann,))
    conn.commit()
    at(conn, 3)


def test_the_steps_of_a_finale_are_added_at_the_end_in_order(season, pair):
    ann, _ = pair
    finale(season)
    no_reward(season, 3)
    for kind in ("immunity", "immunity", "tribal", "fire", "final"):
        game.set_curveballs(season, H, 1, 3, add=kind)
    data = board(season, ann)
    assert [(s["key"], s["label"], s["opened"]) for s in data["steps"]] == [
        ("immunity", "Immunity Challenge", True), ("tribal", "Tribal Council", False),
        ("immunity2", "Second Immunity Challenge", False), ("immunity3", "Third Immunity Challenge", False),
        ("tribal2", "Second Tribal Council", False), ("choice", "Fire-making Pick", False),
        ("fire", "Fire-making Challenge", False), ("final", "Final Tribal Council", False)]
    assert data["flags"]["extra"] == ["immunity2", "immunity3", "tribal2", "choice", "fire", "final"]


def test_the_fire_and_the_final_tribal_council_come_only_once_and_the_last_step_can_go(season, pair):
    ann, _ = pair
    game.set_curveballs(season, H, 1, 2, add="fire")
    assert board(season, ann)["flags"]["extra"] == ["choice", "fire"]  # who is saved, then who wins
    refused("already_added", lambda: game.set_curveballs(season, H, 1, 2, add="fire"))
    game.set_curveballs(season, H, 1, 2, add="final")
    refused("already_added", lambda: game.set_curveballs(season, H, 1, 2, add="final"))
    game.set_curveballs(season, H, 1, 2, remove_last=True)
    assert board(season, ann)["flags"]["extra"] == ["choice", "fire"]
    game.set_curveballs(season, H, 1, 2, remove_last=True)
    game.set_curveballs(season, H, 1, 2, remove_last=True)
    refused("no_such_step", lambda: game.set_curveballs(season, H, 1, 2, remove_last=True))
    refused("no_such_step", lambda: game.set_curveballs(season, H, 1, 2, add="dessert"))


def test_nobody_going_home_takes_away_every_tribal_council_but_not_the_rest(season, pair):
    ann, _ = pair
    game.set_curveballs(season, H, 1, 2, add="tribal")
    game.set_curveballs(season, H, 1, 2, add="final")
    game.set_curveballs(season, H, 1, 2, nobody_home=True)
    assert [s["key"] for s in board(season, ann)["steps"]] == ["reward", "immunity", "final"]


def finale_votes(conn, ann, sam):
    """The finale as played in the tests: immunity and a tribal council with their results, then the final."""
    no_reward(conn, 3)
    game.set_curveballs(conn, H, 1, 3, add="final")
    pick(conn, ann, "immunity", "Ann Alpha", episode=3)
    pick(conn, sam, "immunity", "Ann Alpha", episode=3)
    fin(conn, "immunity", 3)
    pick(conn, ann, "tribal", "Cy Gamma", episode=3)
    pick(conn, sam, "tribal", "Cy Gamma", episode=3)
    fin(conn, "tribal", 3)
    refused("not_offered", lambda: pick(conn, ann, "final", "a", episode=3))
    pick(conn, ann, "final", "Ann Alpha", episode=3)
    pick(conn, sam, "final", "Dee Delta", episode=3)


def test_the_final_is_scored_against_the_winner_typed_in_when_the_data_has_none(season, pair):
    ann, sam = pair
    finale(season, winner_known=False)
    finale_votes(season, ann, sam)
    refused("outcome_needed", lambda: game.finish_step(season, H, 1, 3, "final", {}))
    refused("not_offered", lambda: fin(season, "final", 3, people=["Cy Gamma"]))  # he already went home
    fin(season, "final", 3, people=["Ann Alpha"])
    spoiler.set_episode(season, H, 1, 4)
    entry = board(season, ann)["history"][0]
    assert entry["winner"] == "Ann Alpha" and entry["source"] == "official"
    assert entry["points"] == {ann: 3, sam: 2}
    assert entry["votes"][sam]["final"] == {"label": "Dee Delta", "right": False}


def test_the_final_is_scored_against_the_winner_in_the_data_once_the_season_is_complete(season, pair):
    ann, sam = pair
    finale(season, winner_known=True)
    finale_votes(season, ann, sam)
    assert step(board(season, ann), "final")["known"] is True and step(board(season, ann), "final")["result"] == []
    fin(season, "final", 3)  # nothing typed: the data has it
    assert step(board(season, ann), "final")["result"] == ["Ann Alpha"]
    spoiler.set_episode(season, H, 1, 4)
    assert board(season, ann)["history"][0]["points"] == {ann: 3, sam: 2}


def test_the_winner_is_not_told_before_the_final_is_finished(season, pair):
    ann, sam = pair
    finale(season, winner_known=True)
    finale_votes(season, ann, sam)
    data = board(season, ann)
    assert step(data, "final")["result"] == []
    assert data["history"][0]["winner"] is None and "final" not in data["history"][0]["steps"]
    assert "Ann Alpha" not in str([s["result"] for s in data["steps"] if s["key"] == "final"])


def test_typed_results_can_name_the_winner(season, pair):
    ann, _ = pair
    at(season, 4)
    no_reward(season, 4)
    game.set_curveballs(season, H, 1, 4, add="final")
    refused("not_offered", lambda: game.result(season, H, 1, 4, ["a"], [], [], winner="nobody"))
    game.result(season, H, 1, 4, ["a"], [], [], winner=key(season, "Dee Delta"))
    entry = board(season, ann)["history"][0]
    assert entry["winner"] == "Dee Delta" and entry["source"] == "tapped"


def test_a_vote_in_an_added_immunity_challenge_counts_against_all_the_winners(season, pair):
    ann, sam = pair
    no_reward(season)
    game.set_curveballs(season, H, 1, 2, add="immunity")
    for who in pair:
        pick(season, who)
    fin(season, "immunity")
    for who in pair:
        pick(season, who, "tribal", "Ben Beta")
    fin(season, "tribal")
    pick(season, ann, "immunity2", "a")
    pick(season, sam, "immunity2", "b")
    refused("outcome_needed", lambda: game.finish_step(season, H, 1, 2, "immunity2", {}))
    fin(season, "immunity2", tribes=["a"])  # the data's one immunity win went to the first
    spoiler.set_episode(season, H, 1, 3)
    entry = board(season, ann)["history"][0]
    assert entry["votes"][ann]["immunity2"] == {"label": "Tala", "right": True}
    assert entry["votes"][sam]["immunity2"] == {"label": "Moku", "right": False}


def test_a_game_saved_with_a_second_vote_switch_keeps_it_as_a_step(tmp_path):
    conn = db.connect(tmp_path / "old.db")
    db.init(conn)
    conn.execute("DROP TABLE game_episodes")
    conn.execute("CREATE TABLE game_episodes (household_id INTEGER NOT NULL, season_number INTEGER NOT NULL, "
                 "episode INTEGER NOT NULL, no_reward INTEGER NOT NULL DEFAULT 0, second_vote INTEGER NOT NULL DEFAULT 0, "
                 "nobody_home INTEGER NOT NULL DEFAULT 0, opened TEXT NOT NULL DEFAULT 'reward', "
                 "PRIMARY KEY (household_id, season_number, episode))")
    conn.execute("INSERT INTO game_episodes VALUES (1, 1, 2, 1, 1, 0, 'immunity,tribal')")
    conn.execute("INSERT INTO game_episodes VALUES (1, 1, 3, 1, 0, 0, 'immunity')")
    conn.execute("INSERT INTO seasons (number, title) VALUES (1, 'Coral')")
    conn.execute("INSERT INTO viewers (household_id, name, created_at) VALUES (1, 'Ann', 'then')")
    conn.execute("DROP TABLE votes")
    conn.execute("CREATE TABLE votes (viewer_id INTEGER NOT NULL, season_number INTEGER NOT NULL, episode INTEGER NOT NULL, "
                 "step TEXT NOT NULL CHECK (step IN ('reward','immunity','tribal','tribal2')), tribe_key TEXT, "
                 "person_id INTEGER, updated_at TEXT NOT NULL, PRIMARY KEY (viewer_id, season_number, episode, step))")
    conn.execute("INSERT INTO votes VALUES (1, 1, 2, 'tribal2', 'a', NULL, 'then')")
    conn.commit()
    db.init(conn)
    got = {r["episode"]: r["extra"] for r in conn.execute("SELECT episode, extra FROM game_episodes")}
    assert got == {2: "tribal2", 3: ""}
    conn.execute("INSERT INTO votes (viewer_id, season_number, episode, step, tribe_key, person_id, updated_at) VALUES (1, 1, 2, 'immunity2', 'a', NULL, 'now')")  # steps beyond the old four are allowed
    assert conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 2
    db.init(conn)
    assert conn.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 2


def test_a_step_added_after_every_step_is_finished_opens_at_once(season, pair):
    ann, sam = pair
    both_read_immunity(season, ann, sam)
    for who in pair:
        pick(season, who, "tribal", "Ben Beta")
    fin(season, "tribal")
    game.set_curveballs(season, H, 1, 2, add="fire")
    data = board(season, ann)
    assert step(data, "choice")["opened"] is True and step(data, "fire")["opened"] is False


def test_a_removed_step_takes_its_votes_with_it(season, pair):
    ann, sam = pair
    game.set_curveballs(season, H, 1, 2, add="fire")
    refused("not_ready", lambda: pick(season, ann, "choice", "Cy Gamma"))  # not open until the steps before it are
    both_read_immunity(season, ann, sam)
    for who in pair:
        pick(season, who, "tribal", "Ben Beta")
    fin(season, "tribal")
    pick(season, ann, "choice", "Cy Gamma")
    game.set_curveballs(season, H, 1, 2, remove_last=True)  # fire
    game.set_curveballs(season, H, 1, 2, remove_last=True)  # the pick, and the vote in it
    game.set_curveballs(season, H, 1, 2, add="fire")
    assert board(season, ann)["votes"]["choice"] == {}


def test_fire_making_is_who_is_saved_and_then_who_wins_it(season, pair):
    ann, sam = pair
    finale(season)
    no_reward(season, 3)
    game.set_curveballs(season, H, 1, 3, nobody_home=True, add="fire")
    for who in pair:
        pick(season, who, "immunity", "Ann Alpha", episode=3)
    fin(season, "immunity", 3)
    choice = step(board(season, ann), "choice")
    assert choice["opened"] is True and set(choice["excluded"]) == {key(season, "Ann Alpha")}  # the immune player
    pick(season, ann, "choice", "Dee Delta", episode=3)
    pick(season, sam, "choice", "Eli Eps", episode=3)
    fin(season, "choice", 3, people=["Dee Delta"])  # nothing in the data says who was saved
    fire = step(board(season, ann), "fire")
    assert fire["opened"] is True and fire["known"] is False  # not told before it has been voted
    assert set(fire["excluded"]) == {key(season, n) for n in ("Ann Alpha", "Dee Delta")}  # immune, and saved
    refused("not_offered", lambda: pick(season, ann, "fire", "Dee Delta", episode=3))
    pick(season, ann, "fire", "Eli Eps", episode=3)
    pick(season, sam, "fire", "Cy Gamma", episode=3)
    assert step(board(season, ann), "fire")["known"] is True
    fin(season, "fire", 3)  # the data has Cy leaving, so Eli won
    spoiler.set_episode(season, H, 1, 4)
    entry = board(season, ann)["history"][0]
    assert entry["votes"][ann]["choice"]["right"] is True and entry["votes"][sam]["choice"]["right"] is False
    assert entry["votes"][ann]["fire"]["right"] is True and entry["votes"][sam]["fire"]["right"] is False


def test_a_step_result_must_be_one_that_was_offered(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    refused("outcome_needed", lambda: game.finish_step(season, H, 1, 4, "immunity", {}))
    refused("not_offered", lambda: fin(season, "immunity", 4, tribes=["z"]))
    refused("not_offered", lambda: fin(season, "immunity", 4, people=["Ann Alpha"], tribes=[]) if False else
            game.finish_step(season, H, 1, 4, "immunity", {"people": ["nobody"]}))
    fin(season, "immunity", 4, tribes=["a"])
    assert step(board(season, ann), "immunity")["result"] == ["Tala"]


def test_no_tribal_council_is_added_when_nobody_went_home(season, pair):
    game.set_curveballs(season, H, 1, 2, nobody_home=True)
    refused("no_such_step", lambda: game.set_curveballs(season, H, 1, 2, add="tribal"))


def test_the_winner_cannot_also_be_one_who_went_home(season, pair):
    at(season, 4)
    game.set_curveballs(season, H, 1, 4, add="final")
    refused("not_offered", lambda: game.result(season, H, 1, 4, ["a"], [], [key(season, "Dee Delta")],
                                               winner=key(season, "Dee Delta")))


def test_a_reunion_without_results_after_the_finale_does_not_take_the_winner(season, pair):
    ann, _ = pair
    finale(season, winner_known=True)
    season.execute("INSERT INTO episodes VALUES (1, 4)")  # a reunion: listed, but nothing happened in it
    season.commit()
    no_reward(season, 3)
    game.set_curveballs(season, H, 1, 3, add="final")
    pick(season, ann, "immunity", "Ann Alpha", episode=3)
    spoiler.set_episode(season, H, 1, 4)
    assert board(season, ann)["history"][0]["winner"] == "Ann Alpha"


def test_someone_typed_in_as_leaving_is_gone_from_the_next_episode_s_roster(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    for who in pair:
        pick(season, who, "tribal", "Dee Delta", episode=4)
    fin(season, "tribal", 4, people=["Dee Delta"])
    names_now = [p["name"] for t in board(season, ann)["tribes"] for p in t["members"]]
    assert "Dee Delta" in names_now  # still there for the rest of this episode's list
    spoiler.set_episode(season, H, 1, 5)
    after = [p["name"] for t in board(season, ann)["tribes"] for p in t["members"]]
    assert "Dee Delta" not in after


def test_the_data_is_only_asked_about_for_episodes_the_household_has_reached(season, pair):
    steps = ["reward", "immunity", "tribal"]
    assert spoiler.official_step_known(season, H, 1, 2, steps) == {"reward", "immunity", "tribal"}
    assert spoiler.official_step_known(season, H, 1, 3, steps) == set()  # not there yet
    assert spoiler.official_step_outcomes(season, H, 1, 3, steps, steps) == {}


def test_only_the_steps_that_are_finished_have_their_results_told(season, pair):
    steps = ["reward", "immunity", "tribal"]
    assert spoiler.official_step_outcomes(season, H, 1, 2, steps, []) == {}
    got = spoiler.official_step_outcomes(season, H, 1, 2, steps, ["immunity"])
    assert list(got) == ["immunity"] and got["immunity"]["tribes"] == {"a"}


def roster_names(conn, ann):
    return [p["name"] for t in board(conn, ann)["tribes"] for p in t["members"]]


def test_fire_making_added_again_after_losing_only_its_challenge_does_not_double_the_pick(season, pair):
    ann, _ = pair
    game.set_curveballs(season, H, 1, 2, add="fire")
    game.set_curveballs(season, H, 1, 2, remove_last=True)  # the challenge goes, the pick stays
    game.set_curveballs(season, H, 1, 2, add="fire")
    assert board(season, ann)["flags"]["extra"] == ["choice", "fire"]


def test_whether_the_data_has_a_result_is_told_only_once_the_step_has_been_voted(season, pair):
    ann, sam = pair
    no_reward(season)
    pick(season, ann)
    assert step(board(season, ann), "immunity")["known"] is False
    pick(season, sam)
    assert step(board(season, ann), "immunity")["known"] is True


def test_a_typed_exit_the_data_does_not_cover_still_counts_when_the_episode_is_official(season, pair):
    ann, sam = pair
    at(season, 3)
    no_reward(season, 3)
    game.set_curveballs(season, H, 1, 3, add="tribal")
    for who in pair:
        pick(season, who, "immunity", "Ann Alpha", episode=3)
    fin(season, "immunity", 3)
    for who in pair:
        pick(season, who, "tribal", "Cy Gamma", episode=3)
    fin(season, "tribal", 3)  # the data's one exit
    for who in pair:
        pick(season, who, "tribal2", "Dee Delta", episode=3)
    fin(season, "tribal2", 3, people=["Dee Delta"])  # typed: the data has no second exit
    spoiler.set_episode(season, H, 1, 4)
    after = roster_names(season, ann)
    assert "Cy Gamma" not in after and "Dee Delta" not in after


def test_a_typed_exit_gives_way_to_the_data_once_it_covers_that_step(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    for who in pair:
        pick(season, who, "tribal", "Eli Eps", episode=4)
    fin(season, "tribal", 4, people=["Eli Eps"])
    season.execute("INSERT INTO episodes VALUES (1, 4)")
    season.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES "
                   "((SELECT a.id FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = 'Dee Delta'), 4, 'out')")
    season.commit()
    spoiler.set_episode(season, H, 1, 5)
    after = roster_names(season, ann)
    assert "Dee Delta" not in after and "Eli Eps" in after  # the data says Dee left, not Eli


def test_results_typed_for_the_whole_episode_replace_those_typed_step_by_step(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    for who in pair:
        pick(season, who, "tribal", "Dee Delta", episode=4)
    fin(season, "tribal", 4, people=["Dee Delta"])
    tap(season, 4, tribes=["a"], exits=["Eli Eps"])
    after = roster_names(season, ann)
    assert "Eli Eps" not in after and "Dee Delta" in after


def test_the_overall_score_adds_up_every_season_played_along_with(season, pair):
    ann, sam = pair
    assert game.overall(season, H)["seasons"] == []  # nothing scored yet
    pick(season, ann, "reward", "b")
    pick(season, sam, "reward", "a")
    fin(season, "reward")
    for who, tribe in ((ann, "a"), (sam, "b")):
        pick(season, who, "immunity", tribe)
    fin(season, "immunity")
    for who, name in ((ann, "Ben Beta"), (sam, "Cy Gamma")):
        pick(season, who, "tribal", name)
    fin(season, "tribal")
    spoiler.set_episode(season, H, 1, 3)
    got = game.overall(season, H)
    assert [(s["number"], s["status"], s["episodes"]) for s in got["seasons"]] == [(1, "in_progress", 1)]
    assert got["totals"] == {ann: 3, sam: 0}
    assert got["kinds"][ann] == {"reward": {"right": 1, "cast": 1}, "immunity": {"right": 1, "cast": 1},
                                 "tribal": {"right": 1, "cast": 1}}
    assert board(season, ann)["kinds"] == got["kinds"]


def test_a_season_keeps_counting_after_it_is_marked_watched(season, pair):
    ann, sam = pair
    no_reward(season)
    for who in pair:
        pick(season, who, "immunity", "a")
    fin(season, "immunity")
    for who in pair:
        pick(season, who, "tribal", "Ben Beta")
    fin(season, "tribal")
    spoiler.set_episode(season, H, 1, 3)
    before = game.overall(season, H)["totals"]
    db.set_status(season, 1, "watched")
    after = game.overall(season, H)
    assert after["totals"] == before == {ann: 2, sam: 2}
    assert after["seasons"][0]["status"] == "watched"


def test_points_are_added_to_the_totals_as_each_step_is_finished(season, pair):
    ann, sam = pair
    assert board(season, ann)["totals"] == {ann: 0, sam: 0}
    pick(season, ann, "reward", "b")
    pick(season, sam, "reward", "a")
    assert board(season, ann)["totals"] == {ann: 0, sam: 0}  # voted, not finished: nothing is told
    fin(season, "reward")
    assert board(season, ann)["totals"] == {ann: 1, sam: 0}
    assert game.overall(season, H)["totals"] == {ann: 1, sam: 0}
    assert game.overall(season, H)["kinds"][ann] == {"reward": {"right": 1, "cast": 1}}
    pick(season, ann, "immunity", "a")
    pick(season, sam, "immunity", "a")
    fin(season, "immunity")
    assert board(season, ann)["totals"] == {ann: 2, sam: 1}
    spoiler.set_episode(season, H, 1, 3)  # finishing the episode must not count the steps twice
    after = board(season, ann)
    assert after["totals"] == {ann: 2, sam: 1} and [e["source"] for e in after["history"]] == ["official"]


def test_a_tribal_council_is_scored_against_its_own_result_while_the_episode_is_still_going(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    game.set_curveballs(season, H, 1, 4, add="tribal")
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    pick(season, ann, "tribal", "Dee Delta", episode=4)
    pick(season, sam, "tribal", "Eli Eps", episode=4)
    fin(season, "tribal", 4, people=["Dee Delta"])
    assert board(season, ann)["totals"] == {ann: 2, sam: 1}
    pick(season, ann, "tribal2", "Eli Eps", episode=4)
    pick(season, sam, "tribal2", "Eli Eps", episode=4)
    fin(season, "tribal2", 4, people=["Eli Eps"])
    assert board(season, ann)["totals"] == {ann: 3, sam: 2}


def test_a_second_immunity_challenge_is_scored_against_its_own_winner(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    game.set_curveballs(season, H, 1, 4, add="immunity", nobody_home=True)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    for who, tribe in ((ann, "a"), (sam, "b")):  # Tala won the first, Moku the second
        pick(season, who, "immunity2", tribe, episode=4)
    fin(season, "immunity2", 4, tribes=["b"])
    assert board(season, ann)["totals"] == {ann: 1, sam: 2}  # Ann's second call, Tala, won the first, not this one
    spoiler.set_episode(season, H, 1, 5)
    assert board(season, ann)["totals"] == {ann: 1, sam: 2}


def test_a_fire_making_vote_without_a_pick_step_was_for_who_goes_home(season, pair):
    ann, sam = pair
    at(season, 4)
    no_reward(season, 4)
    game.set_curveballs(season, H, 1, 4, nobody_home=True)
    for who in pair:
        pick(season, who, "immunity", "a", episode=4)
    fin(season, "immunity", 4, tribes=["a"])
    # the fire-making of before the pick step existed: just the one step, asked as who goes home
    state = game._episode_state(season, H, 1, 4)
    state["extra"] = ["fire"]
    state["opened"] = [*state["opened"], "fire"]
    game._save_state(season, H, 1, 4, state)
    season.commit()
    pick(season, ann, "fire", "Dee Delta", episode=4)
    pick(season, sam, "fire", "Eli Eps", episode=4)
    fin(season, "fire", 4, people=["Dee Delta"])  # Dee went home
    assert board(season, ann)["totals"] == {ann: 2, sam: 1}  # right only for naming the one who left


def two_winners(conn, steps, episode=4):
    game.set_curveballs(conn, H, 1, episode, two_winners=steps)


def pick_two(conn, who, first, second, step="immunity", episode=4):
    game.vote(conn, H, who, 1, episode, step, {"people": [key(conn, first), key(conn, second)]})


@pytest.fixture
def necklaces(season, pair):
    """Episode 4 with no reward challenge, where two players win the Immunity Challenge."""
    at(season, 4)
    no_reward(season, 4)
    game.set_curveballs(season, H, 1, 4, nobody_home=True)
    two_winners(season, ["immunity"])
    return pair


def test_an_immunity_challenge_won_by_two_players_takes_two_picks_from_each_person(season, necklaces):
    ann, sam = necklaces
    data = board(season, ann)
    assert step(data, "immunity")["two"] is True
    refused("two_needed", lambda: pick(season, ann, "immunity", "Dee Delta", episode=4))
    refused("not_offered", lambda: pick(season, ann, "immunity", "a", episode=4))
    refused("not_offered", lambda: pick_two(season, ann, "Dee Delta", "Dee Delta"))
    refused("not_offered", lambda: game.vote(season, H, ann, 1, 4, "immunity", {"people": ["nobody", key(season, "Eli Eps")]}))
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    assert board(season, ann)["votes"]["immunity"] == {ann: {
        "kind": "people", "key": key(season, "Dee Delta"), "keys": [key(season, "Dee Delta"), key(season, "Eli Eps")],
        "label": "Dee Delta and Eli Eps"}}
    assert board(season, sam)["votes"]["immunity"] == {}  # sealed until Sam locks too
    pick_two(season, ann, "Ann Alpha", "Eli Eps")  # a vote can be changed until everyone has locked


def test_a_vote_for_two_players_is_right_when_either_wins_and_each_pick_is_marked(season, necklaces):
    ann, sam = necklaces
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    pick_two(season, sam, "Ann Alpha", "Eli Eps")
    fin(season, "immunity", 4, people=["Eli Eps", "Dee Delta"])
    data = board(season, ann)
    live = data["history"][0]
    assert live["immunity"] == ["Dee Delta", "Eli Eps"]
    assert live["votes"][ann]["immunity"] == {
        "label": "Dee Delta and Eli Eps", "right": True,
        "picks": [{"label": "Dee Delta", "right": True}, {"label": "Eli Eps", "right": True}]}
    assert live["votes"][sam]["immunity"]["right"] is True
    assert live["votes"][sam]["immunity"]["picks"] == [{"label": "Ann Alpha", "right": False}, {"label": "Eli Eps", "right": True}]
    assert data["totals"] == {ann: 1, sam: 1} and data["kinds"][sam]["immunity"] == {"right": 1, "cast": 1}


def test_a_vote_for_two_players_is_wrong_when_neither_wins(season, necklaces):
    ann, sam = necklaces
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    pick_two(season, sam, "Ann Alpha", "Eli Eps")
    fin(season, "immunity", 4, people=["Dee Delta", "Ann Alpha"])
    assert board(season, ann)["totals"] == {ann: 1, sam: 1}
    pick_two_votes = board(season, ann)["history"][0]["votes"]
    assert pick_two_votes[ann]["immunity"]["picks"] == [{"label": "Dee Delta", "right": True}, {"label": "Eli Eps", "right": False}]
    spoiler.set_episode(season, H, 1, 5)
    assert board(season, ann)["totals"] == {ann: 1, sam: 1}


def test_two_winners_must_be_two_players_when_the_result_is_typed_in(season, necklaces):
    ann, sam = necklaces
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    pick_two(season, sam, "Ann Alpha", "Eli Eps")
    refused("not_offered", lambda: fin(season, "immunity", 4, people=["Eli Eps"]))
    refused("not_offered", lambda: fin(season, "immunity", 4, tribes=["a"]))
    refused("not_offered", lambda: fin(season, "immunity", 4, people=["Eli Eps", "Dee Delta", "Ann Alpha"]))
    fin(season, "immunity", 4, people=["Eli Eps", "Ann Alpha"])


def test_the_two_winners_switch_is_for_immunity_steps_that_nobody_has_voted_in(season, necklaces):
    ann, sam = necklaces
    refused("no_such_step", lambda: two_winners(season, ["tribal"]))
    refused("no_such_step", lambda: two_winners(season, ["immunity2"]))
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    refused("has_votes", lambda: two_winners(season, []))
    two_winners(season, ["immunity"])  # leaving it as it is changes nothing
    assert step(board(season, ann), "immunity")["two"] is True


def test_with_one_winner_a_vote_still_names_one_choice_and_two_picks_are_refused(season, pair):
    ann, sam = pair
    no_reward(season)
    refused("not_offered", lambda: pick_two(season, ann, "Ann Alpha", "Dee Delta", episode=2))
    two_winners(season, ["immunity"], episode=2)
    two_winners(season, [], episode=2)
    assert step(board(season, ann), "immunity")["two"] is False
    refused("not_offered", lambda: pick_two(season, ann, "Ann Alpha", "Dee Delta", episode=2))
    pick(season, ann, "immunity", "Dee Delta")


def test_taking_back_an_added_immunity_challenge_takes_its_two_winners_switch_with_it(season, pair):
    no_reward(season)
    game.set_curveballs(season, H, 1, 2, add="immunity")
    two_winners(season, ["immunity2"], episode=2)
    assert step(board(season, pair[0]), "immunity2")["two"] is True
    game.set_curveballs(season, H, 1, 2, remove_last=True)
    game.set_curveballs(season, H, 1, 2, add="immunity")
    assert step(board(season, pair[0]), "immunity2")["two"] is False


def test_a_vote_for_two_is_not_offered_players_who_are_safe_or_gone(season, necklaces):
    ann, sam = necklaces
    refused("not_offered", lambda: pick_two(season, ann, "Ben Beta", "Eli Eps"))  # went home at episode 2


def test_a_step_the_data_covers_shows_its_result_and_who_got_points_before_it_is_finished(season, pair):
    ann, sam = pair
    pick(season, ann, "reward", "b")
    assert step(board(season, ann), "reward")["preview"] is None  # nobody is told while a vote is still to come
    pick(season, sam, "reward", "a")
    got = step(board(season, ann), "reward")["preview"]
    assert got == {"result": ["Moku"], "calls": {ann: {"label": "Moku", "right": True},
                                                 sam: {"label": "Tala", "right": False}}}
    assert board(season, ann)["totals"] == {ann: 0, sam: 0}  # scored only when it is finished
    fin(season, "reward")
    assert step(board(season, ann), "reward")["preview"] is None  # finished: it is in the score now
    assert board(season, ann)["totals"] == {ann: 1, sam: 0}


def test_a_step_the_data_does_not_cover_has_no_preview(season, necklaces):
    ann, sam = necklaces
    pick_two(season, ann, "Dee Delta", "Eli Eps")
    pick_two(season, sam, "Ann Alpha", "Eli Eps")
    data = board(season, ann)
    assert step(data, "immunity")["known"] is False and step(data, "immunity")["preview"] is None


def test_a_preview_of_two_winners_marks_each_pick(season, pair):
    ann, sam = pair
    no_reward(season)
    pick(season, ann, "immunity", "a")
    pick(season, sam, "immunity", "b")
    got = step(board(season, ann), "immunity")["preview"]
    assert got["result"] == ["Tala"] and got["calls"][ann]["right"] is True and got["calls"][sam]["right"] is False
