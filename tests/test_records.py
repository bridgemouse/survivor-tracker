"""The record book: ranking, and which seasons it may count."""
import pytest

from survivor_tracker import db, records, spoiler

PEOPLE = ["Ann Alpha", "Ben Beta", "Cy Gamma", "Dee Delta"]


@pytest.fixture
def book(conn):
    """Three seasons. 1: watched. 2: being watched. 3: not watched. Ann and Ben play in all three.

    Season 1: Ann wins two immunities (episode 2, 3) and gets 3 votes in episode 4 but stays; Cy takes 4 votes in
    episode 5 and goes home. Ann won the season. Season 2: Ann wins 5 immunities. Season 3: Ben wins 9.
    """
    ids = {}
    for number, status in ((1, "watched"), (2, "in_progress"), (3, "unwatched")):
        conn.execute("INSERT INTO seasons (number, title) VALUES (?, ?)", (number, f"Season {number} title"))
        db.ensure_watch_status(conn, number)
        db.set_status(conn, number, status)
        conn.execute("INSERT INTO episode_data_status (season_number, state, tallied) VALUES (?, 'ready', 1)", (number,))
    for name in PEOPLE:
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
    people = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM people")}
    for number, cast in ((1, PEOPLE), (2, ["Ann Alpha", "Ben Beta"]), (3, PEOPLE)):
        for name in cast:
            cur = conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (?, ?, 30)",
                               (number, people[name]))
            ids[number, name] = cur.lastrowid

    def tally(number, name, episode, imm=0, rew=0, votes=0, right=0, counted=0):
        conn.execute("INSERT INTO player_tallies (season_number, episode, appearance_id, immunity_wins, reward_wins, "
                     "votes_against, right_votes, counted_votes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (number, episode, ids[number, name], imm, rew, votes, right, counted))

    tally(1, "Ann Alpha", 2, imm=1)
    tally(1, "Ann Alpha", 3, imm=1, rew=1)
    tally(1, "Ann Alpha", 4, votes=3, right=2, counted=2)
    tally(1, "Cy Gamma", 5, votes=4, right=1, counted=3)
    tally(1, "Ben Beta", 4, right=2, counted=2)
    tally(2, "Ann Alpha", 2, imm=5)
    tally(3, "Ben Beta", 2, imm=9)
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 5, 'out')", (ids[1, "Cy Gamma"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 1)", (ids[1, "Ann Alpha"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 3)", (ids[1, "Cy Gamma"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 1)", (ids[3, "Ben Beta"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 2)", (ids[3, "Ann Alpha"],))
    conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, 2)", (ids[1, "Ben Beta"],))

    def jury(number, juror, finalist, vote):
        conn.execute("INSERT INTO jury_votes (season_number, juror_id, finalist_id, vote) VALUES (?, ?, ?, ?)",
                     (number, ids[number, juror], ids[number, finalist], vote))

    # Numbers for each season; confessionals for season 1 (Ann 10 + 4, Cy 2) and season 3 (Ben 6).
    for number, cast_n, tribes, jury_n, premiere, finale, mean in ((1, 16, 2, 7, 15_000_000, 51_000_000, 25_000_000.0),
                                                                (2, 20, 3, 9, 8_000_000, 12_000_000, 9_500_000.0),
                                                                (3, 18, 2, 8, 6_000_000, 5_000_000, 6_000_000.0)):
        conn.execute("INSERT INTO season_stats VALUES (?, ?, ?, 3, ?, ?, ?, ?)", (number, cast_n, tribes, jury_n, premiere, finale, mean))
        conn.execute("INSERT INTO episodes VALUES (?, 1)", (number,))
        conn.execute("INSERT INTO episodes VALUES (?, 2)", (number,))
    conn.execute("INSERT INTO episode_ratings VALUES (1, 1, 20000000, 8.9, 900)")
    conn.execute("INSERT INTO episode_ratings VALUES (1, 2, 11000000, 9.8, 10)")  # too few ratings to count
    conn.execute("INSERT INTO episode_ratings VALUES (3, 1, 5000000, 6.1, 400)")
    for number, name, episode, count in ((1, "Ann Alpha", 1, 10), (1, "Ann Alpha", 2, 4), (1, "Cy Gamma", 2, 2), (3, "Ben Beta", 1, 6)):
        conn.execute("INSERT INTO confessionals VALUES (?, ?, ?, ?)", (number, episode, ids[number, name], count))

    # Season 1: Ann beats Ben 2 to 0. Season 3: Ben and Ann tie 1 to 1.
    for juror in ("Cy Gamma", "Dee Delta"):
        jury(1, juror, "Ann Alpha", 1)
        jury(1, juror, "Ben Beta", 0)
    jury(3, "Cy Gamma", "Ben Beta", 1)
    jury(3, "Cy Gamma", "Ann Alpha", 0)
    jury(3, "Dee Delta", "Ann Alpha", 1)
    jury(3, "Dee Delta", "Ben Beta", 0)
    conn.commit()
    return conn


def record(data, id_):
    return next(r for r in records.build(data)["records"] if r["id"] == id_)


def names(rec):
    return [(e["name"], e["value"]) for e in rec["entries"]]


def test_with_spoilers_on_only_watched_seasons_count(book):
    data = spoiler.record_data(book, 1)
    assert [s["number"] for s in data["seasons"]] == [1] and data["total_seasons"] == 3 and data["revealed"] is False
    assert names(record(data, "immunity-career")) == [("Ann Alpha", 2)]  # not the 5 in the season being watched
    assert names(record(data, "immunity-season")) == [("Ann Alpha", 2)]


def test_with_spoilers_off_every_season_counts(book):
    data = spoiler.record_data(book, 1, reveal=True)
    assert [s["number"] for s in data["seasons"]] == [1, 2, 3] and data["revealed"] is True
    assert names(record(data, "immunity-career")) == [("Ben Beta", 9), ("Ann Alpha", 7)]
    assert names(record(data, "immunity-season")) == [("Ben Beta", 9), ("Ann Alpha", 5), ("Ann Alpha", 2)]


def test_nothing_is_told_about_a_season_that_is_not_counted(book):
    blob = str(spoiler.record_data(book, 1))
    assert "Season 2 title" not in blob and "Season 3 title" not in blob
    assert 9 not in [p["immunity"] for p in spoiler.record_data(book, 1)["players"]]


def test_no_watched_seasons_means_an_empty_book(conn):
    data = spoiler.record_data(conn, 1)
    assert data["seasons"] == [] and all(r["entries"] == [] for r in records.build(data)["records"])


def test_other_households_have_their_own_watched_list(book):
    book.execute("INSERT INTO households (id, created_at) VALUES (2, 'now')")
    book.commit()
    assert spoiler.record_data(book, 2)["seasons"] == []


def test_a_season_played_by_a_returnee_counts_once_per_season_watched(book):
    data = spoiler.record_data(book, 1, reveal=True)
    most = names(record(data, "seasons-most"))
    assert ("Ann Alpha", 3) in most and ("Ben Beta", 3) in most
    assert names(record(spoiler.record_data(book, 1), "seasons-most")) == []  # one season is not a record


def test_votes_in_one_episode_say_whether_the_person_went_home(book):
    rec = record(spoiler.record_data(book, 1), "votes-episode")
    top = rec["entries"][0]
    assert (top["name"], top["value"]) == ("Cy Gamma", 4) and top["detail"].endswith("went home")
    assert rec["entries"][1]["detail"].endswith("stayed")
    assert names(record(spoiler.record_data(book, 1), "votes-survived")) == [("Ann Alpha", 3)]


def test_winners_who_took_the_most_votes_are_those_who_won(book):
    assert names(record(spoiler.record_data(book, 1), "winners-votes")) == [("Ann Alpha", 3)]


def test_accuracy_needs_enough_counted_votes(book):
    assert record(spoiler.record_data(book, 1), "accuracy-best")["entries"] == []  # nobody has 15 yet


def row(name, season=1, **extra):
    return {"person_key": name.lower(), "name": name, "image": None, "season": season, "finish": None,
            "immunity": 0, "reward": 0, "votes": 0, "right": 0, "counted": 0, **extra}


def test_ties_share_a_rank_and_the_list_is_cut(book):
    players = [row(f"P{i:02d}", immunity=5) for i in range(70)] + [row("Solo", immunity=6)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    entries = record(data, "immunity-season")["entries"]
    assert entries[0]["name"] == "Solo" and entries[0]["rank"] == 1
    assert {e["rank"] for e in entries[1:]} == {2}  # everyone tied on 5 shares second place
    assert len(entries) == records.LIMIT


def test_accuracy_ranks_best_and_worst_from_the_same_numbers():
    players = [row("Hi", right=18, counted=20), row("Lo", right=5, counted=20), row("Few", right=3, counted=3)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    assert [e["name"] for e in record(data, "accuracy-best")["entries"]] == ["Hi", "Lo"]
    assert [e["name"] for e in record(data, "accuracy-worst")["entries"]] == ["Lo", "Hi"]
    assert record(data, "accuracy-best")["entries"][0]["label"] == "90%"


def test_a_clean_season_of_votes_means_every_counted_vote_was_right():
    players = [row("Clean", right=6, counted=6), row("Mixed", right=5, counted=6), row("Short", right=2, counted=2)]
    data = {"seasons": [{"number": 1, "title": "One"}], "players": players, "episodes": []}
    assert [(e["name"], e["value"]) for e in record(data, "no-wrong-votes")["entries"]] == [("Clean", 6)]


def test_every_entry_says_which_season_a_tap_on_the_name_opens(book):
    data = spoiler.record_data(book, 1, reveal=True)
    career = record(data, "immunity-career")["entries"]
    assert career[0]["bio_season"] == {"number": 3, "title": "Season 3 title"}  # their latest season
    one_season = record(data, "immunity-season")["entries"][0]
    assert one_season["bio_season"]["number"] == one_season["season"]


def test_the_final_tribal_council_is_a_record_only_for_watched_seasons(book):
    data = spoiler.record_data(book, 1)
    assert [f["season"] for f in data["finals"]] == [1]
    assert names(record(data, "jury-margin")) == [("Ann Alpha", 2)]
    assert record(data, "jury-margin")["entries"][0]["detail"] == "S1 Season 1 title, 2 to 0"
    assert names(record(data, "jury-unanimous")) == [("Ann Alpha", 2)]
    assert names(record(data, "jury-closest")) == [("Ann Alpha", 2)]
    assert names(record(data, "shut-out")) == [("Ben Beta", 1)]
    assert "Season 3 title" not in str(record(data, "jury-closest"))


def test_with_spoilers_off_the_closest_final_is_a_tie_and_still_shows_its_season(book):
    data = spoiler.record_data(book, 1, reveal=True)
    closest = record(data, "jury-closest")["entries"][0]
    assert closest["label"] == "Tied" and closest["value"] == 0 and closest["season"] == 3
    assert names(record(data, "jury-votes-career")) == [("Ann Alpha", 3), ("Ben Beta", 1)]


def test_a_final_with_nobody_voted_on_is_left_out(book):
    book.execute("DELETE FROM jury_votes")
    book.commit()
    data = spoiler.record_data(book, 1)
    assert data["finals"] == [] and record(data, "jury-margin")["entries"] == []


def juror(name, votes, winner):
    return {"person_key": name.lower(), "name": name, "image": None, "for": winner}


def test_jurors_are_ranked_by_how_often_they_backed_the_winner_only_after_enough_juries():
    def final(season, winner, jurors):
        winner_row = {"person_key": winner, "name": winner.title(), "image": None, "votes": sum(1 for j in jurors if j == winner), "finish": 1}
        other = {"person_key": "other", "name": "Other", "image": None, "votes": sum(1 for j in jurors if j != winner), "finish": 2}
        return {"season": season, "finalists": [winner_row, other],
                "jurors": [juror(f"J{i}", 1, j) for i, j in enumerate(jurors)]}
    # J0 backs the winner every time, J1 never, J2 once; only three juries each
    finals = [final(1, "w1", ["w1", "other", "w1"]), final(2, "w2", ["w2", "other", "other"]), final(3, "w3", ["w3", "other", "other"])]
    data = {"seasons": [{"number": n, "title": f"T{n}"} for n in (1, 2, 3)], "players": [], "episodes": [], "finals": finals}
    best = records.build(data)["records"]
    with_winner = next(r for r in best if r["id"] == "jury-with-winner")
    assert [(e["name"], e["label"]) for e in with_winner["entries"]] == [("J0", "100%"), ("J2", "33%"), ("J1", "0%")]
    against = next(r for r in best if r["id"] == "jury-against-winner")
    assert [e["name"] for e in against["entries"]] == ["J1", "J2", "J0"]


def test_no_two_records_share_an_id(book):
    ids = [r["id"] for r in records.build(spoiler.record_data(book, 1, reveal=True))["records"]]
    assert len(ids) == len(set(ids))


def test_seasons_are_ranked_by_their_own_numbers_and_only_watched_ones_count(book):
    data = spoiler.record_data(book, 1)
    assert names(record(data, "cast-largest")) == [("Season 1 title", 16)]
    assert record(data, "viewers-premiere")["entries"][0]["label"] == "15.0M"
    assert record(data, "viewers-premiere")["entries"][0]["person_key"] is None  # the entry is the season
    assert names(record(data, "jury-largest")) == [("Season 1 title", 7)]
    assert names(record(data, "episodes-most")) == [("Season 1 title", 2)]


def test_with_spoilers_off_every_season_is_ranked(book):
    data = spoiler.record_data(book, 1, reveal=True)
    assert [n for n, _ in names(record(data, "cast-largest"))] == ["Season 2 title", "Season 3 title", "Season 1 title"]
    assert names(record(data, "cast-smallest"))[0] == ("Season 1 title", 16)
    assert names(record(data, "viewers-finale"))[0] == ("Season 1 title", 51_000_000)


def test_episodes_are_ranked_by_rating_once_enough_people_rated_them(book):
    data = spoiler.record_data(book, 1, reveal=True)
    best = record(data, "rating-best")["entries"]
    assert [(e["season"], e["episode"], e["label"]) for e in best] == [(1, 1, "8.9"), (3, 1, "6.1")]  # 9.8 had 10 ratings
    assert best[0]["detail"] == "Season 1, episode 1, 900 ratings"
    assert [e["label"] for e in record(data, "rating-worst")["entries"]] == ["6.1", "8.9"]
    assert record(spoiler.record_data(book, 1), "rating-best")["entries"][0]["label"] == "8.9"


def test_confessionals_are_totalled_by_season_and_by_career(book):
    data = spoiler.record_data(book, 1)
    assert names(record(data, "talk-season")) == [("Ann Alpha", 14), ("Cy Gamma", 2)]
    assert names(record(data, "talk-episode")) == [("Ann Alpha", 10), ("Ann Alpha", 4), ("Cy Gamma", 2)]
    assert names(record(spoiler.record_data(book, 1, reveal=True), "talk-career")) == [("Ann Alpha", 14), ("Ben Beta", 6), ("Cy Gamma", 2)]


def test_winners_with_the_fewest_confessionals_are_those_who_won(book):
    data = spoiler.record_data(book, 1, reveal=True)
    assert names(record(data, "talk-winners-least")) == [("Ben Beta", 6), ("Ann Alpha", 14)]


def test_a_season_with_two_tribes_is_not_a_record_for_starting_tribes(book):
    data = spoiler.record_data(book, 1, reveal=True)
    assert names(record(data, "tribes-most")) == [("Season 2 title", 3)]


@pytest.fixture
def councils(book):
    """Votes by council. Season 1, episode 5: Ann, Ben and Dee vote Cy out; Cy votes Ann. Season 3, episode 2: a 2-2
    tie between Ben and Ann, then a revote that sends Ben out."""
    ids = {(r["season_number"], r["name"]): r["id"] for r in book.execute(
        "SELECT a.id, a.season_number, p.name FROM appearances a JOIN people p ON p.id = a.person_id")}

    def vote(season, episode, council, round_, voter, target, left, tie=0):
        book.execute("INSERT INTO tribal_votes (season_number, episode, council, round, voter_id, target_id, left_id, "
                     "nullified, tie) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                     (season, episode, council, round_, ids[season, voter], ids[season, target], ids[season, left], tie))

    for voter, target in (("Ann Alpha", "Cy Gamma"), ("Ben Beta", "Cy Gamma"), ("Dee Delta", "Cy Gamma"), ("Cy Gamma", "Ann Alpha")):
        vote(1, 5, 1, 1, voter, target, "Cy Gamma")
    for voter, target in (("Ann Alpha", "Ben Beta"), ("Ben Beta", "Ann Alpha"), ("Cy Gamma", "Ann Alpha"), ("Dee Delta", "Ben Beta")):
        vote(3, 2, 1, 1, voter, target, "Ben Beta", tie=1)
    vote(3, 2, 1, 2, "Cy Gamma", "Ben Beta", "Ben Beta", tie=1)
    vote(3, 2, 1, 2, "Dee Delta", "Ben Beta", "Ben Beta", tie=1)
    book.commit()
    return book


def test_votes_are_ranked_by_council_once_the_votes_are_stored(councils):
    data = spoiler.record_data(councils, 1)
    assert [c["season"] for c in data["councils"]] == [1]
    rec = record(data, "votes-episode")
    assert rec["title"] == "Most votes against at one tribal council"
    assert [(e["name"], e["value"], e["detail"].rsplit(", ", 1)[1]) for e in rec["entries"]] == [
        ("Cy Gamma", 3, "went home"), ("Ann Alpha", 1, "stayed")]
    assert names(record(data, "votes-survived")) == [("Ann Alpha", 1)]


def test_a_tied_vote_and_its_revote_are_a_council_with_two_rounds(councils):
    data = spoiler.record_data(councils, 1, reveal=True)
    rounds = record(data, "vote-rounds")["entries"]
    assert [(e["name"], e["value"], e["season"], e["episode"]) for e in rounds] == [("Ben Beta", 2, 3, 2)]
    assert record(spoiler.record_data(councils, 1), "vote-rounds")["entries"] == []  # season 3 is not counted
    both = names(record(data, "votes-episode"))
    assert ("Ben Beta", 2) in both and ("Ann Alpha", 2) in both  # the tie counts the first round only


def test_who_was_at_the_most_councils_counts_only_the_seasons_counted(councils):
    on = names(record(spoiler.record_data(councils, 1), "attend-career"))
    assert sorted(on) == [("Ann Alpha", 1), ("Ben Beta", 1), ("Cy Gamma", 1), ("Dee Delta", 1)]
    off = dict(names(record(spoiler.record_data(councils, 1, reveal=True), "attend-career")))
    assert off == {"Ann Alpha": 2, "Ben Beta": 2, "Cy Gamma": 2, "Dee Delta": 2}


def test_votes_taken_at_councils_by_someone_who_stayed_add_up_over_a_career(councils):
    off = dict(names(record(spoiler.record_data(councils, 1, reveal=True), "votes-survived-career")))
    assert off == {"Ann Alpha": 3}  # one in season 1, two in the tie; Cy and Ben were the ones who left


def test_without_stored_votes_the_older_per_episode_records_stand_in(book):
    data = spoiler.record_data(book, 1)
    assert data["councils"] == []
    assert record(data, "votes-episode")["title"] == "Most votes against in one episode"
    assert "vote-rounds" not in [r["id"] for r in records.build(data)["records"]]  # the council records wait for the votes


def test_a_unanimous_vote_needs_five_votes_and_all_of_them_for_the_one_who_left():
    person = lambda n: {"person_key": n, "name": n.title(), "image": None}
    def council(season, votes_for_left, other):
        against = [{**person("gone"), "votes": votes_for_left, "left": True}]
        if other:
            against.append({**person("other"), "votes": other, "left": False})
        return {"season": season, "episode": 4, "rounds": 1, "tie": False, "attended": [], "left": person("gone"),
                "against": against, "voters": votes_for_left + other}
    data = {"seasons": [{"number": n, "title": f"T{n}"} for n in (1, 2, 3)], "players": [], "episodes": [],
            "councils": [council(1, 7, 0), council(2, 6, 1), council(3, 4, 0)]}
    assert [(e["season"], e["value"]) for e in record(data, "vote-unanimous")["entries"]] == [(1, 7)]


@pytest.fixture
def advantaged(book):
    """Season 1: an idol that Ann finds in 1 and plays for Ben in 2 (three votes, and it saved him), an extra vote that
    Ben finds in 2 and Cy is voted out holding in 5. Season 2 (being watched): Ann finds two idols. Season 3: Ben finds
    an idol (logged twice) and plays it on himself, negating five votes."""
    ids = {(r["season_number"], r["name"]): r["id"] for r in book.execute(
        "SELECT a.id, a.season_number, p.name FROM appearances a JOIN people p ON p.id = a.person_id")}
    for season, advantage, kind in ((1, 1, "Hidden Immunity Idol"), (1, 2, "Extra Vote"), (2, 1, "Hidden Immunity Idol"),
                                    (2, 2, "Hidden Immunity Idol Half"), (3, 1, "Hidden Immunity Idol")):
        book.execute("INSERT INTO advantages VALUES (?, ?, ?)", (season, advantage, kind))

    def event(season, advantage, who, name, episode, other=None, success=None, votes=None, sequence=1):
        book.execute("INSERT INTO advantage_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (season, advantage, sequence, ids[season, who], name, episode,
                      ids[season, other] if other else None, success, votes))

    event(1, 1, "Ann Alpha", "Found", 1)
    event(1, 1, "Ann Alpha", "Played", 2, other="Ben Beta", success=1, votes=3, sequence=2)
    event(1, 2, "Ben Beta", "Found", 2)
    event(1, 2, "Cy Gamma", "Voted out with advantage", 5, sequence=2)
    event(2, 1, "Ann Alpha", "Found", 2)
    event(2, 2, "Ann Alpha", "Found", 3)
    event(3, 1, "Ben Beta", "Found", 1)
    event(3, 1, "Ben Beta", "Found (beware)", 1, sequence=2)
    event(3, 1, "Ben Beta", "Played", 2, other="Ben Beta", success=1, votes=5, sequence=3)
    book.commit()
    return book


def test_advantage_records_count_only_the_seasons_counted(advantaged):
    data = spoiler.record_data(advantaged, 1)
    assert names(record(data, "idols-found")) == [("Ann Alpha", 1)]  # her two in season 2 are not counted yet
    assert names(record(data, "advantages-found")) == [("Ann Alpha", 1), ("Ben Beta", 1)]
    assert names(record(data, "idols-played")) == [("Ann Alpha", 1)]
    assert names(record(data, "idols-for-others")) == [("Ann Alpha", 1)]
    assert names(record(data, "idols-needed")) == [("Ann Alpha", 1)]
    assert [(e["name"], e["value"], e["detail"]) for e in record(data, "votes-negated-play")["entries"]] == [
        ("Ann Alpha", 3, "S1 Season 1 title, episode 2")]
    assert names(record(data, "voted-out-holding")) == [("Cy Gamma", 1)]
    assert [(e["name"], e["value"]) for e in record(data, "idols-in-season")["entries"]] == [("Season 1 title", 1)]


def test_with_spoilers_off_every_season_counts_and_a_double_find_is_one_find(advantaged):
    data = spoiler.record_data(advantaged, 1, reveal=True)
    assert names(record(data, "idols-found")) == [("Ann Alpha", 3), ("Ben Beta", 1)]  # Ben's was logged twice: one idol
    assert names(record(data, "idols-found-season")) == [("Ann Alpha", 2), ("Ann Alpha", 1), ("Ben Beta", 1)]
    assert names(record(data, "votes-negated")) == [("Ben Beta", 5), ("Ann Alpha", 3)]
    assert record(data, "votes-negated-play")["entries"][0]["name"] == "Ben Beta"
    assert names(record(data, "idols-for-others")) == [("Ann Alpha", 1)]  # his own idol was not for someone else
    assert dict(names(record(data, "idols-in-season"))) == {"Season 2 title": 2, "Season 1 title": 1, "Season 3 title": 1}


def test_a_half_idol_is_an_idol_and_an_extra_vote_is_not(advantaged):
    data = spoiler.record_data(advantaged, 1, reveal=True)
    found = dict(names(record(data, "idols-found")))
    assert found["Ann Alpha"] == 3  # idol, idol and half idol
    assert dict(names(record(data, "advantages-found")))["Ben Beta"] == 2  # an extra vote counts there, not as an idol


def test_no_advantages_stored_means_empty_records_and_no_crash(book):
    data = spoiler.record_data(book, 1)
    assert data["advantages"] == []
    assert record(data, "idols-found")["entries"] == []
