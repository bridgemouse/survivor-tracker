"""The only module allowed to read the `placements` table.

Anything derived from finish order or winners is gated on a season being marked
`watched`. Seasons flagged cast_reveals_winners are locked until watched.
"""
import json
from collections import defaultdict

from . import bio as bio_parse
from . import db, parse

SEASON_SQL = (
    "SELECT s.number, s.title, s.year, s.location, s.themes, s.cast_reveals_winners, w.status "
    "FROM seasons s JOIN watch_status w ON w.season_number = s.number"
)


def _season_dict(row):
    locked = bool(row["cast_reveals_winners"]) and row["status"] != "watched"
    return {
        "number": row["number"],
        "title": row["title"],
        "year": row["year"],
        "location": row["location"],
        "themes": json.loads(row["themes"]),
        "status": row["status"],
        "cast_reveals_winners": bool(row["cast_reveals_winners"]),
        "locked": locked,
    }


def _image(path):
    return f"/img/{path}" if path else None


def _winners(conn):
    """Winner name and headshot, for watched seasons only (gated in the same statement)."""
    return {
        r["season_number"]: (r["name"], _image(r["image_path"]))
        for r in conn.execute(
            "SELECT a.season_number, a.image_path, p.name FROM placements pl "
            "JOIN appearances a ON a.id = pl.appearance_id "
            "JOIN people p ON p.id = a.person_id "
            "JOIN watch_status w ON w.season_number = a.season_number "
            "WHERE pl.finish_position = 1 AND w.status = 'watched'"
        )
    }


def list_seasons(conn, status=None, theme=None, from_=None, to=None):
    winners = _winners(conn)
    out = []
    for row in conn.execute(SEASON_SQL + " ORDER BY s.number"):
        s = _season_dict(row)
        if status and s["status"] != status:
            continue
        if theme and theme not in s["themes"]:
            continue
        if from_ is not None and s["number"] < from_:
            continue
        if to is not None and s["number"] > to:
            continue
        if s["number"] in winners:
            name, image = winners[s["number"]]
            s["winner_name"] = name
            if image:
                s["winner_image"] = image
        out.append(s)
    return out


def season_summary(conn, number):
    row = conn.execute(SEASON_SQL + " WHERE s.number = ?", (number,)).fetchone()
    return _season_dict(row) if row else None


def _watched_seasons_by_person(conn):
    by_person = {}
    for r in conn.execute(
        "SELECT a.person_id, a.season_number FROM appearances a "
        "JOIN watch_status w ON w.season_number = a.season_number "
        "WHERE w.status = 'watched' ORDER BY a.season_number"
    ):
        by_person.setdefault(r["person_id"], []).append(r["season_number"])
    return by_person


def _plain(value):
    """Stored scrape text as shown: rows saved before a parser fix can still carry wiki markup."""
    return parse.clean_wiki(value or "") or None


def _cast_item(row, watched_by_person, season_number):
    return {
        "person_key": row["person_key"],
        "name": row["name"],
        "age": row["age"],
        "hometown": _plain(row["hometown"]),
        "occupation": _plain(row["occupation"]),
        "image": _image(row["image_path"]),
        "tribe": {"name": row["tribe_name"], "color": row["tribe_color"], "text_color": row["tribe_text"]}
        if row["tribe_name"] else None,
        "other_watched_seasons": [
            n for n in watched_by_person.get(row["person_id"], []) if n != season_number
        ],
    }


TRIBE_COLUMNS = "t.name AS tribe_name, t.color AS tribe_color, t.text_color AS tribe_text"
TRIBE_JOIN = (
    "LEFT JOIN starting_tribes st ON st.appearance_id = a.id "
    "LEFT JOIN tribes t ON t.season_number = a.season_number AND t.key = st.key "
)


def _cast_plain(conn, number):
    rows = conn.execute(
        "SELECT a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, "
        f"a.image_path, {TRIBE_COLUMNS} "
        "FROM appearances a JOIN people p ON p.id = a.person_id "
        f"{TRIBE_JOIN}"
        "WHERE a.season_number = ? ORDER BY p.name COLLATE NOCASE, p.wiki_title", (number,)
    ).fetchall()
    watched = _watched_seasons_by_person(conn)
    return [_cast_item(r, watched, number) for r in rows]


