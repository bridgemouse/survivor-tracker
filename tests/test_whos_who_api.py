import pytest
from episode_helpers import make_season
from fastapi.testclient import TestClient

from conftest import OWNER

from survivor_tracker import api, db


@pytest.fixture
def client(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    make_season(conn)
    conn.close()
    return TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}), headers=OWNER)


def test_get_whos_who_at_the_start(client):
    body = client.get("/api/seasons/1/whos-who").json()
    assert body["episode"] == 1 and body["data"] == "ready"
    assert [t["name"] for t in body["tribes"]] == ["Moku", "Tala"]
    assert body["out"] == []


def test_finishing_an_episode_moves_the_roster(client):
    assert client.put("/api/seasons/1/episode", json={"episode": 2}).json() == {"episode": 2, "season_complete": False}
    client.put("/api/seasons/1/episode", json={"episode": 3})
    body = client.get("/api/seasons/1/whos-who").json()
    assert body["episode"] == 3
    assert [m["name"] for m in body["out"]] == ["Ben Beta"]


def test_skipping_ahead_needs_confirm(client):
    r = client.put("/api/seasons/1/episode", json={"episode": 5})
    assert r.status_code == 409 and r.json()["detail"] == "confirm_required"
    r = client.put("/api/seasons/1/episode", json={"episode": 5, "confirm": True})
    assert r.status_code == 200 and r.json()["episode"] == 5


def test_an_episode_that_does_not_exist_is_422(client):
    r = client.put("/api/seasons/1/episode", json={"episode": 99, "confirm": True})
    assert r.status_code == 422 and r.json()["detail"] == "no_such_episode"


def test_the_last_episode_completes_the_season(client):
    client.put("/api/seasons/1/episode", json={"episode": 6, "confirm": True})
    r = client.put("/api/seasons/1/episode", json={"episode": 7})
    assert r.json() == {"episode": 6, "season_complete": True}


def test_unknown_season_is_404(client):
    assert client.get("/api/seasons/9/whos-who").status_code == 404
    assert client.put("/api/seasons/9/episode", json={"episode": 2}).status_code == 404


def test_a_season_not_in_progress_is_409(client):
    client.put("/api/seasons/1/status", json={"status": "unwatched"})
    r = client.get("/api/seasons/1/whos-who")
    assert r.status_code == 409 and r.json()["detail"] == "not_in_progress"
    assert client.put("/api/seasons/1/episode", json={"episode": 2}).status_code == 409


def test_responses_are_not_cached(client):
    assert client.get("/api/seasons/1/whos-who").headers["cache-control"] == "no-store"


def test_a_locked_season_is_409(tmp_path):
    path = tmp_path / "locked.db"
    conn = db.connect(path)
    db.init(conn)
    make_season(conn)
    conn.execute("UPDATE seasons SET cast_reveals_winners = 1 WHERE number = 1")
    conn.commit()
    conn.close()
    c = TestClient(api.create_app(path, tmp_path / "images", runner=lambda: {}), headers=OWNER)
    for what in ("whos-who", "story", "scores"):
        response = c.get(f"/api/seasons/1/{what}")
        assert response.status_code == 409 and response.json()["detail"] == "locked", what
