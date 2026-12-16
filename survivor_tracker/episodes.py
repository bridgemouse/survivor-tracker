"""Episode data from survivoR (https://github.com/doehm/survivoR, MIT licence).

This module only writes the event tables. spoiler.py is the only module that reads them.
"""
import re
import unicodedata
from collections import defaultdict

import httpx

BASE = "https://raw.githubusercontent.com/doehm/survivoR/master/dev/json/"
FILES = ("castaways", "boot_mapping", "tribe_mapping", "episodes")
USER_AGENT = "survivor-tracker/0.1 (+https://github.com/bridgemouse/survivor-tracker)"
IN_GAME = ("In the game", "Returned")
NEW_TRIBE_COLORS = ["#c77dff", "#7bd389", "#f4a261", "#8ecae6", "#e5989b"]
NEW_TRIBE_TEXT = "#10242a"


def fetch_files(client=None):
    """The four JSON files, US version only. Raises httpx errors; callers report them name-free."""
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

    conn.execute("DELETE FROM roster_events WHERE appearance_id IN (SELECT id FROM appearances WHERE season_number = ?)", (number,))
    conn.execute("DELETE FROM tribe_events WHERE appearance_id IN (SELECT id FROM appearances WHERE season_number = ?)", (number,))
    conn.execute("DELETE FROM episodes WHERE season_number = ?", (number,))
    conn.executemany("INSERT INTO episodes (season_number, number) VALUES (?, ?)", [(number, e) for e in season_episodes])

    boots = [r for r in data["boot_mapping"] if r["season"] == number]
    last_aired = max((int(r["episode"]) for r in boots), default=0)
    in_game = defaultdict(set)
    for r in boots:
        if r["game_status"] in IN_GAME:
            in_game[r["castaway_id"]].add(int(r["episode"]))
    result_of = {r["castaway_id"]: r.get("result") for r in data["castaways"] if r["season"] == number}
    for appearance_id, cid in matched.items():
        events = roster_events(sorted(in_game.get(cid, ())), last_aired)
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

    state = "incomplete" if unmatched else "ready"
    conn.execute(
        "INSERT INTO episode_data_status (season_number, state) VALUES (?, ?) "
        "ON CONFLICT(season_number) DO UPDATE SET state = excluded.state", (number, state))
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