def _cast_revealed(conn, number):
    rows = conn.execute(
        "SELECT a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, "
        f"a.image_path, pl.finish_position, {TRIBE_COLUMNS} "
        "FROM appearances a JOIN people p ON p.id = a.person_id "
        "JOIN watch_status w ON w.season_number = a.season_number "
        f"{TRIBE_JOIN}"
        "LEFT JOIN placements pl ON pl.appearance_id = a.id "
        "WHERE a.season_number = ? AND w.status = 'watched' "
        "ORDER BY pl.finish_position IS NULL, pl.finish_position, p.name COLLATE NOCASE", (number,)
    ).fetchall()
    watched = _watched_seasons_by_person(conn)
    out = []
    for r in rows:
        item = _cast_item(r, watched, number)
        item["finish_position"] = r["finish_position"]
        item["is_winner"] = r["finish_position"] == 1
        out.append(item)
    return out


def get_season(conn, number):
    season = season_summary(conn, number)
    if season is None:
        return None
    if season["locked"]:
        season["cast"] = []
    elif season["status"] == "watched":
        season["cast"] = _cast_revealed(conn, number)
    else:
        season["cast"] = _cast_plain(conn, number)
    return season


VISIBLE_APPEARANCE = "(s.cast_reveals_winners = 0 OR w.status = 'watched')"


def search_people(conn, query, limit=25):
    q = query.strip()
    if len(q) < 2:
        return []
    limit = max(1, min(limit, 100))
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    people = conn.execute(
        "SELECT DISTINCT p.id, p.key, p.name, p.wiki_title FROM people p "
        "JOIN appearances a ON a.person_id = p.id "
        "JOIN seasons s ON s.number = a.season_number "
        "JOIN watch_status w ON w.season_number = s.number "
        f"WHERE p.name LIKE ? ESCAPE '\\' AND {VISIBLE_APPEARANCE} "
        "ORDER BY p.name COLLATE NOCASE, p.wiki_title LIMIT ?", (like, limit)
    ).fetchall()
    out = []
    for p in people:
        image = conn.execute(
            "SELECT a.image_path FROM appearances a "
            "JOIN seasons s ON s.number = a.season_number "
            "JOIN watch_status w ON w.season_number = s.number "
            f"WHERE a.person_id = ? AND {VISIBLE_APPEARANCE} "
            "ORDER BY w.status != 'watched', a.id LIMIT 1", (p["id"],)
        ).fetchone()
        watched = conn.execute(
            "SELECT s.number, s.title FROM appearances a "
            "JOIN seasons s ON s.number = a.season_number "
            "JOIN watch_status w ON w.season_number = s.number "
            "WHERE a.person_id = ? AND w.status = 'watched' ORDER BY s.number", (p["id"],)
        ).fetchall()
        out.append({
            "person_key": p["key"],
            "name": p["name"],
            "image": _image(image["image_path"]) if image else None,
            "watched_seasons": [{"number": r["number"], "title": r["title"]} for r in watched],
        })
    return out


def _bio_state(conn, person_key, season_number):
    """Everything the gating decision reads, in one pass. None for any 404 case."""
    person = conn.execute(
        "SELECT id, key, name, wiki_title FROM people WHERE key = ?", (person_key,)
    ).fetchone()
    if person is None:
        return None
    season = season_summary(conn, season_number)
    if season is None or season["locked"]:
        return None
    appearance = conn.execute(
        "SELECT age, hometown, occupation, image_path FROM appearances "
        "WHERE person_id = ? AND season_number = ?", (person["id"], season_number)
    ).fetchone()
    if appearance is None:
        return None
    rows = conn.execute(
        "SELECT s.number, s.title, COALESCE(w.status, 'unwatched') AS status FROM appearances a "
        "JOIN seasons s ON s.number = a.season_number "
        "LEFT JOIN watch_status w ON w.season_number = s.number "
        "WHERE a.person_id = ? ORDER BY s.number", (person["id"],)
    ).fetchall()
    all_seasons = conn.execute(
        "SELECT s.number, s.title, COALESCE(w.status, 'unwatched') AS status FROM seasons s "
        "LEFT JOIN watch_status w ON w.season_number = s.number"
    ).fetchall()
    return {
        "person": person,
        "season": season,
        "appearance": appearance,
        "person_seasons": [{"number": r["number"], "title": r["title"]} for r in rows],
        "watched": {r["number"]: r["status"] == "watched" for r in rows},
        "visible_titles": {r["number"]: r["title"] for r in all_seasons if r["status"] == "watched"},
        "all_titles": {r["number"]: r["title"] for r in all_seasons},
        "hidden_titles": [r["title"] for r in all_seasons if r["status"] != "watched"],
    }


