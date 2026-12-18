import json

import pytest
from conftest import BIO_PAGES

from survivor_tracker import db, spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def leaks(payload):
    """True if outcome words appear. The season flag name cast_reveals_winners is allowed."""
    blob = (payload if isinstance(payload, str) else json.dumps(payload)).lower()
    blob = blob.replace("cast_reveals_winners", "")
    return any(word in blob for word in FORBIDDEN)


def names(cast):
    return [c["name"] for c in cast]


def test_list_seasons_filters(seeded):
    db.set_status(seeded, 1, "watched")
    assert [s["number"] for s in spoiler.list_seasons(seeded, 1)] == [1, 2]
    assert [s["number"] for s in spoiler.list_seasons(seeded, 1, status="watched")] == [1]
    assert [s["number"] for s in spoiler.list_seasons(seeded, 1, theme="returnee")] == [2]
    assert [s["number"] for s in spoiler.list_seasons(seeded, 1, from_=2)] == [2]
    assert [s["number"] for s in spoiler.list_seasons(seeded, 1, to=1)] == [1]


def test_unwatched_cast_is_alphabetical_with_no_outcome_fields(seeded):
    season = spoiler.get_season(seeded, 1, 1)
    assert names(season["cast"]) == ["Alice", "Bob", "Cara"]
    assert not leaks(season)


def test_watched_cast_is_in_finish_order_with_winner_flag(seeded):
    db.set_status(seeded, 1, "watched")
    season = spoiler.get_season(seeded, 1, 1)
    assert names(season["cast"]) == ["Alice", "Bob", "Cara"]
    assert [c["finish_position"] for c in season["cast"]] == [1, 2, 3]
    assert [c["is_winner"] for c in season["cast"]] == [True, False, False]


def test_watched_order_differs_from_alphabetical_when_needed(seeded):
    seeded.execute("UPDATE placements SET finish_position = 3 WHERE appearance_id = "
                   "(SELECT a.id FROM appearances a JOIN people p ON p.id=a.person_id "
                   "WHERE a.season_number=1 AND p.name='Alice')")
    seeded.execute("UPDATE placements SET finish_position = 1 WHERE appearance_id = "
                   "(SELECT a.id FROM appearances a JOIN people p ON p.id=a.person_id "
                   "WHERE a.season_number=1 AND p.name='Cara')")
    seeded.commit()
    db.set_status(seeded, 1, "watched")
    assert names(spoiler.get_season(seeded, 1, 1)["cast"]) == ["Cara", "Bob", "Alice"]


def test_in_progress_never_reveals(seeded):
    db.set_status(seeded, 1, "in_progress")
    assert not leaks(spoiler.get_season(seeded, 1, 1))


def test_cast_reveals_winners_season_is_locked_until_watched(seeded):
    locked = spoiler.get_season(seeded, 1, 2)
    assert locked["locked"] is True and locked["cast"] == []
    db.set_status(seeded, 2, "watched")
    assert spoiler.get_season(seeded, 1, 2)["locked"] is False
    assert len(spoiler.get_season(seeded, 1, 2)["cast"]) == 3


def test_other_seasons_link_only_to_watched(seeded):
    bob = next(c for c in spoiler.get_season(seeded, 1, 1)["cast"] if c["name"] == "Bob")
    assert bob["other_watched_seasons"] == []
    db.set_status(seeded, 2, "watched")
    bob = next(c for c in spoiler.get_season(seeded, 1, 1)["cast"] if c["name"] == "Bob")
    assert bob["other_watched_seasons"] == [2]


def test_search_hides_appearances_in_unwatched_seasons(seeded):
    results = spoiler.search_people(seeded, 1, "bob")
    assert [r["name"] for r in results] == ["Bob"]
    assert results[0]["watched_seasons"] == []
    db.set_status(seeded, 1, "watched")
    results = spoiler.search_people(seeded, 1, "bob")
    assert [s["number"] for s in results[0]["watched_seasons"]] == [1]


