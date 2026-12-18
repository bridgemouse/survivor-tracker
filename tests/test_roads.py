import json

import pytest
from fastapi.testclient import TestClient

from conftest import OWNER

from survivor_tracker import api, db, spoiler

# Seasons: 1-3 ordinary, 4 returnees, 5 winners-only (cast locked), 6 later.
CASTS = {
    1: {"Ann": 1, "Bo": 2, "Cy": 3},
    2: {"Dee": 1, "Ann": 2, "Eve": 3},
    3: {"Fay": 1, "Bo": 2, "Gil": 3},
    4: {"Ann": 1, "Bo": 2, "Hal": 3},
    5: {"Ann": 2, "Dee": 1, "Fay": 3},
    6: {"Ann": 1, "Ivy": 2},
}


@pytest.fixture
def world(conn):
    ids = {}
    for number, cast in CASTS.items():
        themes = ["returnee"] if number in (4, 5) else []
        conn.execute("INSERT INTO seasons (number, title, themes, cast_reveals_winners) VALUES (?, ?, ?, ?)",
                     (number, f"T{number}", json.dumps(themes), 1 if number == 5 else 0))
        db.ensure_watch_status(conn, number)
        for name, place in cast.items():
            if name not in ids:
                ids[name] = conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name)).lastrowid
            aid = conn.execute("INSERT INTO appearances (season_number, person_id) VALUES (?, ?)", (number, ids[name])).lastrowid
            conn.execute("INSERT INTO placements VALUES (?, ?)", (aid, place))
    conn.commit()
    return conn


def road(conn, target):
    return next(r for r in spoiler.roads(conn, 1) if r["season"]["number"] == target)


def numbers(r):
    return [s["number"] for s in r["seasons"]]


def test_winners_road_lists_only_earlier_seasons_its_players_won(world):
    # Ann won 1 and 4, Dee won 2, Fay won 3. Season 5 itself and season 6 never count.
    assert numbers(road(world, 5)) == [1, 2, 3, 4]
    world.execute("UPDATE placements SET finish_position = 2 WHERE appearance_id IN "
                  "(SELECT a.id FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = 'Fay')")
    # Fay no longer won season 3; playing in it is not enough
    assert numbers(road(world, 5)) == [1, 2, 4]


def test_returnee_road_lists_every_earlier_season_played(world):
    assert numbers(road(world, 4)) == [1, 2, 3]


def test_roads_report_progress_and_carry_no_names_or_outcomes(world):
    db.set_status(world, 1, "watched")
    db.set_status(world, 2, "in_progress")
    r = road(world, 5)
    assert (r["watched"], r["total"]) == (1, 4)
    assert [s["status"] for s in r["seasons"]] == ["watched", "in_progress", "unwatched", "unwatched"]
    blob = json.dumps(spoiler.roads(world, 1))
    for word in ("Ann", "Dee", "Fay", "Bo", "person", "finish", "winner"):
        assert word not in blob.replace('"winners"', ""), word
    assert set(r) == {"season", "kind", "seasons", "watched", "total"}


def test_winners_road_comes_first_and_empty_roads_are_left_out(world):
    assert [r["season"]["number"] for r in spoiler.roads(world, 1)] == [5, 4]
    world.execute("DELETE FROM placements")
    assert [r["season"]["number"] for r in spoiler.roads(world, 1)] == [4]


def test_roads_route(tmp_path):
    client = TestClient(api.create_app(tmp_path / "t.db", tmp_path / "img", runner=lambda: {}), headers=OWNER)
    assert client.get("/api/roads").json() == []
    assert client.get("/api/roads").headers["cache-control"] == "no-store"