def get_bio(conn, person_key, season_number, load_wikitext, reveal=False):
    """Facts always; bio sections gated per season. Returns None for any 404 case.

    load_wikitext(person_id, wiki_title) is called only after the request is validated. The
    state is read again afterwards and the gating uses the fresh data, so a status change made
    while the wiki was loading is honoured. Hidden sections (and their titles) are never
    included, and unwatched season names are masked in what is shown.
    """
    first = _bio_state(conn, person_key, season_number)
    if first is None:
        return None
    wikitext = load_wikitext(first["person"]["id"], first["person"]["wiki_title"])
    state = _bio_state(conn, person_key, season_number)
    if state is None:
        return None
    person, season, appearance = state["person"], state["season"], state["appearance"]
    person_seasons, watched = state["person_seasons"], state["watched"]
    all_watched = all(watched.values())
    numbers = sorted(watched)
    single_season = len(person_seasons) == 1
    titles = state["all_titles"] if reveal else state["visible_titles"]
    masked = [] if reveal else state["hidden_titles"]

    def season_visible(n):
        # A season's bio often mentions earlier seasons' results, so it needs all of them watched.
        return all(watched.get(m, False) for m in numbers if m <= n)

    infobox = parse.infobox_fields(wikitext, "Contestant") if wikitext else {}
    infobox_hometown = (parse.clean_wiki(infobox.get("hometown", "")) or None) if single_season else None
    infobox_career = (parse.clean_wiki(infobox.get("occupation", "")) or None) if single_season else None
    facts = {
        "age_when_aired": appearance["age"],
        "birthdate": bio_parse.parse_birthdate(wikitext) if wikitext else None,
        "hometown": _plain(appearance["hometown"]) or infobox_hometown,
        "career": _plain(appearance["occupation"]) or infobox_career,
    }

    sections, hidden = [], False
    if wikitext:
        for item in bio_parse.classify(bio_parse.split_sections(wikitext), person_seasons):
            content = bio_parse.clean_text(item["raw"], titles, masked)
            if not content["paragraphs"] and not content["items"]:
                continue
            if reveal:
                visible = True
            elif item["season"] is not None:
                visible = season_visible(item["season"])
            else:
                visible = all_watched
            if visible:
                title = item["title"]
                if title is not None:
                    title = bio_parse.mask_season_names(title, masked)
                sections.append({"title": title, **content})
            else:
                hidden = True

    return {
        "person_key": person["key"],
        "name": person["name"],
        "season": {"number": season["number"], "title": season["title"]},
        "image": _image(appearance["image_path"]),
        "facts": facts,
        "bio": {"available": wikitext is not None, "sections": sections, "more_hidden": hidden},
        "revealed": bool(reveal),
    }


def viewable_appearance(conn, person_key, season_number):
    """The appearance behind a photo request, or None for unknown or locked requests."""
    season = season_summary(conn, season_number)
    if season is None or season["locked"]:
        return None
    return conn.execute(
        "SELECT p.id AS person_id, p.wiki_title, a.key AS appearance_key FROM people p "
        "JOIN appearances a ON a.person_id = p.id WHERE p.key = ? AND a.season_number = ?",
        (person_key, season_number),
    ).fetchone()


def _road_seasons(conn, target, winners_only):
    """Earlier seasons feeding `target`'s cast. Returns season facts only, never who.

    winners_only: seasons its players won (used when the cast itself is a secret, where
    listing every season played would let overlapping faces give the cast away).
    """
    sql = (
        "SELECT DISTINCT s.number, s.title, w.status FROM appearances a "
        "JOIN seasons s ON s.number = a.season_number "
        "JOIN watch_status w ON w.season_number = s.number "
    )
    if winners_only:
        sql += "JOIN placements pl ON pl.appearance_id = a.id AND pl.finish_position = 1 "
    sql += (
        "WHERE a.season_number < ? AND a.person_id IN "
        "(SELECT person_id FROM appearances WHERE season_number = ?) ORDER BY s.number"
    )
    return [dict(r) for r in conn.execute(sql, (target, target))]


def roads(conn):
    """What to watch before each returnee season, winners-only casts first."""
    out = []
    for season in list_seasons(conn):
        winners_only = season["cast_reveals_winners"]
        if not winners_only and "returnee" not in season["themes"]:
            continue
        needed = _road_seasons(conn, season["number"], winners_only)
        if needed:
            out.append({
                "season": {"number": season["number"], "title": season["title"]},
                "kind": "winners" if winners_only else "returnees",
                "seasons": needed,
                "watched": sum(s["status"] == "watched" for s in needed),
                "total": len(needed),
            })
    return sorted(out, key=lambda r: (r["kind"] != "winners", r["season"]["number"]))


