"""The game over HTTP: who may play, and what each kind of visitor gets back."""
import pytest
from conftest import OWNER
from episode_helpers import at, make_season
from fastapi.testclient import TestClient

from survivor_tracker import api, db


@pytest.fixture
def app(tmp_path):
    path = tmp_path / "t.db"
    conn = db.connect(path)
    db.init(conn)
    make_season(conn)
    conn.execute("DELETE FROM episodes WHERE number > 3")
    conn.execute("UPDATE episode_data_status SET complete = 0")
    for episode, tribe in ((1, "b"), (2, "a"), (3, "a")):
        conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key) VALUES (1, ?, 'immunity', ?)",
                     (episode, tribe))
    conn.commit()
    at(conn, 2)
    conn.close()
    return api.create_app(path, tmp_path / "images", runner=lambda: {})


def signed_in(app, name, join=None):
    client = TestClient(app)
    assert client.post("/api/session", json={"name": name, "join": join}).status_code == 201
    return client


def people(client):
    return {p["name"]: p["person_key"] for t in client.get("/api/seasons/1/game").json()["tribes"] for p in t["members"]}


def vote(client, step="immunity", choice=None, episode=2):
    return client.put("/api/seasons/1/vote", json={"episode": episode, "step": step, "choice": choice or {"tribe": "a"}})


def skip_reward(client, episode=2):
    return client.put("/api/seasons/1/steps", json={"episode": episode, "no_reward": True})


def test_a_step_is_sealed_from_a_partner_until_they_lock(app):
    ann, sam = signed_in(app, "Ann"), signed_in(app, "Sam", join=1)
    skip_reward(ann)
    res = vote(ann)
    assert res.status_code == 200 and res.json()["steps"][0]["locked"] == [1]
    seen = sam.get("/api/seasons/1/game")
    assert seen.json()["votes"]["immunity"] == {} and seen.headers["cache-control"] == "no-store"
    assert set(vote(sam).json()["votes"]["immunity"]) == {"1", "2"}


def test_steps_open_one_at_a_time_and_curveballs_change_them(app):
    ann = signed_in(app, "Ann")
    res = vote(ann)
    assert (res.status_code, res.json()["detail"]) == (409, "not_ready")  # the reward challenge comes first
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "add": "tribal"})
    assert [s["key"] for s in res.json()["steps"]] == ["reward", "immunity", "tribal", "tribal2"]
    assert res.json()["flags"] == {"no_reward": False, "nobody_home": False, "extra": ["tribal2"]}
    finish = lambda step, **body: ann.put("/api/seasons/1/finish-step", json={"episode": 2, "step": step, **body})
    assert finish("reward").status_code == 409  # the reward is not read yet
    vote(ann, "reward", {"tribe": "b"})
    assert finish("reward").json()["detail"] == "outcome_needed"  # the data has no reward result
    res = finish("reward", tribes=["b"])
    assert res.status_code == 200 and [s["opened"] for s in res.json()["steps"]] == [True, True, False, False]
    assert res.json()["steps"][0]["done"] is True and res.json()["steps"][0]["result"] == ["Moku"]
    assert finish("reward", tribes=["b"]).json()["detail"] == "already_done"
    res = skip_reward(ann)
    assert [s["key"] for s in res.json()["steps"]] == ["immunity", "tribal", "tribal2"]


def test_a_result_is_typed_in_and_scored(app):
    ann = signed_in(app, "Ann")
    ann.put("/api/seasons/1/episode", json={"episode": 4, "confirm": True})
    skip_reward(ann, 4)
    assert vote(ann, episode=4).status_code == 200
    res = ann.put("/api/seasons/1/finish-step", json={"episode": 4, "step": "immunity"})
    assert (res.status_code, res.json()["detail"]) == (422, "outcome_needed")  # the data has nothing for it
    res = ann.put("/api/seasons/1/finish-step", json={"episode": 4, "step": "immunity", "tribes": ["a"]})
    assert res.status_code == 200 and res.json()["steps"][0]["result"] == ["Tala"]
    assert vote(ann, "tribal", {"person": people(ann)["Dee Delta"]}, episode=4).status_code == 200
    res = ann.put("/api/seasons/1/result", json={"episode": 4, "tribes": ["a"], "exits": [people(ann)["Dee Delta"]],
                                                 "reward_tribes": ["b"]})
    data = res.json()
    assert res.status_code == 200 and data["totals"] == {"1": 2} and data["episode"] == 5
    assert data["history"][0]["reward"] == ["Moku"]