def test_search_excludes_people_only_in_locked_season(seeded):
    assert spoiler.search_people(seeded, 1, "dan") == []
    assert spoiler.search_people(seeded, 1, "eve") == []
    db.set_status(seeded, 2, "watched")
    assert [r["name"] for r in spoiler.search_people(seeded, 1, "dan")] == ["Dan"]


def test_search_short_query_returns_nothing(seeded):
    assert spoiler.search_people(seeded, 1, "a") == []


def test_no_response_for_any_non_watched_state_leaks_outcomes(seeded):
    for status in ("unwatched", "in_progress"):
        for n in (1, 2):
            db.set_status(seeded, n, status)
        payload = {
            "list": spoiler.list_seasons(seeded, 1),
            "s1": spoiler.get_season(seeded, 1, 1),
            "s2": spoiler.get_season(seeded, 1, 2),
            "search": spoiler.search_people(seeded, 1, "bo"),
        }
        assert not leaks(payload), status


def test_get_season_unknown_returns_none(seeded):
    assert spoiler.get_season(seeded, 1, 99) is None


def test_only_spoiler_and_scrape_and_schema_reference_placements():
    from pathlib import Path
    pkg = Path(__file__).parent.parent / "survivor_tracker"
    allowed = {"spoiler.py", "scrape.py", "db.py"}
    offenders = [p.name for p in pkg.glob("*.py")
                 if p.name not in allowed and "placements" in p.read_text()]
    assert offenders == []


def test_unwatched_cast_uses_opaque_keys_and_no_person_id(seeded):
    import re
    cast = spoiler.get_season(seeded, 1, 1)["cast"]
    assert all(re.fullmatch(r"[0-9a-f]{16}", c["person_key"]) for c in cast)
    assert all(re.fullmatch(r"/img/[0-9a-f]{16}\.(jpg|png|webp)", c["image"]) for c in cast)
    assert all("person_id" not in c for c in cast)
    assert len({c["person_key"] for c in cast}) == len(cast)
    results = spoiler.search_people(seeded, 1, "bo")
    assert results and all("person_id" not in r and "person_key" in r for r in results)
    assert "person_id" not in json.dumps(spoiler.get_season(seeded, 1, 2))


def test_unwatched_order_is_alphabetical_even_when_finish_order_differs(seeded):
    for name, pos in (("Alice", 3), ("Cara", 1)):
        seeded.execute(
            "UPDATE placements SET finish_position = ? WHERE appearance_id = "
            "(SELECT a.id FROM appearances a JOIN people p ON p.id=a.person_id "
            "WHERE a.season_number=1 AND p.name=?)", (pos, name))
    seeded.commit()
    assert names(spoiler.get_season(seeded, 1, 1)["cast"]) == ["Alice", "Bob", "Cara"]


def test_keys_are_random_not_insertion_derived(seeded, tmp_path):
    from survivor_tracker import scrape
    from conftest import META, FakeWiki
    other = db.connect(tmp_path / "other.db")
    db.init(other)
    scrape.run(other, FakeWiki(), META, tmp_path / "images2", min_cast=3)

    def keys(c):
        return {r["name"]: r["key"] for r in c.execute("SELECT name, key FROM people")}

    a, b = keys(seeded), keys(other)
    assert set(a) == set(b)
    assert all(a[n] != b[n] for n in a)


def test_search_limit_is_clamped(seeded):
    assert len(spoiler.search_people(seeded, 1, "bo", limit=-5)) == 1
    assert len(spoiler.search_people(seeded, 1, "bo", limit=0)) == 1
    assert len(spoiler.search_people(seeded, 1, "bo", limit=10**9)) == 1


def test_revealed_cast_is_gated_in_the_same_statement(seeded):
    # Calling the revealed path directly on an unwatched season must not expose finish order.
    cast = spoiler._cast_revealed(seeded, 1, 1)
    assert cast == []



