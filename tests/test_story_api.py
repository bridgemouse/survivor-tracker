import pytest
from episode_helpers import make_season
from fastapi.testclient import TestClient

from conftest import OWNER

from survivor_tracker import api, db


def build(tmp_path, **season_args):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    make_season(conn, **season_args)
    conn.close()
    return TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}), headers=OWNER)


@pytest.fixture
def client(tmp_path):
    return build(tmp_path)


def test_the_story_is_empty_at_the_start(client):
    assert client.get("/api/seasons/1/story").json() == {"episode": 1, "data": "ready", "waiting": None, "entries": []}


def test_finishing_episodes_adds_entries(client):
    client.put("/api/seasons/1/episode", json={"episode": 2})
    client.put("/api/seasons/1/episode", json={"episode": 3})
    body = client.get("/api/seasons/1/story").json()
    assert body["episode"] == 3
    assert [e["episode"] for e in body["entries"]] == [2]
    item = body["entries"][0]["items"][0]
    assert item["kind"] == "exit" and item["person"]["name"] == "Ben Beta" and item["how"] is None


def test_an_unknown_season_is_404(client):
    response = client.get("/api/seasons/9/story")
    assert response.status_code == 404 and response.json()["detail"] == "season not found"


def test_a_season_not_in_progress_is_409(tmp_path):
    response = build(tmp_path, status="unwatched").get("/api/seasons/1/story")
    assert response.status_code == 409 and response.json()["detail"] == "not_in_progress"


def test_missing_episode_data_gives_an_empty_story(tmp_path):
    body = build(tmp_path, data=None).get("/api/seasons/1/story").json()
    assert body == {"episode": 1, "data": "missing", "entries": []}


def test_responses_are_not_cached(client):
    assert client.get("/api/seasons/1/story").headers["Cache-Control"] == "no-store"