@pytest.mark.parametrize("body, status, detail", [
    ({"episode": 3}, 409, "closed"), ({"choice": {"tribe": "z"}}, 422, "not_offered"),
    ({"choice": {}}, 422, "not_offered"), ({"step": "dessert"}, 422, "no_such_step"),
    ({"step": "tribal2"}, 422, "no_such_step"),
])
def test_a_vote_that_will_not_do_is_refused(app, body, status, detail):
    ann = signed_in(app, "Ann")
    skip_reward(ann, 2)
    res = ann.put("/api/seasons/1/vote", json={"episode": 2, "step": "immunity", "choice": {"tribe": "a"}, **body})
    assert (res.status_code, res.json()["detail"]) == (status, detail)


def test_a_result_over_an_official_one_is_refused(app):
    res = signed_in(app, "Ann").put("/api/seasons/1/result", json={"episode": 2, "tribes": ["a"]})
    assert (res.status_code, res.json()["detail"]) == (409, "official")


def test_strangers_get_nothing_and_the_tools_cannot_play(app):
    signed_in(app, "Ann")
    assert TestClient(app).get("/api/seasons/1/game").status_code == 401
    tools = TestClient(app, headers=OWNER)
    assert tools.get("/api/seasons/1/game").json()["me"] is None
    for path, body in (("vote", {"episode": 2, "step": "immunity", "choice": {"tribe": "a"}}),
                       ("result", {"episode": 2, "tribes": ["a"]}), ("steps", {"episode": 2, "no_reward": True}),
                       ("finish-step", {"episode": 2, "step": "reward"})):
        res = tools.put(f"/api/seasons/1/{path}", json=body)
        assert (res.status_code, res.json()["detail"]) == (403, "no_viewer"), path


def test_refusals_follow_the_other_episode_views(app):
    ann = signed_in(app, "Ann")
    assert ann.get("/api/seasons/99/game").status_code == 404
    ann.put("/api/seasons/1/status", json={"status": "unwatched"})
    res = ann.get("/api/seasons/1/game")
    assert (res.status_code, res.json()["detail"]) == (409, "not_in_progress")


def test_an_oversized_result_is_refused(app):
    res = signed_in(app, "Ann").put("/api/seasons/1/result", json={"episode": 2, "tribes": ["a"] * 100})
    assert res.status_code == 422


def test_a_finish_can_be_undone_over_http(app):
    ann = signed_in(app, "Ann")
    ann.put("/api/seasons/1/episode", json={"episode": 3})
    assert ann.get("/api/seasons/1/game").json()["undo"] == {"kind": "undo", "episode": 2}
    res = ann.put("/api/seasons/1/undo", json={})
    assert res.status_code == 200 and res.json()["episode"] == 2 and res.json()["open"] is True
    skip_reward(ann)  # something is played in episode 2, so it is no longer a mistaken finish
    res = ann.put("/api/seasons/1/undo", json={})
    assert (res.status_code, res.json()["detail"]) == (409, "nothing_to_undo")
    tools = TestClient(app, headers=OWNER).put("/api/seasons/1/undo", json={})
    assert (tools.status_code, tools.json()["detail"]) == (403, "no_viewer")


def test_the_steps_of_a_finale_are_added_and_taken_back_over_http(app):
    ann = signed_in(app, "Ann")
    for kind in ("immunity", "fire", "final"):
        res = ann.put("/api/seasons/1/steps", json={"episode": 2, "add": kind})
        assert res.status_code == 200, res.text
    assert res.json()["flags"]["extra"] == ["immunity2", "choice", "fire", "final"]
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "add": "final"})
    assert (res.status_code, res.json()["detail"]) == (409, "already_added")
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "remove_last": True})
    assert res.json()["flags"]["extra"] == ["immunity2", "choice", "fire"]
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "add": "dessert"})
    assert res.status_code == 422


