"""The record book: ranked lists made from the numbers spoiler.record_data hands over.

This module reads no tables. What it is given is already limited to the seasons the household may be told about, so
nothing here can tell more than that.
"""
from collections import defaultdict

TOP = 25          # a list shows this many, and anyone tied with the last of them
LIMIT = 50        # and never more than this many
MIN_VOTES = 15    # votes that counted, before an accuracy is worth ranking
MIN_JURIES = 3    # times on a jury, before how they voted is worth ranking
MIN_RATINGS = 50  # ratings an episode needs, before its score is worth ranking

TABS = (("players", "Players"), ("votes", "Votes"), ("finales", "Finales"), ("seasons", "Seasons"), ("advantages", "Advantages"))


def _rank(entries, high=True):
    """Sort best first, give tied values the same rank, and cut the list."""
    entries = sorted(entries, key=lambda e: (-e["value"] if high else e["value"], e["name"].casefold(), e["season"] or 0,
                                              e["episode"] or 0))
    ranked, previous = [], None
    for i, entry in enumerate(entries):
        rank = ranked[-1]["rank"] if previous is not None and entry["value"] == previous else i + 1
        if rank > TOP or i >= LIMIT:
            break
        ranked.append({**entry, "rank": rank})
        previous = entry["value"]
    return ranked


def _percent(value):
    return f"{round(value * 100)}%"


def _season_label(seasons, number):
    return f"S{number} {seasons[number]}"


