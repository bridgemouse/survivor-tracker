"""Episode data from survivoR (https://github.com/doehm/survivoR, MIT licence).

This module only writes the event tables. spoiler.py is the only module that reads them.
"""
import re
import unicodedata
from collections import Counter, defaultdict

import httpx

BASE = "https://raw.githubusercontent.com/doehm/survivoR/master/dev/json/"
FILES = ("castaways", "boot_mapping", "tribe_mapping", "episodes", "challenge_results", "vote_history", "jury_votes",
         "season_summary", "viewers", "confessionals", "advantage_details", "advantage_movement")
TALLY_COLUMNS = ("immunity_wins", "reward_wins", "votes_against", "right_votes", "counted_votes")
OFF_THE_TRIBES = ("Redemption Island", "Edge of Extinction")
USER_AGENT = "survivor-tracker/0.1 (+https://github.com/bridgemouse/survivor-tracker)"
IN_GAME = ("In the game", "Returned")
NEW_TRIBE_COLORS = ["#c77dff", "#7bd389", "#f4a261", "#8ecae6", "#e5989b"]
NEW_TRIBE_TEXT = "#10242a"


def fetch_files(client=None):
    """The JSON files named in FILES, US version only. Raises httpx errors; callers report them name-free."""
    own = client is None
    client = client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    try:
        data = {}
        for name in FILES:
            response = client.get(f"{BASE}{name}.json")
            response.raise_for_status()
            data[name] = [row for row in response.json() if row.get("version") == "US"]
        return data
    finally:
        if own:
            client.close()


def current_etags(client=None):
    """The version tag of each file on survivoR's server, without downloading any of them."""
    own = client is None
    client = client or httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    try:
        tags = {}
        for name in FILES:
            response = client.head(f"{BASE}{name}.json")
            response.raise_for_status()
            tags[name] = response.headers.get("etag")
        return tags
    finally:
        if own:
            client.close()


