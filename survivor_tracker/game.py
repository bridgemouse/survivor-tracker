"""The voting game: a household's votes by step, the results it typed in, and the score.

An episode is played a step at a time: a Reward Challenge, an Immunity Challenge, then a Tribal Council. Curveballs
say there was no reward challenge or that nobody went home, and add steps at the end, one at a time: more Immunity
Challenges and Tribal Councils, fire-making (who is saved from it, then who wins it), a Final Tribal Council.

A step ends when the household finishes it. The result then comes from the data when the data has it, and is typed in
when it does not. Whoever has gone home, or is safe, is not offered for the steps after. What may be told about an
episode is decided in spoiler.py; this module never reads the event tables.
"""
import re

from . import db, spoiler

LABELS = {"reward": "Reward Challenge", "immunity": "Immunity Challenge", "tribal": "Tribal Council",
          "choice": "Fire-making Pick", "fire": "Fire-making Challenge", "final": "Final Tribal Council"}
ORDINALS = {2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth", 6: "Sixth"}
CHOICE_OF_TRIBE = ("reward", "immunity")  # these may be won by a tribe; the rest name a single player
ADDABLE = ("immunity", "tribal", "fire", "final")
ONCE = ("choice", "fire", "final")  # these happen once a season
EXIT_KINDS = ("tribal", "fire")  # steps whose result is someone leaving


def kind_of(step):
    """'immunity2' -> 'immunity'."""
    return re.sub(r"\d+$", "", step)


def label_of(step):
    kind, number = kind_of(step), step[len(kind_of(step)):]
    if not number:
        return LABELS[kind]
    n = int(number)
    return f"{ORDINALS.get(n, f'No. {n}')} {LABELS[kind]}"


class GameError(Exception):
    """A refused move: nothing_to_undo, closed, frozen, not_offered, same_person, official, not_reached, no_episode_data, no_such_step, not_ready, already_added, already_done, outcome_needed, two_needed or has_votes."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _members(conn, household):
    return [{"id": r["id"], "name": r["name"]} for r in conn.execute(
        "SELECT id, name FROM viewers WHERE household_id = ? ORDER BY id", (household,))]


def _people(conn, number):
    """{appearance id: {person_key, name}} for a season."""
    return {r["id"]: {"person_key": r["key"], "name": r["name"]} for r in conn.execute(
        "SELECT a.id, p.key, p.name FROM appearances a JOIN people p ON p.id = a.person_id "
        "WHERE a.season_number = ?", (number,))}


def _tribe_names(conn, number):
    return {r["key"]: r["name"] for r in conn.execute("SELECT key, name FROM tribes WHERE season_number = ?", (number,))}


def _episode_state(conn, household, number, episode):
    """The curveball switches and which steps are open for an episode; a fresh episode has the Reward Challenge open."""
    row = conn.execute("SELECT no_reward, nobody_home, extra, opened, two_winners FROM game_episodes "
                       "WHERE household_id = ? AND season_number = ? AND episode = ?",
                       (household, number, episode)).fetchone()
    if row is None:
        return {"no_reward": False, "nobody_home": False, "extra": [], "opened": ["reward"], "two": []}
    return {"no_reward": bool(row["no_reward"]), "nobody_home": bool(row["nobody_home"]),
            "extra": [s for s in row["extra"].split(",") if s], "opened": row["opened"].split(","),
            "two": [s for s in row["two_winners"].split(",") if s]}


def _save_state(conn, household, number, episode, state):
    conn.execute(
        "INSERT INTO game_episodes (household_id, season_number, episode, no_reward, nobody_home, extra, opened, "
        "two_winners) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(household_id, season_number, episode) DO UPDATE SET "
        "no_reward = excluded.no_reward, nobody_home = excluded.nobody_home, extra = excluded.extra, "
        "opened = excluded.opened, two_winners = excluded.two_winners",
        (household, number, episode, int(state["no_reward"]), int(state["nobody_home"]),
         ",".join(state["extra"]), ",".join(state["opened"]), ",".join(state["two"])))


def _shown_extra(state):
    """The added steps that are in play: with nobody going home, the Tribal Councils are not."""
    return [s for s in state["extra"] if not (state["nobody_home"] and kind_of(s) == "tribal")]


def _steps(state):
    """The steps of an episode, in the order they are played: the usual ones, then those added."""
    steps = [] if state["no_reward"] else ["reward"]
    steps.append("immunity")
    if not state["nobody_home"]:
        steps.append("tribal")
    return steps + _shown_extra(state)


def _votes(conn, household, number):
    """{episode: {step: {viewer id: row}}}"""
    found = {}
    for row in conn.execute(
        "SELECT p.viewer_id, p.episode, p.step, p.tribe_key, p.person_id, p.second_id FROM votes p "
        "JOIN viewers v ON v.id = p.viewer_id WHERE v.household_id = ? AND p.season_number = ?", (household, number)
    ):
        found.setdefault(row["episode"], {}).setdefault(row["step"], {})[row["viewer_id"]] = row
    return found


def _tapped(conn, household, number):
    """{episode: outcome} as this household typed them in, in the same shape as the official ones."""
    found = {r["episode"]: spoiler_outcome() for r in conn.execute(
        "SELECT episode FROM manual_episodes WHERE household_id = ? AND season_number = ?", (household, number))}
    for r in conn.execute("SELECT episode, kind, tribe_key, appearance_id FROM manual_results "
                          "WHERE household_id = ? AND season_number = ?", (household, number)):
        outcome = found[r["episode"]]
        if r["kind"] == "exit":
            outcome["exits"].add(r["appearance_id"])
        elif r["kind"] == "winner":
            outcome["winner"] = r["appearance_id"]
        else:
            kind, value = ("tribes", r["tribe_key"]) if r["tribe_key"] else ("people", r["appearance_id"])
            outcome[r["kind"]][kind].add(value)
    return found


def spoiler_outcome():
    return {"reward": {"tribes": set(), "people": set()}, "immunity": {"tribes": set(), "people": set()}, "exits": set(),
            "winner": None, "saved": set()}


def _done_steps(conn, household, number):
    """{episode: [steps finished, in the order they were]}"""
    found = {}
    for r in conn.execute("SELECT episode, step FROM step_done WHERE household_id = ? AND season_number = ? "
                          "ORDER BY rowid", (household, number)):
        found.setdefault(r["episode"], []).append(r["step"])
    return found


def _typed_steps(conn, household, number):
    """{episode: {step: {"tribes", "people"}}} as the household typed in when it finished each step."""
    found = {}
    for r in conn.execute("SELECT episode, step, tribe_key, appearance_id FROM step_results "
                          "WHERE household_id = ? AND season_number = ?", (household, number)):
        got = found.setdefault(r["episode"], {}).setdefault(r["step"], {"tribes": set(), "people": set()})
        if r["tribe_key"]:
            got["tribes"].add(r["tribe_key"])
        else:
            got["people"].add(r["appearance_id"])
    return found


def _aggregate(step_outcomes):
    """The episode-level outcome, from the results of its steps."""
    out = spoiler_outcome()
    for step, got in step_outcomes.items():
        kind = kind_of(step)
        if kind in ("reward", "immunity"):
            out[kind]["tribes"] |= got["tribes"]
            out[kind]["people"] |= got["people"]
        elif kind in EXIT_KINDS:
            out["exits"] |= got["people"]
        elif kind == "choice":
            out["saved"] |= got["people"]
        elif kind == "final" and got["people"]:
            out["winner"] = next(iter(got["people"]))
    return out


def _step_outcomes(conn, household, number, episode, steps, done, typed):
    """{step: outcome} for the finished steps: from the data where it has them, else as typed in."""
    covered = spoiler.official_step_outcomes(conn, household, number, episode, steps, done)
    found = {}
    for step in done:
        if step in covered:
            found[step] = covered[step]
        elif step in typed.get(episode, {}):
            found[step] = typed[episode][step]
    return found


def _excluded(step, step_out):
    """Appearance ids not offered at `step`, from what the finished steps before it settled.

    Whoever left is gone. Whoever won immunity cannot be voted out, or be the one saved. Whoever was saved from
    fire-making is not in it.
    """
    gone, immune, saved = set(), set(), set()
    for done, got in step_out.items():
        kind = kind_of(done)
        if kind in EXIT_KINDS:
            gone |= got["people"]
        elif kind == "immunity":
            immune |= got["people"]
        elif kind == "choice":
            saved |= got["people"]
    kind = kind_of(step)
    out = set(gone)
    if kind in ("tribal", "choice"):
        out |= immune
    if kind == "fire":
        out |= immune | saved
    return out


class _Names:
    def __init__(self, conn, number):
        self.people = _people(conn, number)
        self.tribes = _tribe_names(conn, number)

    def choice(self, row):
        if row["tribe_key"]:
            return {"kind": "tribe", "key": row["tribe_key"], "label": self.tribes.get(row["tribe_key"], "?")}
        person = self.people[row["person_id"]]
        if row["second_id"] is not None:  # two winners: both picks
            other = self.people[row["second_id"]]
            return {"kind": "people", "key": person["person_key"], "keys": [person["person_key"], other["person_key"]],
                    "label": f"{person['name']} and {other['name']}"}
        return {"kind": "person", "key": person["person_key"], "label": person["name"]}

    def picks(self, row, won):
        """Each of two picks and whether it won: None unless the vote was for two."""
        if row["second_id"] is None or won is None:
            return None
        return [{"label": self.people[i]["name"], "right": i in won["people"]} for i in (row["person_id"], row["second_id"])]

    def labels(self, tribes=(), people=()):
        return sorted([self.tribes.get(t, "?") for t in tribes] + [self.people[p]["name"] for p in people],
                      key=str.casefold)


def _right(step, row, outcome, own=None, wins=False):
    """Whether a vote was right: None until the results are known.

    `own` is the result of that very step when it is known exactly: as typed in, or fire-making from the data. A
    challenge with a result of its own is scored against that one, not against every challenge of the episode.
    `wins` is whether the fire-making vote was for who wins it (there was a pick step before it); otherwise it was for
    who goes home, and is right when it names the one who left.
    """
    if outcome is None:
        return None
    kind = kind_of(step)
    if kind in CHOICE_OF_TRIBE:
        won = own if own is not None else outcome[kind]
        return (row["tribe_key"] in won["tribes"] or row["person_id"] in won["people"]
                or (row["second_id"] is not None and row["second_id"] in won["people"]))
    if kind == "final":
        return None if outcome["winner"] is None else row["person_id"] == outcome["winner"]
    if kind == "choice":
        return row["person_id"] in outcome["saved"] if outcome["saved"] else None
    if kind == "fire":
        if own is None:
            return None
        return (row["person_id"] not in own["people"]) if wins else (row["person_id"] in own["people"])
    if own is not None:
        return row["person_id"] in own["people"]
    return row["person_id"] in outcome["exits"]


def _call(names, step, row, outcome, own, wins):
    """One cast vote as the score shows it: what was chosen and whether it was right (None until known).

    A vote for two winners is right when either won; `picks` says how each of the two did.
    """
    call = {"label": names.choice(row)["label"], "right": _right(step, row, outcome, own, wins)}
    if row["second_id"] is not None and outcome is not None:
        call["picks"] = names.picks(row, own if own is not None else outcome[kind_of(step)])
    return call


def _choices(tribes):
    return [{"key": t["key"], "name": t["name"], "color": t["color"],
             "members": [{k: p[k] for k in ("person_key", "name", "image")} for p in t["members"]]} for t in tribes]


def _undoable(conn, household, number, base, now, tapped):
    """How a mistaken finish can be put right, or None: {"kind": "undo" | "reopen", "episode": the one reopened}.

    "reopen": the household stepped back to an episode it had finished; voting for it is closed. "undo": it has just
    finished an episode and moved on. That one lasts only until the next episode has been played in: a vote, a
    curveball or typed results there end it.
    """
    episode = base["episode"]
    if base["reached"] > episode or base["upto"] > episode:  # stepped back; or a complete season's last, finished
        return {"kind": "reopen", "episode": episode}
    started = conn.execute("SELECT 1 FROM game_episodes WHERE household_id = ? AND season_number = ? AND episode = ?",
                           (household, number, episode)).fetchone()
    if base["reached"] == episode and episode > 1 and not now and not started and episode not in tapped:
        return {"kind": "undo", "episode": episode - 1}
    return None


def _history(conn, household, number, upto, members, names, official, outcomes, tapped, typed, votes, official_steps,
             can_tap):
    """The scored episodes before `upto`, newest first: (history, total points per person, right/cast per step kind).

    `official_steps(episode, steps)` gives the data's result for each of the steps it covers.
    """
    totals = {m["id"]: 0 for m in members}
    kinds = {m["id"]: {} for m in members}
    history = []
    past_episodes = set(votes) | set(tapped) | set(typed)
    for past in sorted((e for e in past_episodes if e < upto), reverse=True):
        past_state = _episode_state(conn, household, number, past)
        past_steps = _steps(past_state)
        own = dict(typed.get(past, {}))
        if past in official:  # the data replaces anything typed in; typed results fill in what it does not cover
            outcome = outcomes.get(past)
            covered = official_steps(past, past_steps)
            extra = {st: o for st, o in typed.get(past, {}).items() if st in past_steps and st not in covered}
            own = dict(extra)
            exits = [st for st in past_steps if kind_of(st) in EXIT_KINDS]
            # With several steps that send someone home, the order the data lists them in says which is which.
            own.update({st: o for st, o in covered.items()
                        if kind_of(st) == "fire" or (len(exits) > 1 and st in exits)})
            if outcome is not None:
                add = _aggregate(extra)
                for kind in ("reward", "immunity"):
                    outcome[kind]["tribes"] |= add[kind]["tribes"]
                    outcome[kind]["people"] |= add[kind]["people"]
                outcome["exits"] |= add["exits"]
                outcome["saved"] = add["saved"]
                if outcome["winner"] is None:
                    outcome["winner"] = add["winner"]
        elif tapped.get(past) is not None:
            outcome = tapped[past]
            own = {}
        elif own:
            outcome = _aggregate({s: o for s, o in own.items() if s in past_steps})
        else:
            outcome = None
        cast, points = {}, {}
        for step in past_steps:
            for who, row in votes.get(past, {}).get(step, {}).items():
                cast.setdefault(who, {})[step] = _call(names, step, row, outcome, own.get(step), "choice" in past_steps)
        if outcome is not None:
            points = {who: sum(bool(call["right"]) for call in calls.values()) for who, calls in cast.items()}
        for who, score in points.items():
            totals[who] += score
        for who, calls in cast.items():
            for st, call in calls.items():
                if call["right"] is not None:
                    got = kinds.setdefault(who, {}).setdefault(kind_of(st), {"right": 0, "cast": 0})
                    got["cast"] += 1
                    got["right"] += int(call["right"])
        entry = {
            "episode": past,
            "source": "official" if past in official else "tapped" if past in tapped or past in typed else None,
            "steps": past_steps,
            "reward": [] if outcome is None else names.labels(outcome["reward"]["tribes"], outcome["reward"]["people"]),
            "immunity": [] if outcome is None else names.labels(outcome["immunity"]["tribes"], outcome["immunity"]["people"]),
            "exits": [] if outcome is None else names.labels(people=outcome["exits"]),
            "winner": None if outcome is None or outcome["winner"] is None else names.people[outcome["winner"]]["name"],
            "votes": cast,
            "points": points,
            "can_tap": can_tap and past not in official,
        }
        if entry["can_tap"]:
            entry["tribes"] = _choices(spoiler.voting_board(conn, household, number, past)["tribes"])
        history.append(entry)
    return history, totals, kinds



def _live_entry(episode, steps, done, step_out, now, names):
    """The episode being played, scored so far: only the steps finished, each against its own result."""
    outcome = _aggregate(step_out)
    cast = {}
    for step in done:
        for who, row in now.get(step, {}).items():
            cast.setdefault(who, {})[step] = _call(names, step, row, outcome, step_out.get(step), "choice" in steps)
    return {
        "episode": episode, "source": "live", "live": True, "steps": list(done),
        "reward": names.labels(outcome["reward"]["tribes"], outcome["reward"]["people"]),
        "immunity": names.labels(outcome["immunity"]["tribes"], outcome["immunity"]["people"]),
        "exits": names.labels(people=outcome["exits"]),
        "winner": None if outcome["winner"] is None else names.people[outcome["winner"]]["name"],
        "votes": cast,
        "points": {who: sum(bool(call["right"]) for call in calls.values()) for who, calls in cast.items()},
        "can_tap": False,
    }


def _review_board(conn, household, viewer_id, number):
    """The Picks tab of a watched season: what was played and the score, with nothing left to vote on."""
    members = _members(conn, household)
    history, totals, kinds = _watched_score(conn, household, number, members)
    return {"episode": None, "data": "ready", "review": True, "me": viewer_id, "members": members, "tribes": [],
            "open": False, "steps": [], "flags": {}, "votes": {}, "official": True, "history": history,
            "totals": totals, "kinds": kinds, "undo": None}


def board(conn, household, viewer_id, number):
    """Everything the Picks tab shows. None for an unknown season; spoiler.EpisodeError unless in progress."""
    summary = spoiler.season_summary(conn, household, number)
    if summary is not None and summary["status"] == "watched" and not summary["locked"]:
        return _review_board(conn, household, viewer_id, number)
    base = spoiler.voting_board(conn, household, number)
    if base is None:
        return None
    members = _members(conn, household)
    out = {"episode": base["episode"], "data": base["data"], "me": viewer_id, "members": members, "tribes": [],
           "open": False, "steps": [], "flags": {}, "votes": {}, "official": False,
           "history": [], "totals": {}, "kinds": {}, "undo": None}
    if base["data"] != "ready":
        return out

    episode, upto = base["episode"], base["upto"]
    names = _Names(conn, number)
    official = spoiler.official_episodes(conn, number)
    outcomes = spoiler.official_outcomes(conn, household, number)
    tapped = _tapped(conn, household, number)
    votes = _votes(conn, household, number)

    state = _episode_state(conn, household, number, episode)
    steps = _steps(state)
    mine_ids = {m["id"] for m in members}
    now = votes.get(episode, {})
    finished = episode < upto or episode in tapped
    playing = base["open"] and episode not in tapped
    all_done = _done_steps(conn, household, number)
    typed = _typed_steps(conn, household, number)
    done = [s for s in all_done.get(episode, []) if s in steps]
    step_out = _step_outcomes(conn, household, number, episode, steps, done, typed)
    known = spoiler.official_step_known(conn, household, number, episode, steps)

    def read(step):  # every person has locked it
        return bool(mine_ids) and set(now.get(step, {})) >= mine_ids

    keys = {pid: p["person_key"] for pid, p in names.people.items()}

    def preview(step):
        """How a step ended and who was right, for a step the data covers that everyone has locked but not finished:
        finishing it is how the household says it has watched it, so this is shown on the way to finishing."""
        if step in done or not read(step) or step not in known or not all(s in done for s in steps[:steps.index(step)]):
            return None
        got = spoiler.official_step_outcomes(conn, household, number, episode, steps, [step]).get(step)
        if got is None:
            return None
        outcome = _aggregate({**step_out, step: got})
        calls = {who: _call(names, step, row, outcome, got, "choice" in steps) for who, row in now.get(step, {}).items()}
        return {"result": names.labels(got["tribes"], got["people"]), "calls": calls}

    shown = []
    for step in steps:
        opened = step in state["opened"]
        ended = step in done or finished
        got = step_out.get(step)
        shown.append({
            "key": step, "label": label_of(step), "opened": opened or finished,
            "locked": sorted(now.get(step, {})), "read": read(step) or finished,
            "done": ended,
            "two": step in state["two"],
            "preview": preview(step) if playing else None,
            # the data has this step's result, so finishing it asks for nothing
            # (told only once everyone has voted: the step has then been watched)
            "known": read(step) and step in known and step not in done,
            "result": names.labels(got["tribes"], got["people"]) if got else [],
            "excluded": sorted(keys[i] for i in _excluded(step, {s: o for s, o in step_out.items()
                                                                 if steps.index(s) < steps.index(step)}) if i in keys),
        })
    out.update(
        tribes=_choices(base["tribes"]),
        official=episode in official,
        open=playing,
        steps=shown,
        flags={"no_reward": state["no_reward"], "nobody_home": state["nobody_home"], "extra": _shown_extra(state)},
        votes={step: {who: names.choice(row) for who, row in now.get(step, {}).items()
                      if finished or read(step) or who == viewer_id} for step in steps},
    )
    out["undo"] = _undoable(conn, household, number, base, now, tapped)

    history, totals, kinds = _history(
        conn, household, number, upto, members, names, official, outcomes, tapped, typed, votes,
        lambda e, past_steps: spoiler.official_step_outcomes(conn, household, number, e, past_steps, past_steps),
        can_tap=True)
    if not finished and done:
        live = _live_entry(episode, steps, done, step_out, now, names)
        history.insert(0, live)
        for who, points in live["points"].items():
            totals[who] = totals.get(who, 0) + points
        for who, calls in live["votes"].items():
            for st, call in calls.items():
                if call["right"] is not None:
                    got = kinds.setdefault(who, {}).setdefault(kind_of(st), {"right": 0, "cast": 0})
                    got["cast"] += 1
                    got["right"] += int(call["right"])
    out.update(history=history, totals=totals, kinds=kinds)
    return out


def _watched_score(conn, household, number, members):
    """History, totals and per-step-kind counts of a season the household has watched."""
    names = _Names(conn, number)
    votes = _votes(conn, household, number)
    return _history(
        conn, household, number, 10 ** 6, members, names, spoiler.official_episodes(conn, number),
        spoiler.watched_outcomes(conn, household, number), _tapped(conn, household, number),
        _typed_steps(conn, household, number), votes,
        lambda e, steps: spoiler.watched_step_outcomes(conn, household, number, e, steps), can_tap=False)


def overall(conn, household):
    """The household's score across every season it played along with, newest season first.

    {"members", "seasons": [{number, title, status, episodes, totals}], "totals", "kinds"}. A season counts once it
    has an episode with results; one still airing counts what it has been told so far.
    """
    members = _members(conn, household)
    seasons, totals = [], {m["id"]: 0 for m in members}
    kinds = {m["id"]: {} for m in members}
    played = [r["season_number"] for r in conn.execute(
        "SELECT DISTINCT p.season_number FROM votes p JOIN viewers v ON v.id = p.viewer_id "
        "WHERE v.household_id = ? ORDER BY p.season_number DESC", (household,))]
    for number in played:
        summary = spoiler.season_summary(conn, household, number)
        if summary is None or summary["status"] not in ("in_progress", "watched"):
            continue
        try:
            if summary["status"] == "in_progress":
                data = board(conn, household, None, number)
                history, season_totals, season_kinds = data["history"], data["totals"], data["kinds"]
            else:
                history, season_totals, season_kinds = _watched_score(conn, household, number, members)
        except spoiler.EpisodeError:  # a season that cannot be scored yet adds nothing
            continue
        scored = [e for e in history if e["source"] is not None]
        if not scored:
            continue
        seasons.append({"number": number, "title": summary["title"], "status": summary["status"],
                        "episodes": len(scored), "totals": season_totals})
        for who, points in season_totals.items():
            totals[who] = totals.get(who, 0) + points
        for who, by_kind in season_kinds.items():
            for kind, got in by_kind.items():
                mine = kinds.setdefault(who, {}).setdefault(kind, {"right": 0, "cast": 0})
                mine["right"] += got["right"]
                mine["cast"] += got["cast"]
    return {"members": members, "seasons": seasons, "totals": totals, "kinds": kinds}


def _ids(conn, number, tribes):
    """{person key: appearance id} for those among `tribes`."""
    offered = {p["person_key"] for t in tribes for p in t["members"]}
    return {p["person_key"]: i for i, p in _people(conn, number).items() if p["person_key"] in offered}


def _earlier(conn, household, number, episode, steps, step, done):
    """The results of the finished steps that come before `step`."""
    typed = _typed_steps(conn, household, number)
    found = _step_outcomes(conn, household, number, episode, steps, [s for s in done if s in steps], typed)
    return {s: o for s, o in found.items() if steps.index(s) < steps.index(step)}


def _playing(conn, household, number, episode):
    """The base board, if this episode can be played: the one about to be watched, never finished."""
    base = spoiler.voting_board(conn, household, number)
    if base is None or base["data"] != "ready":
        raise GameError("no_episode_data")
    if episode != base["episode"] or not base["open"] or episode in _tapped(conn, household, number):
        raise GameError("closed")
    return base


def vote(conn, household, viewer_id, number, episode, step, choice):
    """Lock in a viewer's vote on a step. `choice` is {"tribe": key}, {"person": person key} or, for a step won by
    two players, {"people": [person key, person key]}."""
    conn.execute("BEGIN IMMEDIATE")  # a change must not slip in after the other vote has opened the seals
    try:
        base = _playing(conn, household, number, episode)
        state = _episode_state(conn, household, number, episode)
        if step not in _steps(state):
            raise GameError("no_such_step")
        kind = kind_of(step)
        if step not in state["opened"]:
            raise GameError("not_ready")
        steps = _steps(state)
        done = _done_steps(conn, household, number).get(episode, [])
        if step in done:
            raise GameError("frozen")
        members = _members(conn, household)
        if len(members) > 1 and len(_votes(conn, household, number).get(episode, {}).get(step, {})) == len(members):
            raise GameError("frozen")
        ids = _ids(conn, number, base["tribes"])
        tribe, person = choice.get("tribe"), ids.get(choice.get("person"))
        pair = choice.get("people")
        second = None
        if pair is not None:  # two players, for a step that two players won
            if (tribe, choice.get("person")) != (None, None) or step not in state["two"]:
                raise GameError("not_offered")
            if len(pair) != 2 or len(set(pair)) != 2 or not all(k in ids for k in pair):
                raise GameError("not_offered")
            person, second = ids[pair[0]], ids[pair[1]]
        elif (tribe is None) == (person is None):
            raise GameError("not_offered")
        elif step in state["two"]:
            raise GameError("two_needed" if person is not None else "not_offered")
        if tribe is not None and (kind not in CHOICE_OF_TRIBE or tribe not in {t["key"] for t in base["tribes"]}):
            raise GameError("not_offered")
        if person is not None:
            gone = _excluded(step, _earlier(conn, household, number, episode, steps, step, done))
            if person in gone or second in gone:
                raise GameError("not_offered")  # gone, safe or saved by what the earlier steps settled
        conn.execute(
            "INSERT INTO votes (viewer_id, season_number, episode, step, tribe_key, person_id, second_id, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(viewer_id, season_number, episode, step) DO UPDATE SET "
            "tribe_key = excluded.tribe_key, person_id = excluded.person_id, second_id = excluded.second_id, "
            "updated_at = excluded.updated_at",
            (viewer_id, number, episode, step, tribe, person, second, db.now_iso()),
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _add_step(state, kind, done):
    """Append a step of `kind` to the end. It opens at once if every step before it is finished: it is happening now.

    Fire-making adds two steps: who is saved from it, then who wins it.
    """
    if kind not in ADDABLE or (kind == "tribal" and state["nobody_home"]):  # nobody went home: no council to add
        raise GameError("no_such_step")
    if kind in ONCE and any(kind_of(s) == kind for s in state["extra"]):
        raise GameError("already_added")
    before = _steps(state)
    if kind == "fire":  # the pick may be left over from a fire-making that lost only its challenge
        added = [k for k in ("choice", "fire") if k not in state["extra"]]
    elif kind in ONCE:
        added = [kind]
    else:
        added = [kind + str(2 + len([s for s in state["extra"] if kind_of(s) == kind]))]
    state["extra"] = [*state["extra"], *added]
    if all(s in done for s in before):
        state["opened"] = [*state["opened"], added[0]]


def _remove_last(state):
    shown = _shown_extra(state)
    if not shown:
        raise GameError("no_such_step")
    gone = shown[-1]
    state["extra"] = [s for s in state["extra"] if s != gone]
    state["opened"] = [s for s in state["opened"] if s != gone]
    state["two"] = [s for s in state["two"] if s != gone]
    return gone


def _set_two_winners(conn, household, number, episode, state, done, wanted):
    """Make `wanted` the Immunity Challenges won by two players. One nobody has voted in can be switched either way."""
    steps = _steps(state)
    if any(s not in steps or kind_of(s) != "immunity" for s in wanted):
        raise GameError("no_such_step")
    wanted = [s for s in steps if s in set(wanted)]
    voted = _votes(conn, household, number).get(episode, {})
    for step in set(wanted) ^ set(state["two"]):
        if step in done or voted.get(step):
            raise GameError("has_votes")
    state["two"] = wanted


def set_curveballs(conn, household, number, episode, no_reward=None, nobody_home=None, add=None, remove_last=None,
                   two_winners=None):
    """Change the steps of the episode being played; None leaves a switch as it is.

    `add` puts one more step at the end (immunity, tribal, fire or final); `remove_last` takes the last added one away.
    `two_winners` lists the Immunity Challenges that two players won: each person then picks two. A step with a vote
    in it cannot be switched, because that vote was for the other kind of result.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        _playing(conn, household, number, episode)
        state = _episode_state(conn, household, number, episode)
        done = _done_steps(conn, household, number).get(episode, [])
        if no_reward is not None:
            # Whichever step comes first is open at once: it is happening now.
            first = "immunity" if no_reward else "reward"
            if first not in state["opened"]:
                state["opened"] = [first, *state["opened"]]
            state["no_reward"] = no_reward
        if nobody_home is not None:
            state["nobody_home"] = nobody_home
        if remove_last:
            gone = _remove_last(state)
            # Its votes and result go with it, so a step added again later starts empty.
            where = (number, episode, gone, household)
            conn.execute("DELETE FROM votes WHERE season_number = ? AND episode = ? AND step = ? AND viewer_id IN "
                         "(SELECT id FROM viewers WHERE household_id = ?)", where)
            for table in ("step_done", "step_results"):
                conn.execute(f"DELETE FROM {table} WHERE season_number = ? AND episode = ? AND step = ? "
                             "AND household_id = ?", where)
            done = [s for s in done if s != gone]
        if add is not None:
            _add_step(state, add, done)
        if two_winners is not None:
            _set_two_winners(conn, household, number, episode, state, done, two_winners)
        _save_state(conn, household, number, episode, state)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _clean_outcome(step, outcome, base, ids, excluded, two=False):
    """What a typed-in result for `step` says, checked against who was offered: {"tribes": set, "people": set}."""
    kind = kind_of(step)
    outcome = outcome or {}
    tribes, people = set(outcome.get("tribes") or ()), set(outcome.get("people") or ())
    offered = {p for p in ids if ids[p] not in excluded}
    if kind in CHOICE_OF_TRIBE:
        if not tribes <= {t["key"] for t in base["tribes"]} or not people <= offered:
            raise GameError("not_offered")
    elif tribes or not people <= offered:
        raise GameError("not_offered")
    if not tribes and not people:
        raise GameError("outcome_needed")
    if kind in ("choice", "fire", "final") and len(people) != 1:
        raise GameError("not_offered")
    if two and (tribes or len(people) != 2):
        raise GameError("not_offered")  # the step was won by two players
    return {"tribes": tribes, "people": {ids[p] for p in people}}


def finish_step(conn, household, number, episode, step, outcome=None):
    """Finish a step once everyone has locked a vote: the result comes from the data, or from `outcome`
    ({"tribes": [...], "people": [...]}) when the data has none. The next step then opens."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        base = _playing(conn, household, number, episode)
        state = _episode_state(conn, household, number, episode)
        steps = _steps(state)
        if step not in steps:
            raise GameError("no_such_step")
        done = [s for s in _done_steps(conn, household, number).get(episode, []) if s in steps]
        if step in done:
            raise GameError("already_done")
        members = {m["id"] for m in _members(conn, household)}
        voted = set(_votes(conn, household, number).get(episode, {}).get(step, {}))
        before = steps[:steps.index(step)]
        if step not in state["opened"] or not members <= voted or not all(s in done for s in before):
            raise GameError("not_ready")
        if step not in spoiler.official_step_known(conn, household, number, episode, steps):
            ids = _ids(conn, number, base["tribes"])
            earlier = _earlier(conn, household, number, episode, steps, step, done)
            clean = _clean_outcome(step, outcome, base, ids, _excluded(step, earlier), step in state["two"])
            for key in clean["tribes"]:
                conn.execute("INSERT INTO step_results (household_id, season_number, episode, step, tribe_key) "
                             "VALUES (?, ?, ?, ?, ?)", (household, number, episode, step, key))
            for person in clean["people"]:
                conn.execute("INSERT INTO step_results (household_id, season_number, episode, step, appearance_id) "
                             "VALUES (?, ?, ?, ?, ?)", (household, number, episode, step, person))
        conn.execute("INSERT INTO step_done (household_id, season_number, episode, step) VALUES (?, ?, ?, ?)",
                     (household, number, episode, step))
        coming = [s for s in steps if s not in state["opened"]]
        if coming:
            state["opened"] = [*state["opened"], coming[0]]
            _save_state(conn, household, number, episode, state)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def undo(conn, household, number):
    """Take back the finish of the episode just watched, and any results typed in for it."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        base = spoiler.voting_board(conn, household, number)
        if base is None or base["data"] != "ready":
            raise GameError("no_episode_data")
        how = _undoable(conn, household, number, base, _votes(conn, household, number).get(base["episode"], {}),
                        _tapped(conn, household, number))
        if how is None:
            raise GameError("nothing_to_undo")
        spoiler.reopen(conn, household, number)
        conn.execute("DELETE FROM manual_episodes WHERE household_id = ? AND season_number = ? AND episode = ?",
                     (household, number, how["episode"]))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def result(conn, household, number, episode, tribes, people, exits, reward_tribes=(), reward_people=(), winner=None):
    """Type in what happened in an episode the official results do not cover yet. `winner` is a person key."""
    conn.execute("BEGIN IMMEDIATE")  # the result and the move to the next episode happen together, or not at all
    try:
        base = spoiler.voting_board(conn, household, number)
        if base is None or base["data"] != "ready":
            raise GameError("no_episode_data")
        if not 1 <= episode <= base["episode"]:
            raise GameError("not_reached")
        if episode in spoiler.official_episodes(conn, number):
            raise GameError("official")
        offered = spoiler.voting_board(conn, household, number, episode)["tribes"]
        ids = _ids(conn, number, offered)
        keys = {t["key"] for t in offered}
        if (not set(tribes) | set(reward_tribes) <= keys
                or not set(people) | set(reward_people) | set(exits) <= set(ids)):
            raise GameError("not_offered")
        if winner is not None and (winner not in ids or winner in set(exits) or not any(
                kind_of(s) == "final" for s in _steps(_episode_state(conn, household, number, episode)))):
            raise GameError("not_offered")  # a winner is named only where there was a Final Tribal Council

        where = (household, number, episode)
        # What is typed in here replaces whatever was typed in step by step.
        conn.execute("DELETE FROM step_results WHERE household_id = ? AND season_number = ? AND episode = ?", where)
        conn.execute("DELETE FROM manual_episodes WHERE household_id = ? AND season_number = ? AND episode = ?", where)
        conn.execute("INSERT INTO manual_episodes (household_id, season_number, episode, updated_at) VALUES (?, ?, ?, ?)",
                     (*where, db.now_iso()))
        rows = ([("immunity", key, None) for key in set(tribes)] + [("immunity", None, ids[p]) for p in set(people)]
                + [("reward", key, None) for key in set(reward_tribes)] + [("reward", None, ids[p]) for p in set(reward_people)]
                + [("exit", None, ids[p]) for p in set(exits)]
                + ([("winner", None, ids[winner])] if winner is not None else []))
        conn.executemany("INSERT INTO manual_results (household_id, season_number, episode, kind, tribe_key, appearance_id) "
                         "VALUES (?, ?, ?, ?, ?, ?)", [(*where, *row) for row in rows])
        if episode == base["episode"] and base["open"]:
            spoiler.set_episode(conn, household, number, episode + 1)  # saving also finishes the episode, and commits
        else:
            conn.commit()
    except BaseException:
        conn.rollback()
        raise