def build(data):
    """{"records": [...]} from {"seasons", "players", "episodes"}; each record has an id, tab, title, unit and entries."""
    seasons = {s["number"]: s["title"] for s in data["seasons"]}
    players, episodes, finals = data["players"], data["episodes"], data.get("finals", [])
    infos, ratings, talks = data.get("seasons_info", []), data.get("ratings", []), data.get("talks", [])
    moves = data.get("advantages", [])

    def who(row):
        return {"person_key": row["person_key"], "name": row["name"], "image": row.get("image")}

    def entry(row, value, label, season=None, episode=None, detail=""):
        # `bio_season` is the season a tap on the name opens their bio on: where it happened, or their latest.
        at = season if season is not None else row.get("last")
        return {**who(row), "value": value, "label": label, "season": season, "episode": episode, "detail": detail,
                "bio_season": None if at is None else {"number": at, "title": seasons[at]}}

    # Everything a person did, over the seasons counted.
    career = {}
    for p in players:
        c = career.setdefault(p["person_key"], {**who(p), "seasons": 0, "immunity": 0, "reward": 0, "votes": 0,
                                                "right": 0, "counted": 0, "last": p["season"]})
        c["seasons"] += 1
        c["last"] = max(c["last"], p["season"])
        for k in ("immunity", "reward", "votes", "right", "counted"):
            c[k] += p[k]
    careers = list(career.values())

    def times(n, one, many):
        return f"{n} {one if n == 1 else many}"

    records = []

    def add(tab, id_, title, blurb, entries, high=True):
        records.append({"id": id_, "tab": tab, "title": title, "blurb": blurb, "entries": _rank(entries, high)})

    # Players
    add("players", "immunity-career", "Most individual immunity wins", "Over every season counted.",
        [entry(c, c["immunity"], str(c["immunity"]), detail=times(c["seasons"], "season", "seasons"))
         for c in careers if c["immunity"] > 0])
    add("players", "immunity-season", "Most individual immunity wins in one season", "",
        [entry(p, p["immunity"], str(p["immunity"]), p["season"], detail=_season_label(seasons, p["season"]))
         for p in players if p["immunity"] > 0])
    add("players", "reward-career", "Most individual reward wins", "Over every season counted.",
        [entry(c, c["reward"], str(c["reward"]), detail=times(c["seasons"], "season", "seasons"))
         for c in careers if c["reward"] > 0])
    add("players", "votes-career", "Most votes received", "Votes cast against them at tribal council, over every season counted.",
        [entry(c, c["votes"], str(c["votes"]), detail=times(c["seasons"], "season", "seasons"))
         for c in careers if c["votes"] > 0])
    add("players", "correct-career", "Most correct votes", "Votes for the person who went home.",
        [entry(c, c["right"], str(c["right"]), detail=f"of {c['counted']} counted")
         for c in careers if c["right"] > 0])
    add("players", "accuracy-best", "Best vote accuracy", f"At least {MIN_VOTES} counted votes.",
        [entry(c, c["right"] / c["counted"], _percent(c["right"] / c["counted"]),
               detail=f"{c['right']} of {c['counted']}") for c in careers if c["counted"] >= MIN_VOTES])
    add("players", "accuracy-worst", "Lowest vote accuracy", f"At least {MIN_VOTES} counted votes.",
        [entry(c, c["right"] / c["counted"], _percent(c["right"] / c["counted"]),
               detail=f"{c['right']} of {c['counted']}") for c in careers if c["counted"] >= MIN_VOTES], high=False)
    add("players", "seasons-most", "Most seasons played", "",
        [entry(c, c["seasons"], str(c["seasons"])) for c in careers if c["seasons"] > 1])

    # Votes
    def where(row):
        return f"{_season_label(seasons, row['season'])}, episode {row['episode']}"

    councils = data.get("councils", [])
    if councils:
        # Per council, which is more exact than per episode: an episode can hold more than one.
        votes = [(c, a) for c in councils for a in c["against"] if a["votes"] > 0]
        add("votes", "votes-episode", "Most votes against at one tribal council", "In the first round of voting.",
            [entry(a, a["votes"], str(a["votes"]), c["season"], c["episode"],
                   f"{where(c)}, {'went home' if a['left'] else 'stayed'}") for c, a in votes])
        add("votes", "votes-survived", "Most votes against at one tribal council, and stayed", "",
            [entry(a, a["votes"], str(a["votes"]), c["season"], c["episode"], where(c)) for c, a in votes if not a["left"]])
    else:
        add("votes", "votes-episode", "Most votes against in one episode", "",
            [entry(e, e["votes"], str(e["votes"]), e["season"], e["episode"],
                   f"{where(e)}, {'went home' if e['left'] else 'stayed'}") for e in episodes if e["votes"] > 0])
        add("votes", "votes-survived", "Most votes against in one episode, and stayed", "",
            [entry(e, e["votes"], str(e["votes"]), e["season"], e["episode"], where(e))
             for e in episodes if e["votes"] > 0 and not e["left"]])
    add("votes", "votes-season", "Most votes received in one season", "",
        [entry(p, p["votes"], str(p["votes"]), p["season"], detail=_season_label(seasons, p["season"]))
         for p in players if p["votes"] > 0])
    add("votes", "correct-season", "Most correct votes in one season", "",
        [entry(p, p["right"], str(p["right"]), p["season"], detail=f"{_season_label(seasons, p['season'])}, of {p['counted']}")
         for p in players if p["right"] > 0])
    add("votes", "winners-votes", "Winners who took the most votes", "In the season they won.",
        [entry(p, p["votes"], str(p["votes"]), p["season"], detail=_season_label(seasons, p["season"]))
         for p in players if p["finish"] == 1 and p["votes"] > 0])
    add("votes", "no-wrong-votes", "Most votes cast without a wrong one", "In one season, every counted vote right.",
        [entry(p, p["counted"], str(p["counted"]), p["season"], detail=_season_label(seasons, p["season"]))
         for p in players if p["counted"] >= 3 and p["right"] == p["counted"]])
    if councils:
        known = {p["person_key"]: p for p in players}
        gone = [c for c in councils if c["left"]]
        add("votes", "vote-unanimous", "Biggest unanimous vote-out", "Every vote in the first round for the one who left.",
            [entry(c["left"], c["voters"], str(c["voters"]), c["season"], c["episode"], where(c))
             for c in gone if c["voters"] >= 5 and any(a["left"] and a["votes"] == c["voters"] for a in c["against"])])
        add("votes", "vote-rounds", "Most rounds of voting in one council", "Ties and revotes.",
            [entry(c["left"], c["rounds"], str(c["rounds"]), c["season"], c["episode"], where(c))
             for c in gone if c["rounds"] >= 2])
        went, taken, seasons_at = {}, {}, {}
        for c in councils:
            for key in c["attended"]:
                went[key] = went.get(key, 0) + 1
                seasons_at[key, c["season"]] = seasons_at.get((key, c["season"]), 0) + 1
            for a in c["against"]:
                if not a["left"]:
                    taken[a["person_key"]] = taken.get(a["person_key"], 0) + a["votes"]
        def person_row(key, **more):
            p = known.get(key)
            return None if p is None else {**who(p), **more}
        add("votes", "attend-career", "Most tribal councils attended", "Over every season counted.",
            [entry(row, n, str(n)) for k, n in went.items() if (row := person_row(k, last=max(
                (s for (key, s) in seasons_at if key == k), default=None)))])
        add("votes", "attend-season", "Most tribal councils attended in one season", "",
            [entry(row, n, str(n), s, detail=_season_label(seasons, s))
             for (k, s), n in seasons_at.items() if (row := person_row(k))])
        add("votes", "votes-survived-career", "Most votes taken at councils, and stayed", "Over every season counted.",
            [entry(row, n, str(n)) for k, n in taken.items() if (row := person_row(k, last=max(
                (s for (key, s) in seasons_at if key == k), default=None)))])

    # Finales: each season's final tribal council, read as the winner against the rest of the finalists.
    results = []
    for f in finals:
        ranked = sorted(f["finalists"], key=lambda x: (-x["votes"], x["finish"] or 99, x["name"].casefold()))
        winner = next((x for x in f["finalists"] if x["finish"] == 1), ranked[0] if ranked else None)
        if winner is None or len(f["finalists"]) < 2:
            continue
        rest = [x for x in f["finalists"] if x is not winner]
        second = max(rest, key=lambda x: x["votes"])
        results.append({"final": f, "winner": winner, "rest": rest, "second": second,
                        "margin": winner["votes"] - second["votes"], "jurors": len(f["jurors"])})

    def score(r):
        votes = [r["winner"]["votes"]] + sorted((x["votes"] for x in r["rest"]), reverse=True)
        return " to ".join(str(v) for v in votes)

    def season_of(r):
        return _season_label(seasons, r["final"]["season"])

    def fin(r, who, value, label, detail):
        return entry(who, value, label, r["final"]["season"], detail=detail)

    add("finales", "jury-margin", "Biggest win at the final tribal council", "Votes for the winner, minus the next finalist.",
        [fin(r, r["winner"], r["margin"], str(r["margin"]), f"{season_of(r)}, {score(r)}")
         for r in results if r["margin"] > 0])
    add("finales", "jury-closest", "Closest final tribal council", "The smallest margin, a tie included.",
        [fin(r, r["winner"], r["margin"], "Tied" if r["margin"] == 0 else str(r["margin"]), f"{season_of(r)}, {score(r)}")
         for r in results], high=False)
    add("finales", "jury-unanimous", "Won every jury vote", "Every juror voted for the winner.",
        [fin(r, r["winner"], r["jurors"], str(r["jurors"]), f"{season_of(r)}, {score(r)}")
         for r in results if r["jurors"] >= 2 and r["winner"]["votes"] == r["jurors"]])
    add("finales", "votes-in-a-final", "Most jury votes in one final", "",
        [fin(r, x, x["votes"], str(x["votes"]), f"{season_of(r)}, {score(r)}")
         for r in results for x in r["final"]["finalists"] if x["votes"] > 0])
    add("finales", "votes-and-lost", "Most jury votes without winning", "",
        [fin(r, x, x["votes"], str(x["votes"]), f"{season_of(r)}, {score(r)}")
         for r in results for x in r["rest"] if x["votes"] > 0])
    shut_out = defaultdict(lambda: {"count": 0})
    career_votes = {}
    for r in results:
        for x in r["final"]["finalists"]:
            c = career_votes.setdefault(x["person_key"], {**who(x), "votes": 0, "finals": 0, "last": r["final"]["season"]})
            c["votes"] += x["votes"]
            c["finals"] += 1
            c["last"] = max(c["last"], r["final"]["season"])
            if x["votes"] == 0:
                shut_out[x["person_key"]].update({**who(x), "count": shut_out[x["person_key"]]["count"] + 1,
                                                  "last": r["final"]["season"]})
    add("finales", "jury-votes-career", "Most jury votes over a career", "Across every final they reached.",
        [entry(c, c["votes"], str(c["votes"]), detail=times(c["finals"], "final", "finals"))
         for c in career_votes.values() if c["votes"] > 0])
    add("finales", "shut-out", "Most finals with no jury votes", "Reached the end and got none.",
        [entry(c, c["count"], str(c["count"])) for c in shut_out.values()])

    # How people voted when they were on the jury, against who went on to win.
    juries = {}
    for r in results:
        for j in r["final"]["jurors"]:
            c = juries.setdefault(j["person_key"], {**who(j), "juries": 0, "winner": 0, "last": r["final"]["season"]})
            c["juries"] += 1
            c["winner"] += int(j["for"] == r["winner"]["person_key"])
            c["last"] = max(c["last"], r["final"]["season"])
    judged = [c for c in juries.values() if c["juries"] >= MIN_JURIES]
    add("finales", "jury-with-winner", "Jurors who backed the winner most often", f"On at least {MIN_JURIES} juries.",
        [entry(c, c["winner"] / c["juries"], _percent(c["winner"] / c["juries"]), detail=f"{c['winner']} of {c['juries']}")
         for c in judged])
    add("finales", "jury-against-winner", "Jurors who backed the winner least often", f"On at least {MIN_JURIES} juries.",
        [entry(c, c["winner"] / c["juries"], _percent(c["winner"] / c["juries"]), detail=f"{c['winner']} of {c['juries']}")
         for c in judged], high=False)

    # Confessionals, wherever the season has them.
    talkers = [p for p in players if p.get("talk")]
    add("players", "talk-season", "Most confessionals in one season", "",
        [entry(p, p["talk"], str(p["talk"]), p["season"], detail=_season_label(seasons, p["season"])) for p in talkers])
    add("players", "talk-episode", "Most confessionals in one episode", "",
        [entry(x, x["count"], str(x["count"]), x["season"], x["episode"],
               f"{_season_label(seasons, x['season'])}, episode {x['episode']}") for x in talks])
    add("players", "talk-career", "Most confessionals over a career", "Over every season counted.",
        [entry(c, c["talk"], str(c["talk"]), detail=times(c["seasons"], "season", "seasons"))
         for c in _talk_careers(talkers)])
    add("players", "talk-winners-least", "Winners with the fewest confessionals", "In the season they won.",
        [entry(p, p["talk"], str(p["talk"]), p["season"], detail=_season_label(seasons, p["season"]))
         for p in talkers if p["finish"] == 1], high=False)

    # Seasons: the entry is the season itself.
    def season_entry(info, value, label, detail=""):
        n = info["season"]
        return {"person_key": None, "name": seasons[n], "image": None, "value": value, "label": label,
                "season": n, "episode": None, "detail": detail, "bio_season": None}

    def millions(v):
        return f"{v / 1_000_000:.1f}M"

    def of(key, positive=True):
        return [i for i in infos if i.get(key) and (i[key] > 0 if positive else True)]

    add("seasons", "cast-largest", "Largest cast", "", [season_entry(i, i["n_cast"], str(i["n_cast"]), f"Season {i['season']}") for i in of("n_cast")])
    add("seasons", "cast-smallest", "Smallest cast", "", [season_entry(i, i["n_cast"], str(i["n_cast"]), f"Season {i['season']}") for i in of("n_cast")], high=False)
    add("seasons", "tribes-most", "Most starting tribes", "Three or more.", [season_entry(i, i["n_tribes"], str(i["n_tribes"]), f"Season {i['season']}") for i in of("n_tribes") if i["n_tribes"] >= 3])
    add("seasons", "jury-largest", "Largest jury", "", [season_entry(i, i["n_jury"], str(i["n_jury"]), f"Season {i['season']}") for i in of("n_jury")])
    add("seasons", "episodes-most", "Most episodes", "As listed in the data.", [season_entry(i, i["episodes"], str(i["episodes"]), f"Season {i['season']}") for i in of("episodes")])
    add("seasons", "episodes-fewest", "Fewest episodes", "As listed in the data.", [season_entry(i, i["episodes"], str(i["episodes"]), f"Season {i['season']}") for i in of("episodes")], high=False)
    add("seasons", "viewers-premiere", "Most-watched premiere", "Viewers in the US.", [season_entry(i, i["viewers_premiere"], millions(i["viewers_premiere"]), f"Season {i['season']}") for i in of("viewers_premiere")])
    add("seasons", "viewers-finale", "Most-watched finale", "Viewers in the US.", [season_entry(i, i["viewers_finale"], millions(i["viewers_finale"]), f"Season {i['season']}") for i in of("viewers_finale")])
    add("seasons", "viewers-mean", "Highest average viewers", "Per episode, in the US.", [season_entry(i, i["viewers_mean"], millions(i["viewers_mean"]), f"Season {i['season']}") for i in of("viewers_mean")])

    def episode_entry(x, value, label):
        return {"person_key": None, "name": seasons[x["season"]], "image": None, "value": value, "label": label,
                "season": x["season"], "episode": x["episode"], "bio_season": None,
                "detail": f"Season {x['season']}, episode {x['episode']}, {x['n_ratings']} ratings"}

    rated = [x for x in ratings if x.get("rating") and (x.get("n_ratings") or 0) >= MIN_RATINGS]
    add("seasons", "rating-best", "Best-rated episodes", f"IMDb, with at least {MIN_RATINGS} ratings.", [episode_entry(x, x["rating"], f"{x['rating']:.1f}") for x in rated])
    add("seasons", "rating-worst", "Worst-rated episodes", f"IMDb, with at least {MIN_RATINGS} ratings.", [episode_entry(x, x["rating"], f"{x['rating']:.1f}") for x in rated], high=False)
    add("seasons", "viewers-episode", "Most-watched episodes", "Viewers in the US.",
        [{**episode_entry(x, x["viewers"], millions(x["viewers"])), "detail": f"Season {x['season']}, episode {x['episode']}"}
         for x in ratings if x.get("viewers")])

    # Advantages. An idol is any hidden immunity idol, half and super included.
    def is_idol(m):
        return "idol" in m["kind"].lower()

    def count(rows, per_season=False):
        out = {}
        for m in rows:
            key = (m["person_key"], m["season"]) if per_season else m["person_key"]
            c = out.setdefault(key, {**who(m), "n": 0, "last": m["season"], "season": m["season"]})
            c["n"] += 1
            c["last"] = max(c["last"], m["season"])
        return list(out.values())

    def distinct(rows):
        """One row per person per advantage: found twice in a row is one find."""
        seen, kept = set(), []
        for m in rows:
            if (m["person_key"], m["season"], m["advantage"]) not in seen:
                seen.add((m["person_key"], m["season"], m["advantage"]))
                kept.append(m)
        return kept

    finds = [m for m in moves if m["event"] in ("Found", "Found (beware)")]
    idol_finds = distinct([m for m in finds if is_idol(m)])
    idol_plays = [m for m in moves if m["event"] == "Played" and is_idol(m)]
    add("advantages", "idols-found", "Most idols found", "Over every season counted.",
        [entry(c, c["n"], str(c["n"])) for c in count(idol_finds)])
    add("advantages", "idols-found-season", "Most idols found in one season", "",
        [entry(c, c["n"], str(c["n"]), c["season"], detail=_season_label(seasons, c["season"])) for c in count(idol_finds, True)])
    add("advantages", "advantages-found", "Most advantages found", "Idols and every other kind.",
        [entry(c, c["n"], str(c["n"])) for c in count(distinct(finds))])
    add("advantages", "idols-played", "Most idols played", "",
        [entry(c, c["n"], str(c["n"])) for c in count(idol_plays)])
    add("advantages", "idols-for-others", "Most idols played for someone else", "",
        [entry(c, c["n"], str(c["n"])) for c in count([m for m in idol_plays if m["for_other"]])])
    add("advantages", "idols-needed", "Most idol plays that saved someone", "The vote would have sent the player home.",
        [entry(c, c["n"], str(c["n"])) for c in count([m for m in idol_plays if m["success"] == 1])])
    add("advantages", "votes-negated-play", "Most votes negated by one idol", "",
        [entry(m, m["votes"], str(m["votes"]), m["season"], m["episode"],
               f"{_season_label(seasons, m['season'])}, episode {m['episode']}") for m in idol_plays if (m["votes"] or 0) > 0])
    negated = {}
    for m in idol_plays:
        if m["votes"]:
            c = negated.setdefault(m["person_key"], {**who(m), "n": 0, "last": m["season"]})
            c["n"] += m["votes"]
            c["last"] = max(c["last"], m["season"])
    add("advantages", "votes-negated", "Most votes negated with idols", "Over every season counted.",
        [entry(c, c["n"], str(c["n"])) for c in negated.values()])
    add("advantages", "voted-out-holding", "Most times voted out holding an advantage", "",
        [entry(c, c["n"], str(c["n"])) for c in count([m for m in moves if m["event"] == "Voted out with advantage"])])

    # The seasons themselves, where the advantages are recorded.
    in_play, played = {}, {}
    for m in moves:
        if is_idol(m) and m["event"] in ("Found", "Found (beware)"):
            in_play.setdefault(m["season"], set()).add(m["advantage"])
        if is_idol(m) and m["event"] == "Played":
            played[m["season"]] = played.get(m["season"], 0) + 1
    add("advantages", "idols-in-season", "Most idols found in a season", "Different idols, counted once each.",
        [season_entry({"season": n}, len(ids), str(len(ids)), f"Season {n}") for n, ids in in_play.items()])
    add("advantages", "idols-played-season", "Most idols played in a season", "",
        [season_entry({"season": n}, c, str(c), f"Season {n}") for n, c in played.items()])
    return {"records": records}


def _talk_careers(talkers):
    """One row per person: their confessionals over the seasons given, and how many seasons that was."""
    careers = {}
    for p in talkers:
        c = careers.setdefault(p["person_key"], {"person_key": p["person_key"], "name": p["name"], "image": p["image"],
                                                  "talk": 0, "seasons": 0, "last": p["season"]})
        c["talk"] += p["talk"]
        c["seasons"] += 1
        c["last"] = max(c["last"], p["season"])
    return list(careers.values())