def _norm(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    return re.sub(r"[^a-z]", "", text.lower())


def _norm_tribe(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _words(text):
    parts = re.split(r"[\s\"'()“”]+", str(text or ""))
    return [w for w in (_norm(p) for p in parts) if w and w not in ("jr", "sr")]


def _tiers(name, people):
    """Lists of castaway ids, from the strictest way of matching a name to the loosest."""
    w = _words(name)
    rows = [(cid, _words(r.get("full_name")), _norm(r.get("castaway")), _norm(r.get("full_name")))
            for cid, r in people.items()]
    yield [cid for cid, fw, short, full in rows if full == _norm(name)]
    yield [cid for cid, fw, short, full in rows if fw[-1:] == w[-1:] and fw[0] in w]
    yield [cid for cid, fw, short, full in rows if fw[-1:] == w[-1:] and short in w]
    yield [cid for cid, fw, short, full in rows if short == _norm(name)]
    yield [cid for cid, fw, short, full in rows if fw[-1:] == w[-1:]]
    yield [cid for cid, fw, short, full in rows if short in w or fw[0] == w[0]]


_TIER_COUNT = 6  # how many lists _tiers yields


def match_cast(appearances, castaways):
    """Pair each appearance ({id, name, age}) with a castaway. Returns ({appearance id: castaway id}, unmatched count)."""
    people = {r["castaway_id"]: r for r in castaways if _words(r.get("full_name"))}
    named = [a for a in appearances if _words(a["name"])]
    tiers = {a["id"]: list(_tiers(a["name"], people)) for a in named}
    taken, matched = set(), {}
    # Strictest tier first across everyone, so an exact name can never lose its castaway to a looser match.
    for level in range(_TIER_COUNT):
        loosest = level == _TIER_COUNT - 1
        for a in named:
            if a["id"] in matched:
                continue
            hits = [cid for cid in tiers[a["id"]][level] if cid not in taken]
            if (len(hits) > 1 or loosest) and a.get("age") is not None:
                same_age = [cid for cid in hits if people[cid].get("age") == a["age"]]
                if len(same_age) == 1 or loosest:
                    hits = same_age
            elif loosest:
                hits = []  # a first name alone is only trusted together with an age
            if len(hits) == 1:
                matched[a["id"]] = hits[0]
                taken.add(hits[0])
    return matched, len(appearances) - len(matched)


def roster_events(in_game, last_aired):
    """(episode, kind) pairs from the episodes a person was in the game.

    A stretch of consecutive episodes ends with an 'out' on its last episode and, if it is not the
    first stretch, starts with a 'back' on its first. A stretch running to the last aired episode has
    no 'out', so finalists and anyone still playing are never shown as out.
    """
    if not in_game:
        return [(1, "out")]
    runs, start, prev = [], in_game[0], in_game[0]
    for episode in in_game[1:]:
        if episode != prev + 1:
            runs.append((start, prev))
            start = episode
        prev = episode
    runs.append((start, prev))
    events = []
    for i, (first, last) in enumerate(runs):
        if i:
            events.append((first, "back"))
        if not (i == len(runs) - 1 and last >= last_aired):
            events.append((last, "out"))
    return events


def fill_quiet_episodes(in_game, have, exit_episode):
    """Carry the game across episodes the file has no who-remains rows for, so they do not read as everyone leaving.

    `in_game` is {castaway id: set of episodes}; `have` is the episodes that have any rows; `exit_episode` is the
    episode each castaway left in, where the castaways file says. In an episode with no rows, whoever was in
    before it and after it was in it; whoever was in before it and not after it was in it up to their exit episode.
    Someone whose exit episode is not known keeps the gap as it reads: out before it.
    """
    if not have:
        return
    for episode in range(min(have), max(have)):
        if episode in have:
            continue
        before = max(e for e in have if e < episode)
        after = min(e for e in have if e > episode)
        for cid, present in in_game.items():
            if before not in present:
                continue
            if after in present or (exit_episode.get(cid) is not None and exit_episode[cid] >= episode):
                present.add(episode)


def exit_how(result):
    """How a player left, from survivoR's result text: voted, quit, medical, other, or None with no text.

    The text is matched and then dropped; it can hold a place or an order number, which is never stored.
    """
    text = str(result or "").strip().lower()
    if not text:
        return None
    if "voted out" in text:
        return "voted"
    if "quit" in text:
        return "quit"
    if "medic" in text:
        return "medical"
    return "other"


def tallies(challenge_rows, vote_rows):
    """Per (episode, castaway id): individual wins, votes against, and right votes out of those that counted."""
    totals = defaultdict(Counter)
    won = {
        (int(r["episode"]), r["castaway_id"], prize, r.get("challenge_id"), r.get("sog_id"))
        for r in challenge_rows if r.get("tribe_status") not in OFF_THE_TRIBES
        for prize in ("immunity", "reward") if r.get(f"won_individual_{prize}")
    }
    for episode, cid, prize, *_ in won:
        totals[episode, cid][f"{prize}_wins"] += 1

    # One council per person who left. A row's `tribe` is the voter's own, so grouping by it
    # would split a joint council into several.
    tribals = defaultdict(list)
    for r in vote_rows:
        tribals[int(r["episode"]), r.get("sog_id"), r.get("voted_out_id")].append(r)
    for (episode, *_), rows in tribals.items():
        votes = [r for r in rows if r.get("vote_id")]
        for r in votes:
            if r.get("vote_order", 1) == 1:  # a revote would count the same intent twice
                totals[episode, r["vote_id"]]["votes_against"] += 1
        gone = {r["voted_out_id"] for r in rows if r.get("voted_out_id")}
        if not any(r["vote_id"] in gone for r in votes):
            continue  # no vote decided it: fire, rocks, a quit, or nobody left
        last = {}  # voter -> (round, who they voted for in it)
        for r in votes:
            order = r.get("vote_order", 1)
            best, targets = last.get(r["castaway_id"], (0, set()))
            if order > best:
                last[r["castaway_id"]] = (order, {r["vote_id"]})
            elif order == best:
                targets.add(r["vote_id"])
        for voter, (_, targets) in last.items():
            totals[episode, voter]["counted_votes"] += 1
            if targets & gone:
                totals[episode, voter]["right_votes"] += 1
    return totals


def _real_tribe(row):
    status = str(row.get("tribe_status") or "")
    return (bool(row.get("tribe")) and row["tribe"] not in ("None", "No Tribe")
            and (status in ("Original", "Merged", "Mergatory") or status.startswith("Swapped")))


def _tribe_key(conn, number, name, known, created):
    """Key of the season's tribe called `name`; adds one the wiki scrape did not have."""
    norm = _norm_tribe(name)
    if norm in known:
        return known[norm]
    key = f"sv-{norm}"
    color = NEW_TRIBE_COLORS[len(created) % len(NEW_TRIBE_COLORS)]
    conn.execute(
        "INSERT OR IGNORE INTO tribes (season_number, key, name, color, text_color) VALUES (?, ?, ?, ?, ?)",
        (number, key, name, color, NEW_TRIBE_TEXT),
    )
    known[norm] = key
    created.append(key)
    return key


def import_season(conn, number, data):
    """Write one season's events in one transaction. Returns 'ready', 'incomplete', or None if survivoR has no episodes."""
    season_episodes = sorted({int(r["episode"]) for r in data["episodes"] if r["season"] == number})
    if not season_episodes:
        return None
    appearances = [dict(r) for r in conn.execute(
        "SELECT a.id, p.name, a.age FROM appearances a JOIN people p ON p.id = a.person_id "
        "WHERE a.season_number = ?", (number,))]
    matched, unmatched = match_cast(appearances, [r for r in data["castaways"] if r["season"] == number])
    # A season is over once the data names its winner; until then more episodes may still arrive.
    complete = int(any("sole survivor" in str(r.get("result") or "").lower()
                       for r in data["castaways"] if r["season"] == number))
    boots = [r for r in data["boot_mapping"] if r["season"] == number]
    if not complete:
        # An open season ends where its results do: the episode list and the who-remains rows can run ahead.
        results = [r for name in ("challenge_results", "vote_history")
                   for r in data.get(name, ()) if r["season"] == number]
        ends = [max(int(r["episode"]) for r in rows) for rows in (boots, results) if rows]
        if ends:
            season_episodes = [e for e in season_episodes if e <= min(ends)]

    conn.execute("DELETE FROM roster_events WHERE appearance_id IN (SELECT id FROM appearances WHERE season_number = ?)", (number,))
    conn.execute("DELETE FROM tribe_events WHERE appearance_id IN (SELECT id FROM appearances WHERE season_number = ?)", (number,))
    conn.execute("DELETE FROM episodes WHERE season_number = ?", (number,))
    conn.executemany("INSERT INTO episodes (season_number, number) VALUES (?, ?)", [(number, e) for e in season_episodes])

    last_aired = max((int(r["episode"]) for r in boots), default=0)
    in_game = defaultdict(set)
    for r in boots:
        if r["game_status"] in IN_GAME:
            in_game[r["castaway_id"]].add(int(r["episode"]))
    fill_quiet_episodes(in_game, {int(r["episode"]) for r in boots},
                        {r["castaway_id"]: int(r["episode"]) for r in data["castaways"]
                         if r["season"] == number and r.get("episode") is not None})
    result_of = {r["castaway_id"]: r.get("result") for r in data["castaways"] if r["season"] == number}
    finalists = {r["castaway_id"] for r in data["castaways"] if r["season"] == number and r.get("finalist")}
    left_in = {r["castaway_id"]: int(r["episode"]) for r in data["castaways"]
               if r["season"] == number and r.get("episode") is not None
               and exit_how(r.get("result")) in ("voted", "quit", "medical")}
    # Written in the order they left, so that two exits in one episode keep their order (the story, and which
    # Tribal Council is which, read them back by row).
    boot_order = {r["castaway_id"]: r.get("order") for r in data["castaways"] if r["season"] == number}
    for appearance_id, cid in sorted(matched.items(), key=lambda m: (boot_order.get(m[1]) is None, boot_order.get(m[1]) or 0)):
        present = sorted(in_game.get(cid, ()))
        events = roster_events(present, last_aired)
        # Normally the next episode's rows show who is gone. The newest episode may not have them yet.
        if present and present[-1] == last_aired and left_in.get(cid) == last_aired:
            events.append((last_aired, "out"))
        # A finished season ends with its finalists: whoever else is still in the last episode left in it, by a vote,
        # the fire-making or whatever else it was.
        elif complete and len(finalists) >= 2 and present and present[-1] == last_aired and cid not in finalists:
            events.append((last_aired, "out"))
        last_out = max((episode for episode, kind in events if kind == "out"), default=None)
        for episode, kind in events:
            # The file keeps only a player's last exit, so only that one can be described.
            how = exit_how(result_of.get(cid)) if kind == "out" and episode == last_out else None
            conn.execute(
                "INSERT OR REPLACE INTO roster_events (appearance_id, episode, kind, how) VALUES (?, ?, ?, ?)",
                (appearance_id, episode, kind, how))

    known = {_norm_tribe(r["name"]): r["key"] for r in conn.execute(
        "SELECT key, name FROM tribes WHERE season_number = ?", (number,))}
    created = []
    rows_by_castaway = defaultdict(list)
    for r in data["tribe_mapping"]:
        if r["season"] == number and _real_tribe(r):
            rows_by_castaway[r["castaway_id"]].append(r)
    for appearance_id, cid in matched.items():
        previous = None
        for r in sorted(rows_by_castaway.get(cid, ()), key=lambda r: (r.get("day") or 0, r.get("episode") or 0)):
            norm = _norm_tribe(r["tribe"])
            if norm == previous:
                continue
            first = previous is None
            previous = norm
            if first and norm not in known:
                continue  # the wiki's starting tribe stands
            key = _tribe_key(conn, number, r["tribe"], known, created)
            merged = 0 if first else int(r.get("tribe_status") == "Merged")
            conn.execute(
                "INSERT OR REPLACE INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                (appearance_id, 0 if first else int(r["episode"]), key, merged))

    conn.execute("DELETE FROM challenge_wins WHERE season_number = ?", (number,))
    person_of = {cid: appearance_id for appearance_id, cid in matched.items()}
    wins = set()  # (episode, prize, tribe key, appearance id)
    for r in data.get("challenge_results", ()):
        if r["season"] != number or r.get("tribe_status") in OFF_THE_TRIBES:
            continue
        for prize in ("immunity", "reward"):
            # A tribe's win names the tribe; a team's or one player's win names the players.
            if r.get(f"won_tribal_{prize}") and r.get("tribe"):
                wins.add((int(r["episode"]), prize, _tribe_key(conn, number, r["tribe"], known, created), None))
            if (r.get(f"won_team_{prize}") or r.get(f"won_individual_{prize}")) and r["castaway_id"] in person_of:
                wins.add((int(r["episode"]), prize, None, person_of[r["castaway_id"]]))
    conn.executemany(
        "INSERT INTO challenge_wins (season_number, episode, prize, tribe_key, appearance_id) VALUES (?, ?, ?, ?, ?)",
        [(number, *win) for win in wins])

    conn.execute("DELETE FROM player_tallies WHERE season_number = ?", (number,))
    season_rows = {name: [r for r in data.get(name, ()) if r["season"] == number]
                   for name in ("challenge_results", "vote_history")}
    conn.executemany(
        "INSERT INTO player_tallies (season_number, episode, appearance_id, immunity_wins, reward_wins, "
        "votes_against, right_votes, counted_votes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(number, episode, person_of[cid], *(counts[c] for c in TALLY_COLUMNS))
         for (episode, cid), counts in tallies(season_rows["challenge_results"], season_rows["vote_history"]).items()
         if cid in person_of])

    # The final tribal council: each juror's vote for or against each finalist.
    conn.execute("DELETE FROM jury_votes WHERE season_number = ?", (number,))
    conn.executemany(
        "INSERT OR REPLACE INTO jury_votes (season_number, juror_id, finalist_id, vote) VALUES (?, ?, ?, ?)",
        [(number, person_of[r["castaway_id"]], person_of[r["finalist_id"]], int(bool(r.get("vote"))))
         for r in data.get("jury_votes", ()) if r["season"] == number
         and r.get("castaway_id") in person_of and r.get("finalist_id") in person_of])

    # Every vote of every council, so a record can be about one council and not just one episode.
    conn.execute("DELETE FROM tribal_votes WHERE season_number = ?", (number,))
    conn.executemany(
        "INSERT INTO tribal_votes (season_number, episode, council, round, voter_id, target_id, left_id, nullified, tie) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(number, int(r["episode"]), int(r["sog_id"]), int(r.get("vote_order") or 1), person_of[r["castaway_id"]],
          person_of.get(r.get("vote_id")), person_of.get(r.get("voted_out_id")), int(bool(r.get("nullified"))),
          int(bool(r.get("tie"))))
         for r in season_rows["vote_history"] if r.get("castaway_id") in person_of and r.get("sog_id") is not None])

    # Hidden advantages: what each was, and each time it was found, played, passed on or lost.
    conn.execute("DELETE FROM advantages WHERE season_number = ?", (number,))
    conn.execute("DELETE FROM advantage_events WHERE season_number = ?", (number,))
    conn.executemany(
        "INSERT OR REPLACE INTO advantages (season_number, advantage_id, kind) VALUES (?, ?, ?)",
        [(number, int(r["advantage_id"]), r.get("advantage_type") or "Unknown")
         for r in data.get("advantage_details", ()) if r["season"] == number and r.get("advantage_id") is not None])
    conn.executemany(
        "INSERT INTO advantage_events (season_number, advantage_id, sequence, appearance_id, event, episode, played_for_id, "
        "success, votes_nullified) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(number, int(r["advantage_id"]), r.get("sequence_id"), person_of[r["castaway_id"]], r["event"],
          r.get("episode"), person_of.get(r.get("played_for_id")),
          {"Yes": 1, "No": 0}.get(r.get("success")), r.get("votes_nullified"))
         for r in data.get("advantage_movement", ()) if r["season"] == number and r.get("castaway_id") in person_of
         and r.get("advantage_id") is not None and r.get("event")])

    # The season's own numbers, each episode's viewers and rating, and who talked to the camera how often.
    conn.execute("DELETE FROM season_stats WHERE season_number = ?", (number,))
    conn.execute("DELETE FROM episode_ratings WHERE season_number = ?", (number,))
    conn.execute("DELETE FROM confessionals WHERE season_number = ?", (number,))
    for r in data.get("season_summary", ()):
        if r["season"] == number:
            conn.execute(
                "INSERT OR REPLACE INTO season_stats (season_number, n_cast, n_tribes, n_finalists, n_jury, "
                "viewers_premiere, viewers_finale, viewers_mean) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (number, *(r.get(k) for k in ("n_cast", "n_tribes", "n_finalists", "n_jury", "viewers_premiere",
                                              "viewers_finale", "viewers_mean"))))
    conn.executemany(
        "INSERT OR REPLACE INTO episode_ratings (season_number, episode, viewers, rating, n_ratings) VALUES (?, ?, ?, ?, ?)",
        [(number, int(r["episode"]), r.get("viewers"), r.get("imdb_rating"), r.get("n_ratings"))
         for r in data.get("viewers", ()) if r["season"] == number and r.get("episode") is not None])
    talk = defaultdict(int)
    for r in data.get("confessionals", ()):
        if r["season"] == number and r.get("castaway_id") in person_of and r.get("episode") is not None:
            talk[int(r["episode"]), person_of[r["castaway_id"]]] += int(r.get("confessional_count") or 0)
    conn.executemany("INSERT INTO confessionals (season_number, episode, appearance_id, count) VALUES (?, ?, ?, ?)",
                     [(number, episode, aid, n) for (episode, aid), n in talk.items()])

    state = "incomplete" if unmatched else "ready"
    conn.execute(
        "INSERT INTO episode_data_status (season_number, state, tallied, complete) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(season_number) DO UPDATE SET state = excluded.state, tallied = excluded.tallied, "
        "complete = excluded.complete",
        (number, state, int("vote_history" in data), complete))
    conn.commit()
    return state


def import_all(conn, data, progress=None):
    """Import every season in the database. Returns counts by state. A season is all-or-nothing."""
    counts = {"ready": 0, "incomplete": 0}
    for number in [r["number"] for r in conn.execute("SELECT number FROM seasons ORDER BY number")]:
        try:
            state = import_season(conn, number, data)
        except Exception:
            conn.rollback()
            raise
        if state:
            counts[state] += 1
        if progress:
            progress(f"episode data, season {number}")
    return counts
