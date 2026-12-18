"""Who is asking: the "Who are you?" endpoints, and what each household may do."""
import pytest
from conftest import META, OWNER, FakeWiki
from fastapi.testclient import TestClient

from survivor_tracker import api, db, scrape

GATED = [
    ("get", "/api/seasons"), ("get", "/api/seasons/1"), ("put", "/api/seasons/1/status"),
    ("get", "/api/seasons/1/whos-who"), ("get", "/api/seasons/1/story"), ("get", "/api/seasons/1/scores"),
    ("put", "/api/seasons/1/episode"), ("get", "/api/roads"), ("get", "/api/search?q=al"),
    ("get", "/api/people/x/bio?season=1"), ("get", "/api/people/x/photo?season=1"),
    ("post", "/api/refresh"), ("post", "/api/refresh/current"), ("get", "/api/refresh/status"),
    ("delete", "/api/viewers/1"),
]
BODY = {"put": {"json": {"status": "watched", "episode": 1}}, "post": {"json": {}}}


@pytest.fixture
def app(tmp_path):
    path = tmp_path / "t.db"
    conn = db.connect(path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    conn.close()
    return api.create_app(path, tmp_path / "images", runner=lambda: {}, current_runner=lambda force: {})


def visitor(app):
    return TestClient(app)


def signed_in(app, name, join=None):
    client = visitor(app)
    res = client.post("/api/session", json={"name": name, "join": join})
    assert res.status_code == 201, res.text
    return client


def statuses(client):
    return [s["status"] for s in client.get("/api/seasons").json()]


@pytest.mark.parametrize("method, path", GATED)
def test_nothing_is_answered_until_the_device_says_who_it_is(app, method, path):
    assert visitor(app).request(method.upper(), path, **BODY.get(method, {})).status_code == 401


def test_the_health_check_and_the_session_stay_open(app):
    client = visitor(app)
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/session").json() == {"viewer": None, "households": []}


def test_the_first_person_is_remembered_and_runs_the_first_household(app):
    client = signed_in(app, "Ann")
    session = client.get("/api/session").json()
    assert session["viewer"] == {"id": 1, "name": "Ann", "household_id": 1, "admin": True}
    assert session["households"] == [{"id": 1, "viewers": [{"id": 1, "name": "Ann", "owner": True}]}]
    assert client.get("/api/seasons").status_code == 200


def test_the_cookie_is_kept_from_scripts_and_other_sites(app):
    res = visitor(app).post("/api/session", json={"name": "Ann", "join": None})
    cookie = res.headers["set-cookie"].lower()
    for part in ("viewer=1", "httponly", "samesite=lax", "max-age=31536000", "path=/"):
        assert part in cookie
    assert "secure" not in cookie  # the app is also served over plain http


def test_each_visit_keeps_the_cookie_alive(app):
    client = signed_in(app, "Ann")
    assert "viewer=1" in client.get("/api/session").headers["set-cookie"]


def test_an_existing_name_can_be_picked_again(app):
    signed_in(app, "Ann")
    other = visitor(app)
    assert other.post("/api/session", json={"viewer_id": 1}).status_code == 200
    assert other.get("/api/session").json()["viewer"]["name"] == "Ann"
    assert other.post("/api/session", json={"viewer_id": 99}).status_code == 404


@pytest.mark.parametrize("body, status, detail", [
    ({"name": " ann "}, 409, "name_taken"), ({"name": " "}, 422, "bad_name"),
    ({"name": "Ben", "join": 99}, 404, "no_such_household"), ({}, 422, "bad_name"),
])
def test_a_name_that_will_not_do_is_refused(app, body, status, detail):
    signed_in(app, "Ann")
    res = visitor(app).post("/api/session", json=body)
    assert (res.status_code, res.json()["detail"]) == (status, detail)


def test_only_json_can_sign_in(app):
    res = visitor(app).post("/api/session", content='{"name": "Ann"}', headers={"Content-Type": "text/plain"})
    assert res.status_code == 415


def test_households_keep_separate_lists_and_partners_share_one(app):
    ann = signed_in(app, "Ann")
    robin = signed_in(app, "Robin")
    sam = signed_in(app, "Sam", join=robin.get("/api/session").json()["viewer"]["household_id"])
    assert ann.put("/api/seasons/1/status", json={"status": "watched"}).status_code == 200
    assert robin.put("/api/seasons/2/status", json={"status": "in_progress"}).status_code == 200
    assert statuses(ann) == ["watched", "unwatched"]
    assert statuses(robin) == statuses(sam) == ["unwatched", "in_progress"]
    assert not any("winner_name" in s for s in robin.get("/api/seasons").json())


def test_only_the_first_household_looks_after_the_data_and_the_people(app):
    ann = signed_in(app, "Ann")
    robin = signed_in(app, "Robin")
    assert robin.get("/api/session").json()["viewer"]["admin"] is False
    for method, path in (("POST", "/api/refresh"), ("POST", "/api/refresh/current"), ("GET", "/api/refresh/status"),
                         ("DELETE", "/api/viewers/1")):
        assert robin.request(method, path, **BODY.get(method.lower(), {})).status_code == 403
    assert ann.get("/api/refresh/status").status_code == 200


def test_removing_someone_signs_their_device_out(app):
    ann = signed_in(app, "Ann")
    robin = signed_in(app, "Robin")
    assert ann.delete("/api/viewers/2").status_code == 200
    assert robin.get("/api/seasons").status_code == 401
    assert robin.get("/api/session").json()["viewer"] is None
    assert ann.delete("/api/viewers/2").status_code == 404


def test_you_cannot_remove_yourself(app):
    ann = signed_in(app, "Ann")
    res = ann.delete("/api/viewers/1")
    assert (res.status_code, res.json()["detail"]) == (409, "not_yourself")


def test_switching_person_forgets_the_device(app):
    client = signed_in(app, "Ann")
    assert client.delete("/api/session").status_code == 200
    assert client.get("/api/seasons").status_code == 401


def test_the_tools_header_speaks_for_the_first_household_only(app):
    assert TestClient(app, headers=OWNER).get("/api/seasons").status_code == 200
    for value in ("2", "0", "x"):
        assert TestClient(app, headers={"X-Household": value}).get("/api/seasons").status_code == 401


@pytest.mark.parametrize("value", ["abc", "-1", "99999999999999999999"])
def test_a_nonsense_cookie_is_just_a_stranger(app, value):
    client = TestClient(app, cookies={"viewer": value})
    assert client.get("/api/seasons").status_code == 401
    assert client.get("/api/session").json()["viewer"] is None


def test_nobody_can_remove_the_owner(app):
    signed_in(app, "Ann")
    partner = signed_in(app, "Sam", join=1)
    for client in (partner, TestClient(app, headers=OWNER)):
        res = client.delete("/api/viewers/1")
        assert (res.status_code, res.json()["detail"]) == (409, "owner")
    assert partner.get("/api/refresh/status").status_code == 200  # still sharing the admin tools