def test_the_overall_score_is_the_household_s_and_needs_a_sign_in(app):
    ann = signed_in(app, "Ann")
    assert TestClient(app).get("/api/score").status_code == 401
    res = ann.get("/api/score")
    assert res.status_code == 200 and res.json()["seasons"] == [] and res.json()["totals"] == {"1": 0}
    assert res.headers["cache-control"] == "no-store"


def test_a_watched_season_is_read_back_over_http_and_cannot_be_moved(app):
    ann = signed_in(app, "Ann")
    ann.put("/api/seasons/1/status", json={"status": "watched"})
    end = ann.get("/api/seasons/1/whos-who")
    assert end.status_code == 200 and end.json()["review"] is True
    early = ann.get("/api/seasons/1/whos-who?episode=1")
    assert early.json()["episode"] == 1 and early.json()["end"] == end.json()["end"]
    assert ann.get("/api/seasons/1/story?episode=2").status_code == 200
    assert ann.get("/api/seasons/1/scores").status_code == 200
    assert ann.get("/api/seasons/1/game").json()["review"] is True
    assert ann.get("/api/seasons/1/whos-who?episode=0").status_code == 422
    moved = ann.put("/api/seasons/1/episode", json={"episode": 2, "confirm": True})
    assert (moved.status_code, moved.json()["detail"]) == (409, "not_in_progress")


def test_the_record_book_counts_only_watched_seasons_unless_a_person_turns_spoilers_off(app):
    ann = signed_in(app, "Ann")
    ann.put("/api/seasons/1/status", json={"status": "watched"})
    on = ann.get("/api/records")
    assert on.status_code == 200 and on.json()["revealed"] is False and on.json()["seasons"] == 1
    assert {r["tab"] for r in on.json()["records"]} == {"players", "votes", "finales", "seasons", "advantages"}
    assert on.headers["cache-control"] == "no-store"
    off = ann.get("/api/records?spoilers=off")
    assert off.status_code == 200 and off.json()["revealed"] is True
    assert ann.get("/api/records?spoilers=maybe").status_code == 422


def test_the_claude_tools_and_strangers_cannot_turn_spoilers_off(app):
    signed_in(app, "Ann")
    assert TestClient(app).get("/api/records").status_code == 401
    tools = TestClient(app, headers=OWNER)
    assert tools.get("/api/records").status_code == 200  # the safe view is fine
    res = tools.get("/api/records?spoilers=off")
    assert (res.status_code, res.json()["detail"]) == (403, "no_viewer")


def test_two_players_winning_immunity_means_two_picks_over_http(app):
    ann, sam = signed_in(app, "Ann"), signed_in(app, "Sam", join=1)
    skip_reward(ann)
    keys = people(ann)
    pair = [keys["Ann Alpha"], keys["Dee Delta"]]
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "two_winners": ["immunity"]})
    assert res.status_code == 200 and [s["two"] for s in res.json()["steps"]] == [True, False]
    res = vote(ann, choice={"person": pair[0]})
    assert (res.status_code, res.json()["detail"]) == (422, "two_needed")
    res = vote(ann, choice={"people": pair})
    assert res.status_code == 200
    assert res.json()["votes"]["immunity"]["1"] == {
        "kind": "people", "key": pair[0], "keys": pair, "label": "Ann Alpha and Dee Delta"}
    assert vote(sam, choice={"people": pair + [keys["Eli Eps"]]}).status_code == 422  # more than two
    res = ann.put("/api/seasons/1/steps", json={"episode": 2, "two_winners": []})
    assert (res.status_code, res.json()["detail"]) == (409, "has_votes")
    assert sam.get("/api/seasons/1/game").json()["votes"]["immunity"] == {}
