import json
import time

import pytest
from fastapi.testclient import TestClient

from survivor_tracker import api, db, scrape
from conftest import OWNER, FakeWiki, META

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def leaks(text):
    text = text.lower().replace("cast_reveals_winners", "")
    return any(w in text for w in FORBIDDEN)


@pytest.fixture
def client(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    conn.close()
    app = api.create_app(db_path, tmp_path / "images", runner=lambda: {"seasons": 2, "people": 0, "images": 0})
    return TestClient(app, headers=OWNER)


def test_list_seasons_and_filters(client):
    assert [s["number"] for s in client.get("/api/seasons").json()] == [1, 2]
    assert [s["number"] for s in client.get("/api/seasons?theme=returnee").json()] == [2]
    assert [s["number"] for s in client.get("/api/seasons?from=2").json()] == [2]
    assert client.get("/api/seasons?status=bogus").status_code == 422


def test_get_season_unwatched_has_no_outcomes(client):
    assert not leaks(client.get("/api/seasons/1").text)


def test_get_season_404(client):
    assert client.get("/api/seasons/99").status_code == 404


def test_set_status_reveals_winner_and_can_hide_again(client):
    r = client.put("/api/seasons/1/status", json={"status": "watched"})
    assert r.status_code == 200 and r.json()["status"] == "watched"
    cast = client.get("/api/seasons/1").json()["cast"]
    assert cast[0]["name"] == "Alice" and cast[0]["is_winner"] is True
    client.put("/api/seasons/1/status", json={"status": "unwatched"})
    assert not leaks(client.get("/api/seasons/1").text)


def test_set_status_validation(client):
    assert client.put("/api/seasons/1/status", json={"status": "bogus"}).status_code == 422
    assert client.put("/api/seasons/99/status", json={"status": "watched"}).status_code == 404


def test_search(client):
    r = client.get("/api/search?q=bob").json()
    assert [p["name"] for p in r] == ["Bob"]
    assert client.get("/api/search?q=dan").json() == []


def test_refresh_flow_is_counts_only(client):
    assert client.post("/api/refresh", json={}).status_code == 202
    for _ in range(50):
        status = client.get("/api/refresh/status").json()
        if status["state"] != "running":
            break
        time.sleep(0.05)
    assert status["state"] == "done"
    assert status["summary"] == {"seasons": 2, "people": 0, "images": 0}
    assert "last_refresh_at" in status


def test_images_served(client, tmp_path):
    (tmp_path / "images").mkdir(exist_ok=True)
    (tmp_path / "images" / "x.jpg").write_bytes(b"IMG")
    assert client.get("/img/x.jpg").content == b"IMG"


def test_refresh_status_endpoint_does_not_leak_wiki_error_text(tmp_path):
    import httpx
    db_path = tmp_path / "t.db"
    request = httpx.Request("GET", "https://wiki.test/api.php?titles=Alice%7CBob")
    err = httpx.HTTPStatusError(f"boom {request.url}", request=request,
                                response=httpx.Response(500, request=request))

    def boom():
        raise err
    c = TestClient(api.create_app(db_path, tmp_path / "images", runner=boom), headers=OWNER)
    assert c.post("/api/refresh", json={}).status_code == 202
    for _ in range(200):
        body = c.get("/api/refresh/status")
        if body.json()["state"] != "running":
            break
        time.sleep(0.01)
    assert body.json()["state"] == "failed"
    assert "Alice" not in body.text and "Bob" not in body.text


def test_default_runner_wires_progress_into_status(tmp_path, monkeypatch):
    import threading
    gate = threading.Event()

    def fake_run_default(db_path, images_dir, meta_path, progress=None):
        progress("season 12")
        gate.wait(5)
        return {"seasons": 12, "people": 0, "images": 0}
    monkeypatch.setattr(api.scrape, "run_default", fake_run_default)
    c = TestClient(api.create_app(tmp_path / "t.db", tmp_path / "images"), headers=OWNER)
    assert c.post("/api/refresh", json={}).status_code == 202
    for _ in range(200):
        body = c.get("/api/refresh/status").json()
        if body.get("progress"):
            break
        time.sleep(0.01)
    assert body["state"] == "running" and body["progress"] == "season 12"
    gate.set()


def test_api_responses_are_no_store(client):
    for path in ("/api/seasons", "/api/seasons/1", "/api/seasons/99", "/api/search?q=bob", "/api/refresh/status"):
        assert client.get(path).headers.get("cache-control") == "no-store", path
    assert client.put("/api/seasons/1/status", json={"status": "unwatched"}).headers["cache-control"] == "no-store"


def test_non_api_paths_are_not_forced_no_store(client):
    assert client.get("/healthz").headers.get("cache-control") != "no-store"


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}


