"""The only module allowed to read the `placements` table.

Anything derived from finish order or winners is gated on a season being marked
`watched`. Seasons flagged cast_reveals_winners are locked until watched.

What has been watched differs between households, so every function that depends on it takes the
household asking. It is required on purpose: there is no list to fall back to.
"""
import json
from collections import defaultdict

from . import bio as bio_parse
from . import db, parse

# One household's status for every season; a season it has never touched is unwatched. Takes the household.
WATCH = (
    "(SELECT sn.number AS season_number, COALESCE(x.status, 'unwatched') AS status FROM seasons sn "
    "LEFT JOIN watch_status x ON x.season_number = sn.number AND x.household_id = ?)"
)

SEASON_SQL = (
    "SELECT s.number, s.title, s.year, s.location, s.themes, s.cast_reveals_winners, w.status "
    f"FROM seasons s JOIN {WATCH} w ON w.season_number = s.number"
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


def _winners(conn, household):
    """Winner name and headshot, for watched seasons only (gated in the same statement)."""
    return {
        r["season_number"]: (r["name"], _image(r["image_path"]))
        for r in conn.execute(
            "SELECT a.season_number, a.image_path, p.name FROM placements pl "
            "JOIN appearances a ON a.id = pl.appearance_id "
            "JOIN people p ON p.id = a.person_id "
            f"JOIN {WATCH} w ON w.season_number = a.season_number "
            "WHERE pl.finish_position = 1 AND w.status = 'watched'", (household,)
        )
    }


def list_seasons(conn, household, status=None, theme=None, from_=None, to=None):
    winners = _winners(conn, household)
    out = []
    for row in conn.execute(SEASON_SQL + " ORDER BY s.number", (household,)):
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


def season_summary(conn, household, number):
    row = conn.execute(SEASON_SQL + " WHERE s.number = ?", (household, number)).fetchone()
    return _season_dict(row) if row else None


def _watched_seasons_by_person(conn, household):
    by_person = {}
    for r in conn.execute(
        "SELECT a.person_id, a.season_number FROM appearances a "
        f"JOIN {WATCH} w ON w.season_number = a.season_number "
        "WHERE w.status = 'watched' ORDER BY a.season_number", (household,)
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


def _cast_plain(conn, household, number):
    rows = conn.execute(
        "SELECT a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, "
        f"a.image_path, {TRIBE_COLUMNS} "
        "FROM appearances a JOIN people p ON p.id = a.person_id "
        f"{TRIBE_JOIN}"
        "WHERE a.season_number = ? ORDER BY p.name COLLATE NOCASE, p.wiki_title", (number,)
    ).fetchall()
    watched = _watched_seasons_by_person(conn, household)
    return [_cast_item(r, watched, number) for r in rows]


def _cast_revealed(conn, household, number):
    rows = conn.execute(
        "SELECT a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, "
        f"a.image_path, pl.finish_position, {TRIBE_COLUMNS} "
        "FROM appearances a JOIN people p ON p.id = a.person_id "
        f"JOIN {WATCH} w ON w.season_number = a.season_number "
        f"{TRIBE_JOIN}"
        "LEFT JOIN placements pl ON pl.appearance_id = a.id "
        "WHERE a.season_number = ? AND w.status = 'watched' "
        "ORDER BY pl.finish_position IS NULL, pl.finish_position, p.name COLLATE NOCASE", (household, number)
    ).fetchall()
    watched = _watched_seasons_by_person(conn, household)
    out = []
    for r in rows:
        item = _cast_item(r, watched, number)
        item["finish_position"] = r["finish_position"]
        item["is_winner"] = r["finish_position"] == 1
        out.append(item)
    return out


def get_season(conn, household, number):
    season = season_summary(conn, household, number)
    if season is None:
        return None
    if season["locked"]:
        season["cast"] = []
    elif season["status"] == "watched":
        season["cast"] = _cast_revealed(conn, household, number)
    else:
        season["cast"] = _cast_plain(conn, household, number)
    return season


VISIBLE_APPEARANCE = "(s.cast_reveals_winners = 0 OR w.status = 'watched')"


def search_people(conn, household, query, limit=25):
    q = query.strip()
    if len(q) < 2:
        return []
    limit = max(1, min(limit, 100))
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    people = conn.execute(
        "SELECT DISTINCT p.id, p.key, p.name, p.wiki_title FROM people p "
        "JOIN appearances a ON a.person_id = p.id "
        "JOIN seasons s ON s.number = a.season_number "
        f"JOIN {WATCH} w ON w.season_number = s.number "
        f"WHERE p.name LIKE ? ESCAPE '\\' AND {VISIBLE_APPEARANCE} "
        "ORDER BY p.name COLLATE NOCASE, p.wiki_title LIMIT ?", (household, like, limit)
    ).fetchall()
    out = []
    for p in people:
        # Only appearances the household may see: no age, place or season of a cast it has not watched.
        seen = conn.execute(
            "SELECT s.number, s.title, a.age, a.image_path, w.status, pl.finish_position FROM appearances a "
            "JOIN seasons s ON s.number = a.season_number "
            f"JOIN {WATCH} w ON w.season_number = s.number "
            "LEFT JOIN placements pl ON pl.appearance_id = a.id "
            f"WHERE a.person_id = ? AND {VISIBLE_APPEARANCE} "
            "ORDER BY w.status != 'watched', a.id", (household, p["id"])
        ).fetchall()
        first = seen[0] if seen else None
        watched = [r for r in seen if r["status"] == "watched"]
        item = {
            "person_key": p["key"],
            "name": p["name"],
            "image": _image(first["image_path"]) if first else None,
            "watched_seasons": [{"number": r["number"], "title": r["title"]} for r in sorted(watched, key=lambda r: r["number"])],
            # The bio opens on this season, as if it had been tapped in that season's cast.
            "bio_season": {"number": first["number"], "title": first["title"]} if first else None,
            "ages": [{"season": r["number"], "age": r["age"]} for r in sorted(seen, key=lambda r: r["number"])
                     if r["age"] is not None],
        }
        if first and first["status"] == "watched":
            item["finish_position"] = first["finish_position"]
            item["is_winner"] = first["finish_position"] == 1
        out.append(item)
    return out


def _bio_state(conn, household, person_key, season_number):
    """Everything the gating decision reads, in one pass. None for any 404 case."""
    person = conn.execute(
        "SELECT id, key, name, wiki_title FROM people WHERE key = ?", (person_key,)
    ).fetchone()
    if person is None:
        return None
    season = season_summary(conn, household, season_number)
    if season is None or season["locked"]:
        return None
    appearance = conn.execute(
        "SELECT age, hometown, occupation, image_path FROM appearances "
        "WHERE person_id = ? AND season_number = ?", (person["id"], season_number)
    ).fetchone()
    if appearance is None:
        return None
    rows = conn.execute(
        "SELECT s.number, s.title, w.status FROM appearances a "
        "JOIN seasons s ON s.number = a.season_number "
        f"JOIN {WATCH} w ON w.season_number = s.number "
        "WHERE a.person_id = ? ORDER BY s.number", (household, person["id"])
    ).fetchall()
    all_seasons = conn.execute(
        "SELECT s.number, s.title, w.status FROM seasons s "
        f"JOIN {WATCH} w ON w.season_number = s.number", (household,)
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


def get_bio(conn, household, person_key, season_number, load_wikitext, reveal=False):
    """Facts always; bio sections gated per season. Returns None for any 404 case.

    load_wikitext(person_id, wiki_title) is called only after the request is validated. The
    state is read again afterwards and the gating uses the fresh data, so a status change made
    while the wiki was loading is honoured. Hidden sections (and their titles) are never
    included, and unwatched season names are masked in what is shown.
    """
    first = _bio_state(conn, household, person_key, season_number)
    if first is None:
        return None
    wikitext = load_wikitext(first["person"]["id"], first["person"]["wiki_title"])
    state = _bio_state(conn, household, person_key, season_number)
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

    # Every headshot from a season whose cast may be shown, as the search and the cast lists already do: no photo
    # says that someone played a season that is hidden.
    shots = [{"season": r["number"], "title": titles.get(r["number"]), "image": _image(r["image_path"])}
             for r in conn.execute(
                 "SELECT s.number, a.image_path FROM appearances a JOIN seasons s ON s.number = a.season_number "
                 f"JOIN {WATCH} w ON w.season_number = s.number "
                 f"WHERE a.person_id = ? AND {VISIBLE_APPEARANCE} AND a.image_path IS NOT NULL ORDER BY s.number",
                 (household, person["id"]))]
    return {
        "person_key": person["key"],
        "name": person["name"],
        "season": {"number": season["number"], "title": season["title"]},
        "image": _image(appearance["image_path"]),
        "photos": shots,
        "facts": facts,
        "bio": {"available": wikitext is not None, "sections": sections, "more_hidden": hidden},
        "revealed": bool(reveal),
    }


def viewable_appearance(conn, household, person_key, season_number):
    """The appearance behind a photo request, or None for unknown or locked requests."""
    season = season_summary(conn, household, season_number)
    if season is None or season["locked"]:
        return None
    return conn.execute(
        "SELECT p.id AS person_id, p.wiki_title, a.key AS appearance_key FROM people p "
        "JOIN appearances a ON a.person_id = p.id WHERE p.key = ? AND a.season_number = ?",
        (person_key, season_number),
    ).fetchone()


def _road_seasons(conn, household, target, winners_only):
    """Earlier seasons feeding `target`'s cast. Returns season facts only, never who.

    winners_only: seasons its players won (used when the cast itself is a secret, where
    listing every season played would let overlapping faces give the cast away).
    """
    sql = (
        "SELECT DISTINCT s.number, s.title, w.status FROM appearances a "
        "JOIN seasons s ON s.number = a.season_number "
        f"JOIN {WATCH} w ON w.season_number = s.number "
    )
    if winners_only:
        sql += "JOIN placements pl ON pl.appearance_id = a.id AND pl.finish_position = 1 "
    sql += (
        "WHERE a.season_number < ? AND a.person_id IN "
        "(SELECT person_id FROM appearances WHERE season_number = ?) ORDER BY s.number"
    )
    return [dict(r) for r in conn.execute(sql, (household, target, target))]


def roads(conn, household):
    """What to watch before each returnee season, winners-only casts first."""
    out = []
    for season in list_seasons(conn, household):
        winners_only = season["cast_reveals_winners"]
        if not winners_only and "returnee" not in season["themes"]:
            continue
        needed = _road_seasons(conn, household, season["number"], winners_only)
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


def _in_progress(conn, household, number):
    season = season_summary(conn, household, number)
    if season is None:
        return None
    if season["status"] != "in_progress":
        raise EpisodeError("not_in_progress")
    if season["locked"]:  # a cast of past winners gives the winners away until the season is watched
        raise EpisodeError("locked")
    return season


def _position(conn, household, number):
    row = conn.execute("SELECT episode FROM episode_position WHERE household_id = ? AND season_number = ?",
                       (household, number)).fetchone()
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


def _view(conn, household, number):
    """The episode to show, and how it stands against the data: (episode, waiting, finished)."""
    saved = _position(conn, household, number)
    complete, last = data_span(conn, number)
    if last is not None and complete == 0 and saved - 1 > last:
        return saved, {"through": last}, False  # the only case that says where the data ends
    if last is not None and complete == 1 and saved > last:
        return last + 1, None, True  # the season ended while the user was ahead of the data
    return saved, None, False


def official_episodes(conn, number):
    """Episodes whose results are in: listed in the data, with an immunity win or an exit recorded."""
    if _data_state(conn, number) != "ready":
        return set()
    return {r["number"] for r in conn.execute(
        "SELECT e.number FROM episodes e WHERE e.season_number = ? AND ("
        "EXISTS (SELECT 1 FROM challenge_wins w WHERE w.season_number = e.season_number "
        "AND w.episode = e.number AND w.prize = 'immunity') OR "
        "EXISTS (SELECT 1 FROM roster_events re JOIN appearances a ON a.id = re.appearance_id "
        "WHERE a.season_number = e.season_number AND re.episode = e.number AND re.kind = 'out'))", (number,))}


def _left_before(conn, household, number, episode):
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
    # Exits this household tapped in, until the official results cover that episode.
    official = official_episodes(conn, number)
    for e in conn.execute(
        "SELECT appearance_id, episode FROM manual_results WHERE household_id = ? AND season_number = ? "
        "AND kind = 'exit' AND episode < ? ORDER BY episode", (household, number, episode)
    ):
        if e["episode"] not in official:
            left.setdefault(e["appearance_id"], e["episode"])
    # And those typed in as the result of a Tribal Council or the fire-making when its step was finished. Where the
    # data now lists exits for the episode, it covers the first steps that sent someone home, and wins for those.
    manual = {r["episode"] for r in conn.execute(
        "SELECT episode FROM manual_episodes WHERE household_id = ? AND season_number = ?", (household, number))}
    covered = {}
    for e in official:
        if e < episode:
            covered[e] = conn.execute(
                "SELECT COUNT(*) AS n FROM roster_events re JOIN appearances a ON a.id = re.appearance_id "
                "WHERE a.season_number = ? AND re.episode = ? AND re.kind = 'out'", (number, e)).fetchone()["n"]
    sent_home = {}
    for d in conn.execute("SELECT episode, step FROM step_done WHERE household_id = ? AND season_number = ? "
                          "ORDER BY rowid", (household, number)):
        if _kind(d["step"]) in ("tribal", "fire"):
            sent_home.setdefault(d["episode"], []).append(d["step"])
    for e in conn.execute(
        "SELECT appearance_id, episode, step FROM step_results WHERE household_id = ? AND season_number = ? "
        "AND (step LIKE 'tribal%' OR step = 'fire') AND appearance_id IS NOT NULL AND episode < ? ORDER BY episode",
        (household, number, episode)
    ):
        if e["episode"] in manual:  # typed in whole for the episode: that replaces the steps
            continue
        if e["step"] in sent_home.get(e["episode"], [])[:covered.get(e["episode"], 0)]:
            continue
        left.setdefault(e["appearance_id"], e["episode"])
    return left


def _season_people(conn, household, number):
    """{appearance id: roster item without a tribe}, in name order."""
    watched = _watched_seasons_by_person(conn, household)
    return {
        r["id"]: _cast_item({**dict(r), "tribe_name": None, "tribe_color": None, "tribe_text": None}, watched, number)
        for r in conn.execute(
            "SELECT a.id, a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, a.image_path "
            "FROM appearances a JOIN people p ON p.id = a.person_id WHERE a.season_number = ? "
            "ORDER BY p.name COLLATE NOCASE, p.wiki_title", (number,))
    }


def _outcasts_before(conn, number, episode):
    """{appearance id: (episode first out, episode they came back)} for those out, back and, since, out again.

    A twist like the Outcasts: voted out early, returned for a challenge, then out for good. Only events earlier than
    `episode` count, so a return is not known before it has happened.
    """
    first_out, returned = {}, {}
    for e in conn.execute(
        "SELECT re.appearance_id, re.episode, re.kind FROM roster_events re JOIN appearances a ON a.id = re.appearance_id "
        "WHERE a.season_number = ? AND re.episode < ? ORDER BY re.episode, re.rowid", (number, episode)
    ):
        if e["kind"] == "out":
            first_out.setdefault(e["appearance_id"], e["episode"])
        else:
            returned[e["appearance_id"]] = e["episode"]
    return {i: (ep, returned[i]) for i, ep in first_out.items() if i in returned}


def _roster_at(conn, household, number, episode):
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
    left = _left_before(conn, household, number, episode)
    outcasts = _outcasts_before(conn, number, episode)
    for e in conn.execute(
        "SELECT te.appearance_id, te.tribe_key FROM tribe_events te "
        "JOIN appearances a ON a.id = te.appearance_id "
        "WHERE a.season_number = ? AND te.episode < ? ORDER BY te.episode", (number, episode)
    ):
        tribe_of[e["appearance_id"]] = e["tribe_key"]

    watched = _watched_seasons_by_person(conn, household)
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
            if r["id"] in outcasts and outcasts[r["id"]][0] < left[r["id"]]:
                # first out then; the Outcasts until they came back; out again at left_episode
                item["outcast_from"], item["outcast_until"] = outcasts[r["id"]]
            out.append(item)
        else:
            groups.setdefault(tribe_of[r["id"]], (tribe, []))[1].append(item)
    ordered = sorted(groups.values(), key=lambda g: (g[0] is None, g[0]["name"].casefold() if g[0] else ""))
    out.sort(key=lambda i: (i["left_episode"], i["name"].casefold()))
    return {
        "tribes": [
            {"key": t["key"] if t else None, "name": t["name"] if t else None, "color": t["color"] if t else None,
             "text_color": t["text_color"] if t else None, "members": members}
            for t, members in ordered
        ],
        "out": out,
    }


def _shown(conn, household, number, episode=None):
    """(episode to show, waiting, finished, review) for a season, or None when there is no such season.

    A season being watched shows where the household is. A watched season is read back: any episode, the end of the
    finale by default, whatever the household's own position (which it never changes). Anything else is refused.
    """
    season = season_summary(conn, household, number)
    if season is None:
        return None
    if season["status"] == "watched" and not season["locked"]:
        complete, last = data_span(conn, number)
        if last is None:
            return 1, None, False, True
        end = last + 1 if complete == 1 else last  # past the last episode: the season is over
        shown = end if episode is None else min(max(episode, 1), end)
        return shown, None, complete == 1 and shown == last + 1, True
    if _in_progress(conn, household, number) is None:
        return None
    return (*_view(conn, household, number), False)


def _review_facts(conn, household, number):
    """What the screens of a watched season need besides the episode: where it ends, and whether games were played."""
    complete, last = data_span(conn, number)
    end = None if last is None else (last + 1 if complete == 1 else last)
    played = conn.execute("SELECT 1 FROM votes v JOIN viewers w ON w.id = v.viewer_id "
                          "WHERE w.household_id = ? AND v.season_number = ? LIMIT 1", (household, number)).fetchone()
    return {"review": True, "end": end, "played": played is not None}


def whos_who(conn, household, number, episode=None):
    """The cast as of the saved episode (or, for a watched season, the one asked for). None for an unknown season."""
    shown = _shown(conn, household, number, episode)
    if shown is None:
        return None
    episode, waiting, finished, review = shown
    extra = {**_review_facts(conn, household, number), "over": finished} if review else {}  # over: read to the result
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "tribes": [], "out": [], **extra}
    return {"episode": episode, "data": "ready", "waiting": waiting, "finished": finished and not review,
            **_roster_at(conn, household, number, episode), **extra}


def scores(conn, household, number, episode=None):
    """Each player's totals over the finished episodes. None for an unknown season."""
    shown = _shown(conn, household, number, episode)
    if shown is None:
        return None
    episode, waiting, _, _ = shown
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
    left = _left_before(conn, household, number, episode)
    players = []
    for appearance_id, person in _season_people(conn, household, number).items():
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


def set_episode(conn, household, number, episode, confirm=False):
    """Move the saved episode. In a complete season the episode after the last means the season is finished."""
    if _in_progress(conn, household, number) is None:
        return None
    last = conn.execute(
        "SELECT MAX(number) AS last FROM episodes WHERE season_number = ?", (number,)).fetchone()["last"]
    if _data_state(conn, number) != "ready" or last is None:
        raise EpisodeError("no_episode_data")
    open_season = data_span(conn, number)[0] == 0
    if episode < 1 or episode > last + 1 + (AHEAD if open_season else 0):
        raise EpisodeError("no_such_episode")
    position = _position(conn, household, number)
    if episode > position + 1 and not confirm:
        raise EpisodeError("confirm_required")
    stored = episode if open_season else min(episode, last)
    conn.execute(
        "INSERT INTO episode_reached (household_id, season_number, episode) VALUES (?, ?, ?) "
        "ON CONFLICT(household_id, season_number) DO UPDATE SET episode = max(episode, excluded.episode)",
        (household, number, max(position, episode)),
    )
    conn.execute(
        "INSERT INTO episode_position (household_id, season_number, episode, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(household_id, season_number) DO UPDATE SET episode = excluded.episode, "
        "updated_at = excluded.updated_at",
        (household, number, stored, db.now_iso()),
    )
    conn.commit()
    return {"episode": stored, "season_complete": not open_season and episode == last + 1}


def _reached(conn, household, number):
    """The furthest episode this household has been at, counting where it is now."""
    row = conn.execute("SELECT episode FROM episode_reached WHERE household_id = ? AND season_number = ?",
                       (household, number)).fetchone()
    return max(row["episode"] if row else 1, _position(conn, household, number))


def _game_position(conn, household, number):
    """(episode shown, whether it can still be voted on, the episode before which results may be told)."""
    episode, _, finished = _view(conn, household, number)
    reached = _reached(conn, household, number)
    complete, last = data_span(conn, number)
    upto = episode
    # A complete season stays on its last episode once that is finished, so its result is told as well.
    if complete == 1 and episode == last and reached > last:
        upto = last + 1
    return episode, not finished and episode >= reached, upto


def reopen(conn, household, number):
    """Make the episode the household is on playable again. Returns that episode, or None if it already is.

    Two mistakes lead here. Finishing too soon: the position has moved on, so it goes back one. Or stepping back
    after finishing: the position is right, but voting stays closed for an episode that was finished.
    """
    if _in_progress(conn, household, number) is None:
        return None
    position, reached = _position(conn, household, number), _reached(conn, household, number)
    if position < reached:
        reopened = position
    elif reached == position and position > 1:
        reopened = position - 1
        conn.execute("UPDATE episode_position SET episode = ?, updated_at = ? WHERE household_id = ? AND season_number = ?",
                     (reopened, db.now_iso(), household, number))
    else:
        return None
    conn.execute("INSERT INTO episode_reached (household_id, season_number, episode) VALUES (?, ?, ?) "
                 "ON CONFLICT(household_id, season_number) DO UPDATE SET episode = excluded.episode",
                 (household, number, reopened))
    return reopened


def voting_board(conn, household, number, episode=None):
    """Who can be voted for before an episode: the current one, or an earlier one. None for an unknown season."""
    if _in_progress(conn, household, number) is None:
        return None
    current, still_open, upto = _game_position(conn, household, number)
    episode = current if episode is None else min(episode, current)
    state = _data_state(conn, number)
    board = {"episode": episode, "data": state or "missing", "open": still_open, "upto": upto, "tribes": [],
             "reached": _reached(conn, household, number)}
    if state == "ready":
        board["tribes"] = _roster_at(conn, household, number, episode)["tribes"]
    return board


def official_outcomes(conn, household, number):
    """{episode: winners and exits} for official results the household has finished watching."""
    if _in_progress(conn, household, number) is None:
        return {}
    return _outcomes_before(conn, number, _game_position(conn, household, number)[2])


def _is_watched(conn, household, number):
    season = season_summary(conn, household, number)
    return season is not None and season["status"] == "watched"


def watched_outcomes(conn, household, number):
    """Every official result of a season the household has watched, for scoring the votes it made while it aired."""
    return _outcomes_before(conn, number, 10 ** 6) if _is_watched(conn, household, number) else {}


def watched_step_outcomes(conn, household, number, episode, steps):
    """The data's result for each step it covers, in an episode of a watched season."""
    return _official_steps(conn, number, episode, steps) if _is_watched(conn, household, number) else {}


def _outcomes_before(conn, number, upto):
    found = {e: {"reward": {"tribes": set(), "people": set()}, "immunity": {"tribes": set(), "people": set()},
                 "exits": set(), "winner": None} for e in official_episodes(conn, number) if e < upto}
    for w in conn.execute("SELECT episode, prize, tribe_key, appearance_id FROM challenge_wins "
                          "WHERE season_number = ? AND episode < ?", (number, upto)):
        if w["episode"] in found:
            kind, value = ("tribes", w["tribe_key"]) if w["tribe_key"] else ("people", w["appearance_id"])
            found[w["episode"]][w["prize"]][kind].add(value)
    for e in conn.execute("SELECT re.episode, re.appearance_id FROM roster_events re "
                          "JOIN appearances a ON a.id = re.appearance_id "
                          "WHERE a.season_number = ? AND re.episode < ? AND re.kind = 'out'", (number, upto)):
        if e["episode"] in found:
            found[e["episode"]]["exits"].add(e["appearance_id"])
    # The Sole Survivor is named only once the season's data is complete, and only for its last episode with results
    # (a reunion after the finale has none), which the household has finished watching: the episodes found are all
    # earlier than the one it is on.
    complete, _ = data_span(conn, number)
    last = max(official_episodes(conn, number), default=None)
    if complete == 1 and last in found:
        winner = conn.execute(
            "SELECT pl.appearance_id FROM placements pl JOIN appearances a ON a.id = pl.appearance_id "
            "WHERE a.season_number = ? AND pl.finish_position = 1", (number,)).fetchone()
        found[last]["winner"] = winner["appearance_id"] if winner else None
    return found


def _kind(step):
    return step.rstrip("0123456789")


def _official_steps(conn, number, episode, steps):
    """{step: {"tribes": set, "people": set}} for the steps of one episode that the data covers.

    A challenge's winners go to the reward step and the immunity steps (one row each when there are as many rows as
    steps, otherwise all to the first). The people who left go to the Tribal Councils and the fire-making in the order
    the data lists them. The Sole Survivor goes to the final, once the season's data is complete and only for the last
    episode with results. Nothing here is told to anyone: callers gate it.
    """
    found = {}
    wins = conn.execute("SELECT prize, tribe_key, appearance_id FROM challenge_wins "
                        "WHERE season_number = ? AND episode = ? ORDER BY rowid", (number, episode)).fetchall()

    def outcome(rows):
        return {"tribes": {r["tribe_key"] for r in rows if r["tribe_key"]},
                "people": {r["appearance_id"] for r in rows if not r["tribe_key"]}}

    rewards = [w for w in wins if w["prize"] == "reward"]
    immunity = [w for w in wins if w["prize"] == "immunity"]
    for step in steps:
        if _kind(step) == "reward" and rewards:
            found[step] = outcome(rewards)
    immune_steps = [s for s in steps if _kind(s) == "immunity"]
    if immunity and immune_steps:
        if len(immune_steps) > 1 and len(immunity) == len(immune_steps):
            for step, row in zip(immune_steps, immunity):
                found[step] = outcome([row])
        else:
            found[immune_steps[0]] = outcome(immunity)
    leaving = [e["appearance_id"] for e in conn.execute(
        "SELECT re.appearance_id FROM roster_events re JOIN appearances a ON a.id = re.appearance_id "
        "WHERE a.season_number = ? AND re.episode = ? AND re.kind = 'out' ORDER BY re.rowid", (number, episode))]
    for step, person in zip([s for s in steps if _kind(s) in ("tribal", "fire")], leaving):
        found[step] = {"tribes": set(), "people": {person}}
    complete, _ = data_span(conn, number)
    last = max(official_episodes(conn, number), default=None)
    if complete == 1 and last == episode:
        winner = conn.execute(
            "SELECT pl.appearance_id FROM placements pl JOIN appearances a ON a.id = pl.appearance_id "
            "WHERE a.season_number = ? AND pl.finish_position = 1", (number,)).fetchone()
        for step in steps:
            if _kind(step) == "final" and winner:
                found[step] = {"tribes": set(), "people": {winner["appearance_id"]}}
    return found


def official_step_known(conn, household, number, episode, steps):
    """Which of the steps of an episode the household has reached the data covers: names only, no results."""
    if _in_progress(conn, household, number) is None or _data_state(conn, number) != "ready":
        return set()
    if episode > _game_position(conn, household, number)[0]:
        return set()
    return set(_official_steps(conn, number, episode, steps))


def official_step_outcomes(conn, household, number, episode, steps, done):
    """{step: outcome} for the steps in `done`, which the household has finished watching: finishing a step is how
    it says it has seen it. Only for an episode it has reached."""
    if _in_progress(conn, household, number) is None or _data_state(conn, number) != "ready":
        return {}
    if episode > _game_position(conn, household, number)[0]:
        return {}
    covered = _official_steps(conn, number, episode, steps)
    return {step: covered[step] for step in done if step in covered}


def record_data(conn, household, reveal=False):
    """The numbers behind the record book, for the seasons the household may be told about.

    Those it has watched. With `reveal` every season is counted: the household has asked to be spoiled, and the
    caller must have checked that it meant to. Per player per season, and per player per episode.
    """
    total = conn.execute("SELECT COUNT(*) AS n FROM seasons").fetchone()["n"]
    seasons = [dict(r) for r in conn.execute(
        f"SELECT s.number, s.title FROM seasons s JOIN {WATCH} w ON w.season_number = s.number "
        "WHERE w.status = 'watched' OR ? ORDER BY s.number", (household, int(reveal)))]
    out = {"seasons": seasons, "total_seasons": total, "revealed": bool(reveal), "players": [], "episodes": [], "finals": [], "seasons_info": [], "ratings": [], "talks": [], "councils": [], "advantages": []}
    numbers = [s["number"] for s in seasons]
    if not numbers:
        return out
    marks = ",".join("?" * len(numbers))
    people = {}
    for r in conn.execute(
        "SELECT a.id, a.season_number, p.key, p.name, a.image_path, pl.finish_position FROM appearances a "
        "JOIN people p ON p.id = a.person_id LEFT JOIN placements pl ON pl.appearance_id = a.id "
        f"WHERE a.season_number IN ({marks}) ORDER BY a.season_number", numbers
    ):
        people[r["id"]] = {
            "person_key": r["key"], "name": r["name"], "image": _image(r["image_path"]), "season": r["season_number"],
            "finish": r["finish_position"], "immunity": 0, "reward": 0, "votes": 0, "right": 0, "counted": 0,
            "talk": None}
    exits = {(r["appearance_id"], r["episode"]) for r in conn.execute(
        "SELECT re.appearance_id, re.episode FROM roster_events re JOIN appearances a ON a.id = re.appearance_id "
        f"WHERE re.kind = 'out' AND a.season_number IN ({marks})", numbers)}
    for t in conn.execute(
        "SELECT appearance_id, episode, immunity_wins, reward_wins, votes_against, right_votes, counted_votes "
        f"FROM player_tallies WHERE season_number IN ({marks})", numbers
    ):
        p = people.get(t["appearance_id"])
        if p is None:
            continue
        p["immunity"] += t["immunity_wins"]
        p["reward"] += t["reward_wins"]
        p["votes"] += t["votes_against"]
        p["right"] += t["right_votes"]
        p["counted"] += t["counted_votes"]
        if t["votes_against"] > 0:
            out["episodes"].append({
                "person_key": p["person_key"], "name": p["name"], "image": p["image"], "season": p["season"],
                "episode": t["episode"], "votes": t["votes_against"], "left": (t["appearance_id"], t["episode"]) in exits})
    # Confessionals: a total per player where the season has them, and each episode's count.
    for t in conn.execute(
        f"SELECT appearance_id, episode, count FROM confessionals WHERE season_number IN ({marks})", numbers
    ):
        p = people.get(t["appearance_id"])
        if p is None:
            continue
        p["talk"] = (p["talk"] or 0) + t["count"]
        if t["count"] > 0:
            out["talks"].append({"person_key": p["person_key"], "name": p["name"], "image": p["image"],
                                 "season": p["season"], "episode": t["episode"], "count": t["count"]})
    out["players"] = list(people.values())
    out["finals"] = _finals(conn, numbers, people)
    out["seasons_info"] = [dict(r) for r in conn.execute(
        "SELECT season_number AS season, n_cast, n_tribes, n_finalists, n_jury, viewers_premiere, viewers_finale, "
        f"viewers_mean FROM season_stats WHERE season_number IN ({marks}) ORDER BY season_number", numbers)]
    episodes_in = {r["season_number"]: r["n"] for r in conn.execute(
        f"SELECT season_number, COUNT(*) AS n FROM episodes WHERE season_number IN ({marks}) GROUP BY 1", numbers)}
    for info in out["seasons_info"]:
        info["episodes"] = episodes_in.get(info["season"])
    out["councils"] = _councils(conn, numbers, people)
    out["advantages"] = _advantages(conn, numbers, people)
    out["ratings"] = [dict(r) for r in conn.execute(
        "SELECT season_number AS season, episode, viewers, rating, n_ratings FROM episode_ratings "
        f"WHERE season_number IN ({marks}) ORDER BY season_number, episode", numbers)]
    return out


def _advantages(conn, numbers, people):
    """Every advantage event of the seasons counted, with what the advantage was and who it was played for."""
    marks = ",".join("?" * len(numbers))
    found = []
    for r in conn.execute(
        "SELECT e.season_number, e.advantage_id, e.appearance_id, e.event, e.episode, e.played_for_id, e.success, "
        "e.votes_nullified, a.kind FROM advantage_events e "
        "LEFT JOIN advantages a ON a.season_number = e.season_number AND a.advantage_id = e.advantage_id "
        f"WHERE e.season_number IN ({marks}) ORDER BY e.season_number, e.advantage_id, e.sequence", numbers
    ):
        p = people.get(r["appearance_id"])
        if p is None:
            continue
        other = people.get(r["played_for_id"]) if r["played_for_id"] else None
        found.append({
            "person_key": p["person_key"], "name": p["name"], "image": p["image"], "season": r["season_number"],
            "episode": r["episode"], "advantage": r["advantage_id"], "kind": r["kind"] or "Unknown", "event": r["event"],
            "for_other": other is not None and other["person_key"] != p["person_key"],
            "success": r["success"], "votes": r["votes_nullified"],
        })
    return found


def _councils(conn, numbers, people):
    """Each tribal council of the seasons counted: who was there, the first-round votes against each person, who
    left, and how many rounds it took. Councils with no votes at all (a withdrawal) are left out."""
    marks = ",".join("?" * len(numbers))
    found = {}
    for r in conn.execute(
        "SELECT season_number, episode, council, round, voter_id, target_id, left_id, nullified, tie FROM tribal_votes "
        f"WHERE season_number IN ({marks}) ORDER BY season_number, episode, council", numbers
    ):
        c = found.setdefault((r["season_number"], r["episode"], r["council"]),
                             {"season": r["season_number"], "episode": r["episode"], "attended": set(), "against": {},
                              "left": None, "rounds": 1, "tie": False})
        if r["round"] == 1:
            c["attended"].add(r["voter_id"])
            if r["target_id"] is not None and not r["nullified"]:
                c["against"][r["target_id"]] = c["against"].get(r["target_id"], 0) + 1
        c["rounds"] = max(c["rounds"], r["round"])
        c["tie"] = c["tie"] or bool(r["tie"])
        if r["left_id"] is not None:
            c["left"] = r["left_id"]
    person = lambda i: {k: people[i][k] for k in ("person_key", "name", "image")}
    councils = []
    for c in found.values():
        if not c["attended"] or any(i not in people for i in c["attended"]):
            continue
        councils.append({
            "season": c["season"], "episode": c["episode"], "rounds": c["rounds"], "tie": c["tie"],
            "attended": [people[i]["person_key"] for i in c["attended"]],
            "against": [{**person(i), "votes": n, "left": i == c["left"]} for i, n in c["against"].items() if i in people],
            "left": person(c["left"]) if c["left"] in people else None,
            "voters": sum(c["against"].values()),
        })
    return councils


def _finals(conn, numbers, people):
    """The final tribal council of each season counted: {season, finalists: [person + votes + finish], jurors}.

    A juror's row says who they voted for (`for`, a person key), so a record can ask who backed the winner.
    """
    marks = ",".join("?" * len(numbers))
    by_season = {}
    for r in conn.execute(
        "SELECT season_number, juror_id, finalist_id, vote FROM jury_votes "
        f"WHERE season_number IN ({marks}) ORDER BY season_number", numbers
    ):
        if r["juror_id"] not in people or r["finalist_id"] not in people:
            continue
        final = by_season.setdefault(r["season_number"], {"votes": {}, "jurors": {}})
        final["votes"].setdefault(r["finalist_id"], 0)
        final["votes"][r["finalist_id"]] += r["vote"]
        if r["vote"]:
            final["jurors"][r["juror_id"]] = r["finalist_id"]
        else:
            final["jurors"].setdefault(r["juror_id"], None)
    finals = []
    for season, final in by_season.items():
        person = lambda i: {k: people[i][k] for k in ("person_key", "name", "image")}
        finals.append({
            "season": season,
            "finalists": [{**person(i), "votes": v, "finish": people[i]["finish"]} for i, v in final["votes"].items()],
            "jurors": [{**person(j), "for": people[f]["person_key"] if f else None} for j, f in final["jurors"].items()],
        })
    return finals


def _by_name(person):
    return person["name"].casefold()


def _story_at(conn, household, number, episode):
    """What happened in each episode before `episode`, newest first. Only earlier events are read."""
    people = _season_people(conn, household, number)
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


def story(conn, household, number, episode=None):
    """The log of finished episodes. None for an unknown season."""
    shown = _shown(conn, household, number, episode)
    if shown is None:
        return None
    episode, waiting, finished, review = shown
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "entries": []}
    entries = _story_at(conn, household, number, episode)
    if review and finished:  # a watched season read to its end: the story ends with who won
        winner = conn.execute(
            "SELECT pl.appearance_id FROM placements pl JOIN appearances a ON a.id = pl.appearance_id "
            "WHERE a.season_number = ? AND pl.finish_position = 1", (number,)).fetchone()
        person = _season_people(conn, household, number).get(winner["appearance_id"]) if winner else None
        if person is not None:
            last = max(official_episodes(conn, number), default=episode - 1)  # the finale, not a reunion after it
            item = {"kind": "winner", "person": person}
            at = next((e for e in entries if e["episode"] == last), None)
            if at is not None:
                at["items"].insert(0, item)
            else:  # newest first: it goes before the first entry that is older
                spot = next((i for i, e in enumerate(entries) if e["episode"] < last), len(entries))
                entries.insert(spot, {"episode": last, "items": [item]})
    return {"episode": episode, "data": "ready", "waiting": waiting, "entries": entries}