def bio_loader(person_id, title):
    return BIO_PAGES.get(title)


def pkey(conn, name):
    return conn.execute("SELECT key FROM people WHERE name=?", (name,)).fetchone()["key"]


def section_titles(result):
    return [s["title"] for s in result["bio"]["sections"]]


def test_facts_load_even_when_the_whole_bio_is_hidden(seeded):
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)
    assert r["facts"] == {"age_when_aired": 30, "birthdate": "1990-05-17", "hometown": "Town, ST", "career": "Job"}
    assert r["bio"] == {"available": True, "sections": [], "more_hidden": True}
    assert r["image"].startswith("/img/")
    blob = json.dumps(r)
    assert not any(m in blob for m in ("LEAD-ALICE", "PROFILE-ALICE", "SURVIVOR-ALICE", "POST-ALICE", "TRIVIA-ALICE"))


def test_single_season_person_sees_everything_once_the_season_is_watched(seeded):
    db.set_status(seeded, 1, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)
    assert section_titles(r) == [None, "Profile", "Survivor", "Post-Survivor", "Trivia"]
    assert r["bio"]["more_hidden"] is False
    assert r["bio"]["sections"][0]["paragraphs"][0].startswith("Alice is a contestant from Survivor: One.")
    assert "PROFILE-ALICE loves trail walks." in r["bio"]["sections"][1]["paragraphs"]
    assert r["bio"]["sections"][3]["items"] == ["POST-ALICE opened a restaurant."]


def test_returnee_shows_only_watched_season_sections_and_never_hidden_titles(seeded):
    db.set_status(seeded, 1, "watched")  # season 2 stays unwatched
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    assert section_titles(r) == ["Profile: One", "One"]
    assert r["bio"]["more_hidden"] is True
    blob = json.dumps(r)
    for marker in ("LEAD-BOB", "PROFILE-BOB-TWO", "SURVIVOR-BOB-TWO", "SURVIVOR-BOB-MYSTERY",
                   "TRIVIA-BOB", "Mystery", "Profile: Two", "Two"):
        assert marker not in blob, marker


def test_returnee_sees_everything_when_all_their_seasons_are_watched(seeded):
    db.set_status(seeded, 1, "watched")
    db.set_status(seeded, 2, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    assert section_titles(r) == [None, "Profile: One", "Profile: Two", "One", "Two", "Mystery", "Trivia"]
    assert r["bio"]["more_hidden"] is False


def test_reveal_returns_everything_but_changes_nothing_else(seeded):
    alice = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader, reveal=True)
    assert section_titles(alice) == [None, "Profile", "Survivor", "Post-Survivor", "Trivia"]
    assert alice["revealed"] is True and alice["bio"]["more_hidden"] is False
    bob = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader, reveal=True)
    assert len(bob["bio"]["sections"]) == 7
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)["revealed"] is False


def test_bio_404_cases_return_none(seeded):
    assert spoiler.get_bio(seeded, 1, "nope", 1, bio_loader) is None
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 3, bio_loader) is None          # no such season
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Dan"), 1, bio_loader) is None          # did not appear
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Dan"), 2, bio_loader) is None          # locked season
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 2, bio_loader) is None          # locked season
    db.set_status(seeded, 2, "watched")
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Dan"), 2, bio_loader) is not None


def test_unavailable_wiki_still_returns_facts(seeded):
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, lambda pid, title: None)
    assert r["bio"] == {"available": False, "sections": [], "more_hidden": False}
    assert r["facts"]["age_when_aired"] == 30 and r["facts"]["birthdate"] is None


def test_infobox_fills_in_missing_hometown_and_career(seeded):
    seeded.execute("UPDATE appearances SET hometown=NULL, occupation=NULL WHERE season_number=1 AND "
                   "person_id=(SELECT id FROM people WHERE name='Alice')")
    seeded.commit()
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)
    assert r["facts"]["hometown"] == "Infobox Town" and r["facts"]["career"] == "Infobox Job"