class EpisodeError(Exception):
    """A refused episode request. `code` is not_in_progress, locked, no_episode_data, confirm_required or no_such_episode."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _in_progress(conn, number):
    season = season_summary(conn, number)
    if season is None:
        return None
    if season["status"] != "in_progress":
        raise EpisodeError("not_in_progress")
    if season["locked"]:  # a cast of past winners gives the winners away until the season is watched
        raise EpisodeError("locked")
    return season


def _position(conn, number):
    row = conn.execute("SELECT episode FROM episode_position WHERE season_number = ?", (number,)).fetchone()
    return row["episode"] if row else 1


def _data_state(conn, number):
    row = conn.execute("SELECT state FROM episode_data_status WHERE season_number = ?", (number,)).fetchone()
    return row["state"] if row else None


AHEAD = 3  # episodes a user may finish before their data arrives


def newest_imported(conn):
    """The highest season that has episode data, or None. A later season may be listed before it has any."""
    return conn.execute("SELECT MAX(season_number) AS n FROM episode_data_status").fetchone()["n"]


def data_span(conn, number):
    """(complete, last episode in the data). complete is None for a season imported before it was recorded."""
    status = conn.execute("SELECT complete FROM episode_data_status WHERE season_number = ?", (number,)).fetchone()
    last = conn.execute("SELECT MAX(number) AS last FROM episodes WHERE season_number = ?", (number,)).fetchone()
    return (status["complete"] if status else None), last["last"]


def _view(conn, number):
    """The episode to show, and how it stands against the data: (episode, waiting, finished)."""
    saved = _position(conn, number)
    complete, last = data_span(conn, number)
    if last is not None and complete == 0 and saved - 1 > last:
        return saved, {"through": last}, False  # the only case that says where the data ends
    if last is not None and complete == 1 and saved > last:
        return last + 1, None, True  # the season ended while the user was ahead of the data
    return saved, None, False


def _left_before(conn, number, episode):
    """{appearance id: episode they left} for those out after the episodes before `episode`."""
    left = {}
    for e in conn.execute(
        "SELECT re.appearance_id, re.episode, re.kind FROM roster_events re "
        "JOIN appearances a ON a.id = re.appearance_id "
        "WHERE a.season_number = ? AND re.episode < ? ORDER BY re.episode, re.rowid", (number, episode)
    ):
        if e["kind"] == "out":
            left[e["appearance_id"]] = e["episode"]
        else:
            left.pop(e["appearance_id"], None)
    return left


def _season_people(conn, number):
    """{appearance id: roster item without a tribe}, in name order."""
    watched = _watched_seasons_by_person(conn)
    return {
        r["id"]: _cast_item({**dict(r), "tribe_name": None, "tribe_color": None, "tribe_text": None}, watched, number)
        for r in conn.execute(
            "SELECT a.id, a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, a.image_path "
            "FROM appearances a JOIN people p ON p.id = a.person_id WHERE a.season_number = ? "
            "ORDER BY p.name COLLATE NOCASE, p.wiki_title", (number,))
    }


def _roster_at(conn, number, episode):
    """Who is where after the episodes before `episode`: only events earlier than it count."""
    rows = conn.execute(
        "SELECT a.id, a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, "
        "a.image_path, st.key AS start_key "
        "FROM appearances a JOIN people p ON p.id = a.person_id "
        "LEFT JOIN starting_tribes st ON st.appearance_id = a.id "
        "WHERE a.season_number = ? ORDER BY p.name COLLATE NOCASE, p.wiki_title", (number,)
    ).fetchall()
    tribes = {r["key"]: r for r in conn.execute(
        "SELECT key, name, color, text_color FROM tribes WHERE season_number = ?", (number,))}
    tribe_of = {r["id"]: r["start_key"] for r in rows}
    left = _left_before(conn, number, episode)
    for e in conn.execute(
        "SELECT te.appearance_id, te.tribe_key FROM tribe_events te "
        "JOIN appearances a ON a.id = te.appearance_id "
        "WHERE a.season_number = ? AND te.episode < ? ORDER BY te.episode", (number, episode)
    ):
        tribe_of[e["appearance_id"]] = e["tribe_key"]

    watched = _watched_seasons_by_person(conn)
    groups, out = {}, []
    for r in rows:
        tribe = tribes.get(tribe_of[r["id"]])
        item = _cast_item({
            **dict(r),
            "tribe_name": tribe["name"] if tribe else None,
            "tribe_color": tribe["color"] if tribe else None,
            "tribe_text": tribe["text_color"] if tribe else None,
        }, watched, number)
        if r["id"] in left:
            item["left_episode"] = left[r["id"]]
            out.append(item)
        else:
            groups.setdefault(tribe_of[r["id"]], (tribe, []))[1].append(item)
    ordered = sorted(groups.values(), key=lambda g: (g[0] is None, g[0]["name"].casefold() if g[0] else ""))
    out.sort(key=lambda i: (i["left_episode"], i["name"].casefold()))
    return {
        "tribes": [
            {"name": t["name"] if t else None, "color": t["color"] if t else None,
             "text_color": t["text_color"] if t else None, "members": members}
            for t, members in ordered
        ],
        "out": out,
    }


def whos_who(conn, number):
    """The cast as of the saved episode. None for an unknown season; EpisodeError unless in progress."""
    if _in_progress(conn, number) is None:
        return None
    episode, waiting, finished = _view(conn, number)
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "tribes": [], "out": []}
    return {"episode": episode, "data": "ready", "waiting": waiting, "finished": finished,
            **_roster_at(conn, number, episode)}


def scores(conn, number):
    """Each player's totals over the finished episodes. None for an unknown season; EpisodeError unless in progress."""
    if _in_progress(conn, number) is None:
        return None
    episode, waiting, _ = _view(conn, number)
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "tallied": False, "players": []}
    # The import records that it counted votes. Rows also prove it, for databases filled before the flag existed;
    # the flag is what covers a season with nothing to count yet.
    tallied = conn.execute(
        "SELECT 1 FROM episode_data_status WHERE season_number = ? AND tallied = 1 "
        "UNION SELECT 1 FROM player_tallies WHERE season_number = ? LIMIT 1", (number, number)).fetchone() is not None
    totals = {r["appearance_id"]: r for r in conn.execute(
        "SELECT appearance_id, SUM(immunity_wins) AS immunity, SUM(reward_wins) AS reward, "
        "SUM(votes_against) AS votes_against, SUM(right_votes) AS right_total, SUM(counted_votes) AS counted "
        "FROM player_tallies WHERE season_number = ? AND episode < ? GROUP BY appearance_id", (number, episode))}
    left = _left_before(conn, number, episode)
    players = []
    for appearance_id, person in _season_people(conn, number).items():
        total = totals.get(appearance_id)
        players.append({
            **person,
            "immunity": total["immunity"] if total else 0,
            "reward": total["reward"] if total else 0,
            "votes_against": total["votes_against"] if total else 0,
            "right": total["right_total"] if total else 0,
            "counted": total["counted"] if total else 0,
            "left_episode": left.get(appearance_id),
        })
    return {"episode": episode, "data": "ready", "waiting": waiting, "tallied": tallied, "players": players}