from conftest import BioWiki


@pytest.fixture
def bio_client(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    conn.close()
    return TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}, wiki=BioWiki()), headers=OWNER)


def season1_key(client, name):
    cast = client.get("/api/seasons/1").json()["cast"]
    return next(c["person_key"] for c in cast if c["name"] == name)


def test_bio_route_returns_facts_and_gates_the_bio(bio_client):
    key = season1_key(bio_client, "Alice")
    r = bio_client.get(f"/api/people/{key}/bio?season=1")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["facts"]["birthdate"] == "1990-05-17"
    assert body["bio"]["sections"] == [] and body["bio"]["more_hidden"] is True
    assert "LEAD-ALICE" not in r.text


def test_bio_route_reveal_flag(bio_client):
    key = season1_key(bio_client, "Alice")
    body = bio_client.get(f"/api/people/{key}/bio?season=1&reveal=1").json()
    assert len(body["bio"]["sections"]) == 5 and body["revealed"] is True


def test_bio_route_follows_watch_status(bio_client):
    key = season1_key(bio_client, "Alice")
    bio_client.put("/api/seasons/1/status", json={"status": "watched"})
    assert bio_client.get(f"/api/people/{key}/bio?season=1").json()["bio"]["more_hidden"] is False
    bio_client.put("/api/seasons/1/status", json={"status": "unwatched"})
    assert bio_client.get(f"/api/people/{key}/bio?season=1").json()["bio"]["sections"] == []


def test_bio_route_errors(bio_client):
    key = season1_key(bio_client, "Alice")
    assert bio_client.get(f"/api/people/{key}/bio").status_code == 422
    assert bio_client.get("/api/people/nope/bio?season=1").status_code == 404
    assert bio_client.get(f"/api/people/{key}/bio?season=2").status_code == 404


def test_bio_route_survives_wiki_failure(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    conn.close()
    client = TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}, wiki=BioWiki(fail=True)), headers=OWNER)
    key = season1_key(client, "Alice")
    body = client.get(f"/api/people/{key}/bio?season=1").json()
    assert body["bio"]["available"] is False and body["facts"]["age_when_aired"] == 30


def test_refresh_rejects_requests_a_foreign_page_could_send(client):
    assert client.post("/api/refresh").status_code == 415
    assert client.post("/api/refresh", content="x", headers={"Content-Type": "text/plain"}).status_code == 415


def test_security_headers_and_no_public_api_docs(client):
    r = client.get("/api/seasons")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def current_client(tmp_path, runner):
    return TestClient(api.create_app(tmp_path / "c.db", tmp_path / "images", current_runner=runner), headers=OWNER)


def test_updating_the_current_season_runs_the_forced_update(tmp_path):
    forced = []
    c = current_client(tmp_path, lambda force: forced.append(force) or {"mode": "current"})
    assert c.post("/api/refresh/current", content="x").status_code == 415
    assert c.post("/api/refresh/current", json={}).status_code == 202
    for _ in range(200):
        if c.get("/api/refresh/status").json()["state"] == "done":
            break
        time.sleep(0.01)
    assert forced == [True]
    assert c.get("/api/refresh/status").json()["current"] is None


def test_the_daily_check_is_not_forced(tmp_path):
    forced = []
    app = api.create_app(tmp_path / "c.db", tmp_path / "images", current_runner=lambda force: forced.append(force) or {})
    conn = db.connect(tmp_path / "c.db")
    conn.execute("INSERT INTO seasons (number, title) VALUES (1, 'Coral')")
    conn.commit()
    app.state.check_current()
    for _ in range(200):
        if forced:
            break
        time.sleep(0.01)
    assert forced == [False]


def test_the_daily_check_does_nothing_on_an_empty_install(tmp_path):
    forced = []
    app = api.create_app(tmp_path / "c.db", tmp_path / "images", current_runner=lambda force: forced.append(force) or {})
    app.state.check_current()
    time.sleep(0.05)
    assert forced == [] and TestClient(app, headers=OWNER).get("/api/refresh/status").json()["state"] == "idle"
