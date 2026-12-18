"""What one household has watched must never show results to another."""
import json

import pytest
from episode_helpers import at, make_season

from survivor_tracker import db, spoiler, viewers

MINE, THEIRS = 1, 2


@pytest.fixture
def two(seeded):
    """The first household has watched both seasons; a second one has watched nothing."""
    viewers.add(seeded, "Ann", None)
    assert viewers.add(seeded, "Robin", None)["household_id"] == THEIRS
    db.set_status(seeded, 1, "watched")
    db.set_status(seeded, 2, "watched")
    return seeded


def wikitext(person_id, wiki_title):
    return "A castaway.\n==Trivia==\n* Won it all in the end.\n"


def key_of(conn, name):
    return conn.execute("SELECT key FROM people WHERE name = ?", (name,)).fetchone()["key"]


def test_the_season_list_shows_each_household_its_own(two):
    assert [s["status"] for s in spoiler.list_seasons(two, MINE)] == ["watched", "watched"]
    theirs = spoiler.list_seasons(two, THEIRS)
    assert [s["status"] for s in theirs] == ["unwatched", "unwatched"]
    assert not any("winner_name" in s or "winner_image" in s for s in theirs)
    assert spoiler.season_summary(two, THEIRS, 1)["status"] == "unwatched"


def test_the_cast_has_no_places_and_the_returnee_season_stays_locked(two):
    season = spoiler.get_season(two, THEIRS, 1)
    assert [c["name"] for c in season["cast"]] == ["Alice", "Bob", "Cara"]
    assert not any("finish_position" in c or c["other_watched_seasons"] for c in season["cast"])
    assert spoiler.get_season(two, THEIRS, 2)["cast"] == []
    assert len(spoiler.get_season(two, MINE, 2)["cast"]) == 3


def test_search_and_roads_follow_the_asking_household(two):
    assert spoiler.search_people(two, THEIRS, "Al")[0]["watched_seasons"] == []
    assert len(spoiler.search_people(two, MINE, "Al")[0]["watched_seasons"]) == 1
    assert spoiler.search_people(two, THEIRS, "Dan") == []  # only in the locked season
    assert all(road["watched"] == 0 for road in spoiler.roads(two, THEIRS))


def test_bios_and_photos_follow_the_asking_household(two):
    bob = key_of(two, "Bob")
    mine = spoiler.get_bio(two, MINE, bob, 1, wikitext)
    theirs = spoiler.get_bio(two, THEIRS, bob, 1, wikitext)
    assert not mine["bio"]["more_hidden"]
    assert theirs["bio"]["more_hidden"] and "Won it all" not in json.dumps(theirs)
    assert spoiler.get_bio(two, THEIRS, key_of(two, "Dan"), 2, wikitext) is None
    assert spoiler.viewable_appearance(two, THEIRS, key_of(two, "Dan"), 2) is None
    assert spoiler.viewable_appearance(two, MINE, key_of(two, "Dan"), 2) is not None


def test_each_household_is_at_its_own_episode(two):
    make_season(two, number=5, status="unwatched")
    db.set_status(two, 5, "in_progress", household=THEIRS)
    db.set_status(two, 5, "in_progress", household=MINE)
    at(two, 4, number=5)
    assert spoiler.whos_who(two, MINE, 5)["episode"] == 4
    assert spoiler.whos_who(two, THEIRS, 5)["episode"] == 1
    assert spoiler.whos_who(two, THEIRS, 5)["out"] == []
    assert spoiler.story(two, THEIRS, 5)["entries"] == []
    assert spoiler.scores(two, THEIRS, 5)["episode"] == 1
    assert spoiler.set_episode(two, THEIRS, 5, 2)["episode"] == 2
    assert spoiler.whos_who(two, MINE, 5)["episode"] == 4


@pytest.mark.parametrize("read", [spoiler.whos_who, spoiler.story, spoiler.scores])
def test_episode_views_refuse_a_household_not_watching(two, read):
    make_season(two, number=5, status="in_progress")
    with pytest.raises(spoiler.EpisodeError):
        read(two, THEIRS, 5)