def test_the_loader_is_not_called_for_invalid_requests(seeded):
    calls = []
    spoiler.get_bio(seeded, 1, pkey(seeded, "Dan"), 2, lambda pid, title: calls.append(title))
    spoiler.get_bio(seeded, 1, "nope", 1, lambda pid, title: calls.append(title))
    assert calls == []


SEASON_NAME_PAGE = (
    "{{Contestant\n| season = {{S2|1}}\n}}\n"
    "==Survivor==\nSURV-S met {{S|2}} players. Later: Survivor: Two and survivor 2: two.\n"
)


def season_name_loader(person_id, title):
    return SEASON_NAME_PAGE if title == "Alice" else None


def survivor_text(r):
    return " ".join(p for s in r["bio"]["sections"] for p in s["paragraphs"])


def test_unwatched_season_names_are_masked_in_visible_text(seeded):
    db.set_status(seeded, 1, "watched")  # season 2 stays unwatched and locked
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, season_name_loader)
    assert "SURV-S" in survivor_text(r)
    assert "another season" in survivor_text(r)
    assert "two" not in json.dumps(r).lower()


def test_watched_season_names_are_shown(seeded):
    db.set_status(seeded, 1, "watched")
    db.set_status(seeded, 2, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, season_name_loader)
    assert survivor_text(r).count("Survivor: Two") == 2  # the {{S|2}} template and the plain text


def test_reveal_shows_every_season_name(seeded):
    db.set_status(seeded, 1, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, season_name_loader, reveal=True)
    assert survivor_text(r).count("Survivor: Two") == 2
    assert "another season" not in survivor_text(r).replace("survivor 2: two", "")


def test_later_season_sections_need_every_earlier_season_watched(seeded):
    db.set_status(seeded, 2, "watched")  # season 1 stays unwatched
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 2, bio_loader)
    assert r["bio"]["sections"] == [] and r["bio"]["more_hidden"] is True
    blob = json.dumps(r)
    for marker in ("PROFILE-BOB-ONE", "PROFILE-BOB-TWO", "SURVIVOR-BOB-ONE", "SURVIVOR-BOB-TWO", "Profile: Two"):
        assert marker not in blob, marker


def test_later_season_sections_show_when_all_earlier_seasons_are_watched(seeded):
    db.set_status(seeded, 1, "watched")
    db.set_status(seeded, 2, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 2, bio_loader)
    assert "Profile: Two" in section_titles(r) and "Two" in section_titles(r)


def test_infobox_hometown_and_career_only_fall_back_for_single_season_people(seeded):
    seeded.execute("UPDATE appearances SET hometown=NULL, occupation=NULL")
    seeded.commit()
    page = "{{Contestant\n| hometown = INFO-TOWN\n| occupation = INFO-JOB\n}}\n"
    loader = lambda pid, title: page  # noqa: E731
    bob = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, loader)
    assert bob["facts"]["hometown"] is None and bob["facts"]["career"] is None
    assert "INFO-" not in json.dumps(bob)
    alice = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, loader)
    assert alice["facts"]["hometown"] == "INFO-TOWN" and alice["facts"]["career"] == "INFO-JOB"


def test_status_changes_during_the_wiki_load_are_honoured(seeded):
    db.set_status(seeded, 1, "watched")

    def loader(pid, title):
        db.set_status(seeded, 1, "unwatched")  # the user un-watches while the page loads
        return BIO_PAGES.get(title)

    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, loader)
    assert r["bio"]["sections"] == [] and r["bio"]["more_hidden"] is True
    assert "LEAD-ALICE" not in json.dumps(r)


def test_season_that_becomes_locked_during_the_load_returns_none(seeded):
    db.set_status(seeded, 2, "watched")

    def loader(pid, title):
        db.set_status(seeded, 2, "unwatched")
        return BIO_PAGES.get(title)

    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 2, loader) is None


