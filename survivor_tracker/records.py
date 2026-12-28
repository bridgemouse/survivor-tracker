"""The record book: ranked lists made from the numbers spoiler.record_data hands over.

This module reads no tables. What it is given is already limited to the seasons the household may be told about, so
nothing here can tell more than that.
"""
from collections import defaultdict

TOP = 25          # a list shows this many, and anyone tied with the last of them
LIMIT = 50        # and never more than this many
MIN_VOTES = 15    # votes that counted, before an accuracy is worth ranking
MIN_JURIES = 3    # times on a jury, before how they voted is worth ranking

TABS = (("players", "Players"), ("votes", "Votes"), ("finales", "Finales"))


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
    return {"records": records}
