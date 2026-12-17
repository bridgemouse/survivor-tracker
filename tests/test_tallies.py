"""Counting rules for the scoreboard, on invented rows. A, B, C and D are castaway ids."""
from survivor_tracker import episodes


def challenge(cid, episode=1, challenge_id=1, status="Merged", **flags):
    row = {"castaway_id": cid, "episode": episode, "challenge_id": challenge_id, "sog_id": challenge_id,
           "tribe_status": status}
    row.update({f"won_{name}": int(value) for name, value in flags.items()})
    return row


def vote(voter, target, gone, episode=1, sog=1, tribe="Rakau", order=1, **extra):
    return {"castaway_id": voter, "vote_id": target, "voted_out_id": gone, "episode": episode, "sog_id": sog,
            "tribe": tribe, "vote_order": order, **extra}


def pick(totals, key):
    return {cid: counts[key] for (_, cid), counts in totals.items() if counts[key]}


def test_only_individual_wins_count():
    totals = episodes.tallies([
        challenge("A", individual_immunity=1), challenge("B", team_immunity=1, tribal_reward=1),
        challenge("C", challenge_id=2, individual_reward=1),
    ], [])
    assert pick(totals, "immunity_wins") == {"A": 1}
    assert pick(totals, "reward_wins") == {"C": 1}


def test_a_challenge_counts_once_and_duels_off_the_tribes_do_not():
    totals = episodes.tallies([
        challenge("A", individual_immunity=1), challenge("A", individual_immunity=1),
        challenge("B", status="Redemption Island", individual_immunity=1),
        challenge("C", status="Edge of Extinction", individual_reward=1),
    ], [])
    assert pick(totals, "immunity_wins") == {"A": 1}
    assert pick(totals, "reward_wins") == {}


def test_cancelled_votes_count_against_but_revotes_do_not():
    totals = episodes.tallies([], [
        vote("A", "C", "D", nullified=True), vote("B", "D", "D"),
        vote("A", "D", "D", order=2), vote("B", "D", "D", order=2),
    ])
    assert pick(totals, "votes_against") == {"C": 1, "D": 1}


def test_right_votes_use_each_voters_last_vote():
    totals = episodes.tallies([], [
        vote("A", "C", "D"), vote("B", "D", "D"), vote("C", "A", "D"),
        vote("A", "D", "D", order=2), vote("B", "C", "D", order=2),
    ])
    assert pick(totals, "counted_votes") == {"A": 1, "B": 1, "C": 1}
    assert pick(totals, "right_votes") == {"A": 1}


def test_a_tribal_no_vote_decided_is_not_counted():
    rocks = [vote("A", "B", "C"), vote("B", "A", "C")]  # C drew the rock; nobody voted for them
    quit_ = [vote("A", None, "D", episode=2, sog=2)]
    totals = episodes.tallies([], rocks + quit_)
    assert pick(totals, "counted_votes") == {}
    assert pick(totals, "votes_against") == {"A": 1, "B": 1}


def test_one_right_vote_is_enough_with_an_extra_vote():
    totals = episodes.tallies([], [vote("A", "B", "D"), vote("A", "D", "D"), vote("B", "D", "D")])
    assert pick(totals, "counted_votes") == {"A": 1, "B": 1}
    assert pick(totals, "right_votes") == {"A": 1, "B": 1}
    assert pick(totals, "votes_against") == {"B": 1, "D": 2}


def test_two_tribals_in_one_episode_are_judged_apart():
    totals = episodes.tallies([], [
        vote("A", "B", "B", sog=1, tribe="Tala"),
        vote("C", "B", "D", sog=2, tribe="Moku"), vote("E", "D", "D", sog=2, tribe="Moku"),
    ])
    assert pick(totals, "counted_votes") == {"A": 1, "C": 1, "E": 1}
    assert pick(totals, "right_votes") == {"A": 1, "E": 1}


def test_a_joint_council_is_one_tribal_whatever_tribes_the_voters_come_from():
    totals = episodes.tallies([], [
        vote("A", "C", "C", tribe="Tala"), vote("B", "C", "C", tribe="Moku"),
        vote("C", "A", "C", tribe="Moku"), vote("D", "B", "C", tribe="Sina"),
    ])
    assert pick(totals, "counted_votes") == {"A": 1, "B": 1, "C": 1, "D": 1}
    assert pick(totals, "right_votes") == {"A": 1, "B": 1}