def test_missing_status_row_never_counts_as_watched(seeded):
    db.set_status(seeded, 1, "watched")
    seeded.execute("DELETE FROM watch_status WHERE season_number=2")
    seeded.commit()
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    assert r is not None and r["bio"]["more_hidden"] is True
    assert "TRIVIA-BOB" not in json.dumps(r) and "Two" not in json.dumps(r)


def test_in_progress_counts_as_unwatched(seeded):
    db.set_status(seeded, 1, "in_progress")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)
    assert r["bio"] == {"available": True, "sections": [], "more_hidden": True}
    assert "ALICE" not in json.dumps(r)


def test_editor_comments_already_stored_never_reach_the_bio_or_the_cast(seeded):
    seeded.execute("UPDATE appearances SET occupation = 'Job<!-- note -->', hometown = 'Town, ST<!-- note -->'")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)
    assert (r["facts"]["hometown"], r["facts"]["career"]) == ("Town, ST", "Job")
    assert "<!--" not in json.dumps(spoiler.get_season(seeded, 1, 1))


def test_search_result_names_the_season_its_bio_opens_on_without_outcomes(seeded):
    result = spoiler.search_people(seeded, 1, "bob")[0]
    assert result["bio_season"]["number"] == 1
    assert "finish_position" not in result and "is_winner" not in result  # season 1 is not watched
    assert not leaks(result)


def test_search_result_has_the_place_once_the_season_is_watched(seeded):
    db.set_status(seeded, 1, "watched")
    result = spoiler.search_people(seeded, 1, "alice")[0]
    assert result["bio_season"]["number"] == 1
    assert result["finish_position"] == 1 and result["is_winner"] is True


def test_search_ages_cover_only_the_seasons_the_household_may_see(seeded):
    bob = spoiler.search_people(seeded, 1, "bob")[0]
    assert [a["season"] for a in bob["ages"]] == [1]  # his season 2 appearance is a locked cast
    db.set_status(seeded, 2, "watched")
    assert [a["season"] for a in spoiler.search_people(seeded, 1, "bob")[0]["ages"]] == [1, 2]


def give_photos(conn, name):
    for row in conn.execute("SELECT a.id, a.season_number FROM appearances a JOIN people p ON p.id = a.person_id WHERE p.name = ?", (name,)).fetchall():
        conn.execute("UPDATE appearances SET image_path = ? WHERE id = ?", (f"S{row['season_number']}-{name}.jpg", row["id"]))
    conn.commit()


def test_a_bio_lists_the_photos_from_every_season_whose_cast_may_be_shown(seeded):
    give_photos(seeded, "Bob")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    assert [p["season"] for p in r["photos"]] == [1]  # season 2's cast is sealed until it is watched
    assert "S2-Bob" not in json.dumps(r)
    db.set_status(seeded, 2, "watched")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    assert [(p["season"], p["image"]) for p in r["photos"]] == [(1, "/img/S1-Bob.jpg"), (2, "/img/S2-Bob.jpg")]


def test_a_photo_carries_its_season_title_only_when_that_season_is_watched(seeded):
    give_photos(seeded, "Bob")
    db.set_status(seeded, 1, "watched")
    db.set_status(seeded, 2, "in_progress")
    r = spoiler.get_bio(seeded, 1, pkey(seeded, "Bob"), 1, bio_loader)
    titles = {p["season"]: p["title"] for p in r["photos"]}
    assert titles.get(1) is not None


def test_someone_with_one_season_has_one_photo_and_no_photo_means_none(seeded):
    give_photos(seeded, "Alice")
    assert len(spoiler.get_bio(seeded, 1, pkey(seeded, "Alice"), 1, bio_loader)["photos"]) == 1
    seeded.execute("UPDATE appearances SET image_path = NULL WHERE person_id = (SELECT id FROM people WHERE name = 'Cara')")
    seeded.commit()
    assert spoiler.get_bio(seeded, 1, pkey(seeded, "Cara"), 1, bio_loader)["photos"] == []