def set_episode(conn, number, episode, confirm=False):
    """Move the saved episode. In a complete season the episode after the last means the season is finished."""
    if _in_progress(conn, number) is None:
        return None
    last = conn.execute(
        "SELECT MAX(number) AS last FROM episodes WHERE season_number = ?", (number,)).fetchone()["last"]
    if _data_state(conn, number) != "ready" or last is None:
        raise EpisodeError("no_episode_data")
    open_season = data_span(conn, number)[0] == 0
    if episode < 1 or episode > last + 1 + (AHEAD if open_season else 0):
        raise EpisodeError("no_such_episode")
    if episode > _position(conn, number) + 1 and not confirm:
        raise EpisodeError("confirm_required")
    stored = episode if open_season else min(episode, last)
    conn.execute(
        "INSERT INTO episode_position (season_number, episode, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(season_number) DO UPDATE SET episode = excluded.episode, updated_at = excluded.updated_at",
        (number, stored, db.now_iso()),
    )
    conn.commit()
    return {"episode": stored, "season_complete": not open_season and episode == last + 1}


def _by_name(person):
    return person["name"].casefold()


def _story_at(conn, number, episode):
    """What happened in each episode before `episode`, newest first. Only earlier events are read."""
    people = _season_people(conn, number)
    tribes = {r["key"]: r for r in conn.execute(
        "SELECT key, name, color, text_color FROM tribes WHERE season_number = ?", (number,))}

    def tribe_info(key):
        t = tribes.get(key)
        return {"name": t["name"] if t else None, "color": t["color"] if t else None,
                "text_color": t["text_color"] if t else None}

    roster = defaultdict(list)
    for e in conn.execute(
        "SELECT re.appearance_id, re.episode, re.kind, re.how FROM roster_events re "
        "JOIN appearances a ON a.id = re.appearance_id "
        "WHERE a.season_number = ? AND re.episode < ? ORDER BY re.episode, re.rowid", (number, episode)
    ):
        roster[e["episode"]].append(e)
    all_moves = conn.execute(
        "SELECT te.appearance_id, te.episode, te.tribe_key, te.merged FROM tribe_events te "
        "JOIN appearances a ON a.id = te.appearance_id WHERE a.season_number = ? AND te.episode >= 1", (number,)
    ).fetchall()
    # Only the first episode with merged moves is the merge; a later one is a player joining the merged tribe.
    merge_episode = min((m["episode"] for m in all_moves if m["merged"]), default=None)
    moves = defaultdict(list)
    for m in all_moves:
        if m["episode"] < episode:
            moves[m["episode"]].append(m)

    wins = defaultdict(lambda: {"immunity": (set(), set()), "reward": (set(), set())})  # (tribe keys, people)
    for w in conn.execute(
        "SELECT episode, prize, tribe_key, appearance_id FROM challenge_wins "
        "WHERE season_number = ? AND episode < ?", (number, episode)
    ):
        keys, winners = wins[w["episode"]][w["prize"]]
        if w["tribe_key"] is None:
            winners.add(w["appearance_id"])
        else:
            keys.add(w["tribe_key"])

    def challenge_item(prize, keys, winners):
        return {"kind": "challenge", "prize": prize,
                "tribes": sorted((tribe_info(key) for key in keys), key=lambda t: (t["name"] or "").casefold()),
                "people": sorted((people[a] for a in winners), key=_by_name)}

    def challenge_items(e):
        if e not in wins:
            return []
        reward, immunity = wins[e]["reward"], wins[e]["immunity"]
        # "both": one challenge for both prizes, won by the same side.
        found = [("both", reward)] if reward == immunity else [("reward", reward), ("immunity", immunity)]
        items = []
        for prize, (keys, winners) in found:
            # A tribe's win and a player's win are separate items, because the screen words them differently.
            if keys:
                items.append(challenge_item(prize, keys, ()))
            if winners:
                items.append(challenge_item(prize, (), winners))
        return items

    entries = []
    for e in sorted(set(roster) | set(moves) | set(wins), reverse=True):
        returning = {r["appearance_id"] for r in roster[e] if r["kind"] == "back"}
        merged, ordinary = [], []
        for m in moves[e]:
            if m["merged"] and e == merge_episode:
                merged.append(m)
            elif m["appearance_id"] not in returning:  # a returning player joining a tribe is just a return
                ordinary.append(m)
        items = []
        if merged:
            keys = [m["tribe_key"] for m in merged]
            items.append({"kind": "merge", "tribe": tribe_info(max(sorted(set(keys)), key=keys.count)),
                          "count": len(merged)})
        groups = defaultdict(list)
        for m in ordinary:
            groups[m["tribe_key"]].append(people[m["appearance_id"]])
        moved = sum(len(members) for members in groups.values())
        if moved == 1:
            key, members = next(iter(groups.items()))
            items.append({"kind": "move", "person": members[0], "tribe": tribe_info(key)})
        elif moved > 1:
            swap = [{**tribe_info(key), "members": sorted(members, key=_by_name)}
                    for key, members in groups.items()]
            items.append({"kind": "swap", "tribes": sorted(swap, key=lambda t: (t["name"] or "").casefold())})
        items.extend(challenge_items(e))
        for kind in ("out", "back"):
            for r in sorted((r for r in roster[e] if r["kind"] == kind),
                            key=lambda r: _by_name(people[r["appearance_id"]])):
                person = people[r["appearance_id"]]
                items.append({"kind": "exit", "person": person, "how": r["how"]} if kind == "out"
                             else {"kind": "return", "person": person})
        if items:
            entries.append({"episode": e, "items": items})
    return entries


def story(conn, number):
    """The log of finished episodes. None for an unknown season; EpisodeError unless in progress."""
    if _in_progress(conn, number) is None:
        return None
    episode, waiting, _ = _view(conn, number)
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "entries": []}
    return {"episode": episode, "data": "ready", "waiting": waiting, "entries": _story_at(conn, number, episode)}
