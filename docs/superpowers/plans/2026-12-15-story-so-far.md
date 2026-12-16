# Story So Far Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Story tab to the Who's who dialog that lists, for each finished episode, who left and how, tribe swaps, the merge, and returns.

**Architecture:** Two nullable columns (`roster_events.how`, `tribe_events.merged`) are filled by the existing survivoR import. `spoiler.py` derives the entries at read time from events earlier than the saved episode and serves them at `GET /api/seasons/{n}/story`. The React dialog gains a Cast / Story tab pair and a `StoryList` component; the episode bar, saved position and Finished button are shared.

**Tech Stack:** FastAPI, SQLite, pytest; React 18, Vite, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-story-so-far-design.md`. Builds on `2026-12-15-episode-whos-who-design.md` (already shipped).

**Ground rules (from earlier builds):**
- Work on a branch, never on `main`. Run each test to see it fail before writing the code that fixes it.
- Use the Edit or Write tools for app code, not shell heredocs, so the security-guidance hook can warn.
- The repo is public. Invented names only (Ann Alpha, Coral Reach, and so on) in code, tests, docs and screenshots. No hostnames, IPs, surnames or real cast data anywhere in the repo.
- Never open or print real survivoR rows for seasons not marked watched, and do not print rows for the in-progress ones either.
- Commit steps run only after the user has said to commit. Never push or run `./deploy.sh` without an explicit yes.
- Commit messages end with the attribution line the session's system reminder gives.

Backend tests: `.venv/bin/python -m pytest -q`. Frontend tests: `cd frontend && npx vitest run`. Browser tests: `npx playwright test --trace off`.

---

## File map

| File | Change |
|---|---|
| `survivor_tracker/db.py` | Add `how` and `merged` columns; migrate older databases in `init` |
| `survivor_tracker/episodes.py` | `exit_how`; write `how` on a player's last exit; write `merged` |
| `survivor_tracker/spoiler.py` | `_story_at`, `story` |
| `survivor_tracker/api.py` | `GET /api/seasons/{number}/story` |
| `scripts/make_demo_db.py` | Demo season gets how, a merge and a return |
| `frontend/src/api.js` | `getStory` |
| `frontend/src/components/StoryList.jsx` (+ test) | New: renders the entries |
| `frontend/src/components/WhosWho.jsx` (+ test) | Tabs, story state, bio from a story face |
| `frontend/src/styles.css` | Tab and story styles |
| `e2e/whos-who.spec.js` | Story tab walk |
| `docs/superpowers/specs/2026-12-15-story-so-far-design.md`, `README.md` | Small corrections and a README line |

New test files: `tests/test_story.py`, `tests/test_story_api.py`.

---

### Task 0: Branch

- [ ] **Step 1: Create the branch**

```bash
cd /home/wheat/survivor-tracker && git switch -c story-so-far && git status --short
```

Expected: on `story-so-far`; the new spec and this plan show as untracked. (Untracked files come along; nothing is lost.)

- [ ] **Step 2: Baseline**

Run: `.venv/bin/python -m pytest -q && (cd frontend && npx vitest run)`
Expected: 247 backend and 99 frontend tests pass.

---

### Task 1: Schema columns and migration

**Files:**
- Modify: `survivor_tracker/db.py`, `tests/episode_helpers.py`, `scripts/make_demo_db.py`, `survivor_tracker/episodes.py`
- Test: `tests/test_episode_schema.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_episode_schema.py` (add `import sqlite3` and `import pytest` to its imports if missing):

```python
def columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def test_new_columns_exist_on_a_fresh_database(conn):
    assert "how" in columns(conn, "roster_events")
    assert "merged" in columns(conn, "tribe_events")


def test_how_only_accepts_known_values(conn):
    season(conn)
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('A', 'A')")
    conn.execute("INSERT INTO appearances (season_number, person_id) VALUES (1, 1)")
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (1, 1, 'out', 'voted')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (1, 2, 'out', 'banished')")


def test_merged_defaults_to_zero(conn):
    season(conn)
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('A', 'A')")
    conn.execute("INSERT INTO appearances (season_number, person_id) VALUES (1, 1)")
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (1, 2, 'a')")
    assert conn.execute("SELECT merged FROM tribe_events").fetchone()["merged"] == 0


def test_an_older_database_is_migrated_and_keeps_its_rows(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.executescript("""
        CREATE TABLE roster_events (appearance_id INTEGER NOT NULL, episode INTEGER NOT NULL,
          kind TEXT NOT NULL CHECK (kind IN ('out','back')), PRIMARY KEY (appearance_id, episode, kind));
        CREATE TABLE tribe_events (appearance_id INTEGER NOT NULL, episode INTEGER NOT NULL,
          tribe_key TEXT NOT NULL, PRIMARY KEY (appearance_id, episode));
        INSERT INTO roster_events VALUES (7, 2, 'out');
        INSERT INTO tribe_events VALUES (7, 3, 'a');
    """)
    raw.commit()
    raw.close()
    conn = db.connect(path)
    db.init(conn)
    db.init(conn)  # running it again changes nothing
    assert tuple(conn.execute("SELECT episode, kind, how FROM roster_events").fetchone()) == (2, "out", None)
    assert tuple(conn.execute("SELECT episode, tribe_key, merged FROM tribe_events").fetchone()) == (3, "a", 0)
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_episode_schema.py -q`
Expected: 4 new failures: `no such column` or `AssertionError` on the column sets.

- [ ] **Step 3: Add the columns and the migration**

In `survivor_tracker/db.py`, replace

```python
  kind TEXT NOT NULL CHECK (kind IN ('out','back')),
  PRIMARY KEY (appearance_id, episode, kind)
```

with

```python
  kind TEXT NOT NULL CHECK (kind IN ('out','back')),
  how TEXT CHECK (how IS NULL OR how IN ('voted','quit','medical','other')),
  PRIMARY KEY (appearance_id, episode, kind)
```

Replace

```python
  tribe_key TEXT NOT NULL,
  PRIMARY KEY (appearance_id, episode)
```

with

```python
  tribe_key TEXT NOT NULL,
  merged INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (appearance_id, episode)
```

Replace the `init` function

```python
def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()
```

with

```python
# Columns added after a table first shipped. CREATE TABLE IF NOT EXISTS leaves an older table alone,
# so init adds any that are missing. Names and definitions are constants, never user input.
NEW_COLUMNS = (
    ("roster_events", "how", "TEXT CHECK (how IS NULL OR how IN ('voted','quit','medical','other'))"),
    ("tribe_events", "merged", "INTEGER NOT NULL DEFAULT 0"),
)


def init(conn):
    conn.executescript(SCHEMA)
    for table, column, definition in NEW_COLUMNS:
        if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()
```

- [ ] **Step 4: Run the whole backend suite and watch the old inserts break**

Run: `.venv/bin/python -m pytest -q 2>&1 | tail -15`
Expected: the four new tests pass, but many older tests fail with `table roster_events has 4 columns but 3 values were supplied` (or the same for `tribe_events`). Positional `INSERT ... VALUES` no longer fits.

- [ ] **Step 5: Name the columns in every existing insert**

In `tests/episode_helpers.py`, replace

```python
            conn.execute("INSERT INTO roster_events VALUES (?, ?, ?)", (ids[name], episode, kind))
```

with

```python
            conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, ?)",
                         (ids[name], episode, kind))
```

and replace

```python
            conn.execute("INSERT INTO tribe_events VALUES (?, ?, ?)", (ids[name], episode, key))
```

with

```python
            conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, ?, ?)",
                         (ids[name], episode, key))
```

In `survivor_tracker/episodes.py`, replace

```python
            conn.execute("INSERT OR REPLACE INTO roster_events VALUES (?, ?, ?)", (appearance_id, episode, kind))
```

with

```python
            conn.execute("INSERT OR REPLACE INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, ?)",
                         (appearance_id, episode, kind))
```

and replace

```python
            conn.execute("INSERT OR REPLACE INTO tribe_events VALUES (?, ?, ?)",
                         (appearance_id, 0 if first else int(r["episode"]), key))
```

with

```python
            conn.execute("INSERT OR REPLACE INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, ?, ?)",
                         (appearance_id, 0 if first else int(r["episode"]), key))
```

In `scripts/make_demo_db.py`, replace

```python
        conn.execute("INSERT INTO roster_events VALUES (?, ?, 'out')", (ids[name], episode))
    conn.execute("INSERT INTO tribe_events VALUES (?, 3, 'm')", (ids["Gia Hart"],))
    conn.execute("INSERT INTO tribe_events VALUES (?, 3, 't')", (ids["Kit Lowe"],))
```

with

```python
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, 'out')", (ids[name], episode))
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, 3, 'm')", (ids["Gia Hart"],))
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, 3, 't')", (ids["Kit Lowe"],))
```

- [ ] **Step 6: Run the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass (251).

- [ ] **Step 7: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/db.py survivor_tracker/episodes.py scripts/make_demo_db.py tests/episode_helpers.py tests/test_episode_schema.py
git commit -m "feat: how and merged columns for the story, with a migration"
```

---

### Task 2: Import writes how and merged

**Files:**
- Modify: `survivor_tracker/episodes.py`
- Test: `tests/test_episodes_import.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_episodes_import.py`:

```python
@pytest.mark.parametrize("text, how", [
    ("1st voted out", "voted"), ("12th voted out", "voted"), ("Quit", "quit"),
    ("Medically evacuated", "medical"), ("Removed from game", "other"), ("", None), (None, None),
])
def test_exit_how_reads_the_result_text(text, how):
    assert episodes.exit_how(text) == how


def test_how_is_stored_only_on_a_players_last_exit(seeded):
    conn, ids = seeded
    everyone = [boot(c, e, "In the game") for c in ("C1", "C3", "C4") for e in (1, 2, 3, 4)]
    data = {
        "castaways": [
            cast("C1", "Ann", "Ann Alpha", 30),
            {**cast("C2", "Ben", "Benjamin Beta", 31), "result": "5th voted out"},
            cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33),
        ],
        "episodes": DATA["episodes"],
        "boot_mapping": everyone + [boot("C2", 1, "In the game"), boot("C2", 2, "Redemption Island"),
                                    boot("C2", 3, "Returned")],
        "tribe_mapping": [],
    }
    assert episodes.import_season(conn, 1, data) == "ready"
    rows = [tuple(r) for r in conn.execute(
        "SELECT episode, kind, how FROM roster_events WHERE appearance_id = ? ORDER BY episode, kind",
        (ids["Ben Beta"],))]
    assert rows == [(1, "out", None), (3, "back", None), (3, "out", "voted")]


def test_only_merged_tribe_rows_set_the_merged_flag(seeded):
    conn, ids = seeded
    episodes.import_season(conn, 1, DATA)
    rows = [tuple(r) for r in conn.execute(
        "SELECT episode, merged FROM tribe_events WHERE appearance_id = ? ORDER BY episode", (ids["Ann Alpha"],))]
    assert rows == [(0, 0), (3, 1)]


def test_missing_result_text_leaves_how_empty_and_the_season_ready(seeded):
    conn, _ = seeded
    assert episodes.import_season(conn, 1, DATA) == "ready"
    assert conn.execute("SELECT COUNT(*) c FROM roster_events WHERE how IS NOT NULL").fetchone()["c"] == 0


def test_importing_twice_gives_the_same_how_and_merged_values(seeded):
    conn, _ = seeded
    data = {**DATA, "castaways": [{**r, "result": "2nd voted out"} for r in DATA["castaways"]]}

    def snapshot():
        return (
            [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")],
            [tuple(r) for r in conn.execute("SELECT * FROM tribe_events ORDER BY 1, 2")],
        )

    episodes.import_season(conn, 1, data)
    first = snapshot()
    episodes.import_season(conn, 1, data)
    assert snapshot() == first
    assert any(row[3] == "voted" for row in first[0])
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_episodes_import.py -q`
Expected: failures: `module 'survivor_tracker.episodes' has no attribute 'exit_how'`; the others fail on `how` being `None` or `merged` being `0`.

- [ ] **Step 3: Implement**

In `survivor_tracker/episodes.py`, add this function above `_real_tribe`:

```python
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
```

In `import_season`, replace

```python
    for appearance_id, cid in matched.items():
        for episode, kind in roster_events(sorted(in_game.get(cid, ())), last_aired):
            conn.execute("INSERT OR REPLACE INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, ?)",
                         (appearance_id, episode, kind))
```

with

```python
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
```

and replace

```python
            conn.execute("INSERT OR REPLACE INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, ?, ?)",
                         (appearance_id, 0 if first else int(r["episode"]), key))
```

with

```python
            merged = 0 if first else int(r.get("tribe_status") == "Merged")
            conn.execute(
                "INSERT OR REPLACE INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                (appearance_id, 0 if first else int(r["episode"]), key, merged))
```

- [ ] **Step 4: Run the backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/episodes.py tests/test_episodes_import.py
git commit -m "feat: import how a player left and which tribe move is the merge"
```

---

### Task 3: The story, built on the server

**Files:**
- Modify: `survivor_tracker/spoiler.py`
- Create: `tests/test_story.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_story.py`:

```python
"""Story entries on an invented six-episode season (Ann, Ben on Tala; Cy, Dee, Eli on Moku).

  Ben is voted out in 2. Cy leaves for a medical reason in 3 and is back in 5.
  Episode 3 swaps Ann and Dee. Eli moves to Tala in 4. Episode 5 is the merge into Rakau.
"""
import json

import pytest
from episode_helpers import at, make_season

from survivor_tracker import spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def out(conn, ids, name, episode, how):
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (?, ?, 'out', ?)",
                 (ids[name], episode, how))


def back(conn, ids, name, episode):
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, 'back')",
                 (ids[name], episode))


def move(conn, ids, name, episode, key, merged=0):
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                 (ids[name], episode, key, merged))


@pytest.fixture
def season(conn):
    ids = make_season(conn, events=False)
    conn.execute("INSERT INTO tribes VALUES (1, 'c', 'Rakau', '#c77dff', '#10242a')")
    out(conn, ids, "Ben Beta", 2, "voted")
    out(conn, ids, "Cy Gamma", 3, "medical")
    back(conn, ids, "Cy Gamma", 5)
    move(conn, ids, "Ann Alpha", 3, "b")
    move(conn, ids, "Dee Delta", 3, "a")
    move(conn, ids, "Eli Eps", 4, "a")
    for name in ("Ann Alpha", "Cy Gamma", "Dee Delta", "Eli Eps"):
        move(conn, ids, name, 5, "c", merged=1)
    conn.commit()
    return conn


def ids_of(conn):
    return {r["name"]: r["id"] for r in conn.execute(
        "SELECT a.id, p.name FROM appearances a JOIN people p ON p.id = a.person_id")}


def entries(conn):
    return {e["episode"]: e["items"] for e in spoiler.story(conn, 1)["entries"]}


@pytest.mark.parametrize("position, shown", [(1, []), (2, []), (3, [2]), (4, [3, 2]), (6, [5, 4, 3, 2])])
def test_entries_stop_before_the_saved_episode(season, position, shown):
    at(season, position)
    assert [e["episode"] for e in spoiler.story(season, 1)["entries"]] == shown


def test_each_kind_of_item(season):
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[5]] == ["merge", "return"]
    assert found[5][0]["tribe"]["name"] == "Rakau" and found[5][0]["count"] == 4
    assert found[5][1]["person"]["name"] == "Cy Gamma"
    assert [i["kind"] for i in found[4]] == ["move"]
    assert found[4][0]["person"]["name"] == "Eli Eps" and found[4][0]["tribe"]["name"] == "Tala"
    assert [i["kind"] for i in found[3]] == ["swap", "exit"]
    swap = found[3][0]["tribes"]
    assert [(t["name"], [m["name"] for m in t["members"]]) for t in swap] == [
        ("Moku", ["Ann Alpha"]), ("Tala", ["Dee Delta"])]
    assert found[3][1]["person"]["name"] == "Cy Gamma" and found[3][1]["how"] == "medical"
    assert [(i["kind"], i["person"]["name"], i["how"]) for i in found[2]] == [("exit", "Ben Beta", "voted")]


def test_only_the_first_merge_episode_is_the_merge(season):
    move(season, ids_of(season), "Ann Alpha", 4, "c", merged=1)
    season.commit()
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[4]] == ["merge", "move"]
    assert found[4][0]["count"] == 1
    assert [i["kind"] for i in found[5]] == ["swap", "return"]


def test_a_returning_player_is_not_also_listed_as_a_move(season):
    ids = ids_of(season)
    back(season, ids, "Ben Beta", 4)
    move(season, ids, "Ben Beta", 4, "a")
    season.commit()
    at(season, 6)
    found = entries(season)
    assert [i["kind"] for i in found[4]] == ["move", "return"]
    assert found[4][0]["person"]["name"] == "Eli Eps"
    assert found[4][1]["person"]["name"] == "Ben Beta"


def test_someone_who_never_leaves_is_never_an_exit(season):
    at(season, 6)
    exits = [i["person"]["name"] for items in entries(season).values() for i in items if i["kind"] == "exit"]
    assert "Ann Alpha" not in exits


def test_nothing_from_the_saved_episode_or_later_is_sent(season):
    at(season, 4)
    text = json.dumps(spoiler.story(season, 1))
    assert "Rakau" not in text  # the merge is in episode 5
    assert "Eli" not in text  # his move is in episode 4


def test_no_outcome_fields_are_sent(season):
    at(season, 6)
    text = json.dumps(spoiler.story(season, 1)).lower()
    assert not any(word in text for word in FORBIDDEN)


def test_missing_or_incomplete_data_gives_no_entries(conn):
    make_season(conn, data="incomplete")
    assert spoiler.story(conn, 1) == {"episode": 1, "data": "incomplete", "entries": []}


def test_no_episode_data_at_all_reads_as_missing(conn):
    make_season(conn, data=None)
    assert spoiler.story(conn, 1) == {"episode": 1, "data": "missing", "entries": []}


def test_an_unknown_season_is_none(conn):
    assert spoiler.story(conn, 9) is None


def test_a_season_not_in_progress_is_refused(conn):
    make_season(conn, status="watched")
    with pytest.raises(spoiler.EpisodeError) as refused:
        spoiler.story(conn, 1)
    assert refused.value.code == "not_in_progress"
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_story.py -q`
Expected: every test fails with `module 'survivor_tracker.spoiler' has no attribute 'story'`.

- [ ] **Step 3: Implement**

In `survivor_tracker/spoiler.py`, replace

```python
import json

from . import bio as bio_parse
```

with

```python
import json
from collections import defaultdict

from . import bio as bio_parse
```

Append at the end of the file (use Edit, replacing the last line `    return {"episode": stored, "season_complete": episode == last + 1}` with itself plus the code below):

```python
    return {"episode": stored, "season_complete": episode == last + 1}


def _by_name(person):
    return person["name"].casefold()


def _story_at(conn, number, episode):
    """What happened in each episode before `episode`, newest first. Only earlier events are read."""
    watched = _watched_seasons_by_person(conn)
    people = {}
    for r in conn.execute(
        "SELECT a.id, a.person_id, p.key AS person_key, p.name, a.age, a.hometown, a.occupation, a.image_path "
        "FROM appearances a JOIN people p ON p.id = a.person_id WHERE a.season_number = ?", (number,)
    ):
        people[r["id"]] = _cast_item(
            {**dict(r), "tribe_name": None, "tribe_color": None, "tribe_text": None}, watched, number)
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

    entries = []
    for e in sorted(set(roster) | set(moves), reverse=True):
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
    episode = _position(conn, number)
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "entries": []}
    return {"episode": episode, "data": "ready", "entries": _story_at(conn, number, episode)}
```

- [ ] **Step 4: Run the backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass, including the boundary test (`spoiler.py` is allowed to read the tables).

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/spoiler.py tests/test_story.py
git commit -m "feat: the story so far, built on the server from earlier episodes only"
```

---

### Task 4: The story endpoint

**Files:**
- Modify: `survivor_tracker/api.py`
- Create: `tests/test_story_api.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_story_api.py`:

```python
import pytest
from episode_helpers import make_season
from fastapi.testclient import TestClient

from survivor_tracker import api, db


def build(tmp_path, **season_args):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    make_season(conn, **season_args)
    conn.close()
    return TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}))


@pytest.fixture
def client(tmp_path):
    return build(tmp_path)


def test_the_story_is_empty_at_the_start(client):
    assert client.get("/api/seasons/1/story").json() == {"episode": 1, "data": "ready", "entries": []}


def test_finishing_episodes_adds_entries(client):
    client.put("/api/seasons/1/episode", json={"episode": 2})
    client.put("/api/seasons/1/episode", json={"episode": 3})
    body = client.get("/api/seasons/1/story").json()
    assert body["episode"] == 3
    assert [e["episode"] for e in body["entries"]] == [2]
    item = body["entries"][0]["items"][0]
    assert item["kind"] == "exit" and item["person"]["name"] == "Ben Beta" and item["how"] is None


def test_an_unknown_season_is_404(client):
    response = client.get("/api/seasons/9/story")
    assert response.status_code == 404 and response.json()["detail"] == "season not found"


def test_a_season_not_in_progress_is_409(tmp_path):
    response = build(tmp_path, status="watched").get("/api/seasons/1/story")
    assert response.status_code == 409 and response.json()["detail"] == "not_in_progress"


def test_missing_episode_data_gives_an_empty_story(tmp_path):
    body = build(tmp_path, data=None).get("/api/seasons/1/story").json()
    assert body == {"episode": 1, "data": "missing", "entries": []}


def test_responses_are_not_cached(client):
    assert client.get("/api/seasons/1/story").headers["Cache-Control"] == "no-store"
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_story_api.py -q`
Expected: failures: the 404 test fails on the `detail` text (`Not Found` is not `season not found`), the 409 test gets 404, the others get 404 or a `KeyError`.

- [ ] **Step 3: Add the route**

In `survivor_tracker/api.py`, replace

```python
    @app.put("/api/seasons/{number}/episode")
```

with

```python
    @app.get("/api/seasons/{number}/story")
    def get_story(number: int, conn=Depends(get_conn)):
        try:
            data = spoiler.story(conn, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.put("/api/seasons/{number}/episode")
```

- [ ] **Step 4: Run the backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/api.py tests/test_story_api.py
git commit -m "feat: story endpoint"
```

---

### Task 5: Demo season with a quit, a medical exit, a return and a merge

**Files:**
- Modify: `scripts/make_demo_db.py`, `tests/test_make_demo_db.py`

- [ ] **Step 1: Update the demo test and add a story test**

In `tests/test_make_demo_db.py`, replace

```python
    assert [m["name"] for m in later["out"]] == ["Ina Joss", "Mae Nox", "Pru Quill"]
```

with

```python
    assert [m["name"] for m in later["out"]] == ["Ina Joss", "Mae Nox", "Ola Pym", "Pru Quill"]
```

and append:

```python
def test_demo_story_has_every_kind_of_item(tmp_path):
    from survivor_tracker import db, spoiler
    mod = load_script()
    mod.main(tmp_path)
    conn = db.connect(tmp_path / "survivor.db")
    conn.execute("UPDATE episode_position SET episode = 5 WHERE season_number = 4")
    conn.commit()
    found = {e["episode"]: e["items"] for e in spoiler.story(conn, 4)["entries"]}
    assert sorted(found) == [1, 2, 3, 4]
    assert [i["kind"] for i in found[4]] == ["merge", "return"]
    assert found[4][0]["tribe"]["name"] == "Rakau" and found[4][0]["count"] == 6
    assert [i["kind"] for i in found[3]] == ["swap", "exit"]
    assert [(i["person"]["name"], i["how"]) for i in found[2]] == [("Mae Nox", "medical"), ("Ola Pym", "voted")]
    assert [(i["person"]["name"], i["how"]) for i in found[1]] == [("Ina Joss", "quit")]
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_make_demo_db.py -q`
Expected: 2 failures (the out list lacks Ola Pym; the story has no episode 4 entries).

- [ ] **Step 3: Extend the demo season**

In `scripts/make_demo_db.py`, replace

```python
    for key, name, color in (("t", "Tala", "#e07b39"), ("m", "Moku", "#4ec0ce"), ("s", "Sina", "#e3cd4f")):
```

with

```python
    for key, name, color in (("t", "Tala", "#e07b39"), ("m", "Moku", "#4ec0ce"), ("s", "Sina", "#e3cd4f"),
                             ("x", "Rakau", "#c77dff")):
```

Replace

```python
    for name, episode in (("Ina Joss", 1), ("Mae Nox", 2), ("Pru Quill", 3)):
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, ?, 'out')", (ids[name], episode))
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, 3, 'm')", (ids["Gia Hart"],))
    conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key) VALUES (?, 3, 't')", (ids["Kit Lowe"],))
```

with

```python
    for name, episode, how in (("Ina Joss", 1, "quit"), ("Mae Nox", 2, "medical"),
                               ("Ola Pym", 2, "voted"), ("Pru Quill", 3, "voted")):
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (?, ?, 'out', ?)",
                     (ids[name], episode, how))
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 4, 'back')", (ids["Ola Pym"],))
    merge = tuple((name, 4, "x", 1) for name in ("Gia Hart", "Hal Iver", "Kit Lowe", "Ned Orr", "Ola Pym", "Rex Sloan"))
    for name, episode, key, merged in (("Gia Hart", 3, "m", 0), ("Kit Lowe", 3, "t", 0)) + merge:
        conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                     (ids[name], episode, key, merged))
```

Update the function's docstring to: `"""Season 4: invented, in progress, four tribes, five episodes: a swap in 3, the merge and a return in 4."""`

- [ ] **Step 4: Run the backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add scripts/make_demo_db.py tests/test_make_demo_db.py
git commit -m "test: demo season with a quit, a medical exit, a return and a merge"
```

---

### Task 6: Frontend API call and the StoryList component

**Files:**
- Modify: `frontend/src/api.js`
- Create: `frontend/src/components/StoryList.jsx`, `frontend/src/components/StoryList.test.jsx`

- [ ] **Step 1: Write the failing tests**

Create `frontend/src/components/StoryList.test.jsx`:

```jsx
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import StoryList from './StoryList';

const person = (key, name) => ({ person_key: key, name, image: `/img/${key}.jpg`, other_watched_seasons: [] });
const tribe = (name, color = '#4ec0ce') => ({ name, color, text_color: '#000' });

const entries = [
  { episode: 4, items: [
    { kind: 'merge', tribe: tribe('Rakau', '#c77dff'), count: 6 },
    { kind: 'return', person: person('o', 'Ola Pym') },
  ] },
  { episode: 3, items: [
    { kind: 'swap', tribes: [
      { ...tribe('Moku'), members: [person('g', 'Gia Hart')] },
      { ...tribe('Tala', '#e07b39'), members: [person('k', 'Kit Lowe')] },
    ] },
    { kind: 'exit', person: person('p', 'Pru Quill'), how: 'voted' },
  ] },
  { episode: 2, items: [
    { kind: 'exit', person: person('m', 'Mae Nox'), how: 'medical' },
    { kind: 'exit', person: person('x', 'Xan Yew'), how: null },
    { kind: 'move', person: person('h', 'Hal Iver'), tribe: tribe('Tala', '#e07b39') },
  ] },
  { episode: 1, items: [{ kind: 'exit', person: person('i', 'Ina Joss'), how: 'quit' }] },
];

test('one heading per episode, newest first', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent))
    .toEqual(['Episode 4', 'Episode 3', 'Episode 2', 'Episode 1']);
});

test('each kind of item reads in plain words', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getByText('The merge: Rakau, 6 players')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ola Pym returned' })).toBeInTheDocument();
  expect(screen.getByText('Tribes swapped')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pru Quill voted out' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Mae Nox left the game (medical)' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ina Joss quit' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Hal Iver joined Tala' })).toBeInTheDocument();
});

test('an exit with no known reason just says left', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getByRole('button', { name: 'Xan Yew left' })).toBeInTheDocument();
});

test('a swap lists the players under their new tribe', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  const swap = screen.getByText('Tribes swapped').closest('li');
  expect(within(swap).getByText('Moku')).toBeInTheDocument();
  expect(within(swap).getByRole('button', { name: 'Gia Hart' })).toBeInTheDocument();
  expect(within(swap).getByRole('button', { name: 'Kit Lowe' })).toBeInTheDocument();
});

test('a merge of one player is not pluralised', () => {
  render(<StoryList entries={[{ episode: 4, items: [{ kind: 'merge', tribe: tribe('Rakau'), count: 1 }] }]}
    episode={5} onSelect={() => {}} />);
  expect(screen.getByText('The merge: Rakau, 1 player')).toBeInTheDocument();
});

test('tapping a person reports them and the button that was tapped', async () => {
  const onSelect = vi.fn();
  render(<StoryList entries={entries} episode={5} onSelect={onSelect} />);
  const button = screen.getByRole('button', { name: 'Pru Quill voted out' });
  await userEvent.click(button);
  expect(onSelect).toHaveBeenCalledWith(entries[1].items[1].person, button);
});

test('every face image has a size', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  for (const img of document.querySelectorAll('.story-person img')) {
    expect(img).toHaveAttribute('width');
    expect(img).toHaveAttribute('height');
  }
});

test('episode one says nothing has happened yet', () => {
  render(<StoryList entries={[]} episode={1} onSelect={() => {}} />);
  expect(screen.getByText('Nothing yet. Finish episode 1 to see what happened.')).toBeInTheDocument();
});

test('later episodes with no recorded events say so', () => {
  render(<StoryList entries={[]} episode={4} onSelect={() => {}} />);
  expect(screen.getByText('No exits, tribe changes or returns are recorded through episode 3.')).toBeInTheDocument();
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/components/StoryList.test.jsx`
Expected: cannot resolve `./StoryList`.

- [ ] **Step 3: Implement**

In `frontend/src/api.js`, after `getWhosWho`, add:

```js
export const getStory = (n) => request(`/api/seasons/${n}/story`);
```

Create `frontend/src/components/StoryList.jsx`:

```jsx
const LEFT = { voted: 'voted out', quit: 'quit', medical: 'left the game (medical)' };
const players = (n) => `${n} player${n === 1 ? '' : 's'}`;

function PersonButton({ person, onSelect, children }) {
  return (
    <button className="story-person" onClick={(e) => onSelect(person, e.currentTarget)}>
      {person.image
        ? <img src={person.image} alt="" width="36" height="48" loading="lazy" />
        : <span className="silhouette" />}
      <span>{children}</span>
    </button>
  );
}

function Swatch({ tribe }) {
  return tribe.color ? <i aria-hidden="true" style={{ background: tribe.color }} /> : null;
}

function Item({ item, onSelect }) {
  switch (item.kind) {
    case 'exit':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} {LEFT[item.how] ?? 'left'}</PersonButton></li>;
    case 'return':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} returned</PersonButton></li>;
    case 'move':
      return (
        <li>
          <PersonButton person={item.person} onSelect={onSelect}>
            {item.person.name} joined {item.tribe.name ?? 'a new tribe'}
          </PersonButton>
        </li>
      );
    case 'merge':
      return (
        <li className="story-note">
          <Swatch tribe={item.tribe} />
          The merge: {item.tribe.name ?? 'a new tribe'}, {players(item.count)}
        </li>
      );
    case 'swap':
      return (
        <li className="story-swap">
          <p className="story-note">Tribes swapped</p>
          <ul>
            {item.tribes.map((t) => (
              <li key={t.name ?? 'none'}>
                <span className="story-tribe"><Swatch tribe={t} />{t.name ?? 'Another tribe'}</span>
                {t.members.map((m) => (
                  <PersonButton key={m.person_key} person={m} onSelect={onSelect}>{m.name}</PersonButton>
                ))}
              </li>
            ))}
          </ul>
        </li>
      );
    default:
      return null;
  }
}

export default function StoryList({ entries, episode, onSelect }) {
  if (!entries.length) {
    return (
      <p className="muted">
        {episode <= 1
          ? 'Nothing yet. Finish episode 1 to see what happened.'
          : `No exits, tribe changes or returns are recorded through episode ${episode - 1}.`}
      </p>
    );
  }
  return (
    <div className="story">
      {entries.map((entry) => (
        <section key={entry.episode} className="story-episode">
          <h3>Episode {entry.episode}</h3>
          <ul>
            {entry.items.map((item, i) => <Item key={i} item={item} onSelect={onSelect} />)}
          </ul>
        </section>
      ))}
    </div>
  );
}
```

- [ ] **Step 4: Run the frontend suite**

Run: `cd frontend && npx vitest run`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add frontend/src/api.js frontend/src/components/StoryList.jsx frontend/src/components/StoryList.test.jsx
git commit -m "feat: story list component"
```

---

### Task 7: Tabs in the Who's who dialog

**Files:**
- Modify: `frontend/src/components/WhosWho.jsx`, `frontend/src/components/WhosWho.test.jsx`

- [ ] **Step 1: Write the failing tests**

In `frontend/src/components/WhosWho.test.jsx`, replace

```jsx
const season = { number: 4, title: 'Coral Reach' };
```

with

```jsx
const season = { number: 4, title: 'Coral Reach' };
const STORY_ENTRIES = [
  { episode: 4, items: [
    { kind: 'merge', tribe: { name: 'Rakau', color: '#c77dff', text_color: '#10242a' }, count: 6 },
    { kind: 'return', person: person('d', 'Ola Pym') },
  ] },
  { episode: 3, items: [{ kind: 'exit', person: person('e', 'Pru Quill'), how: 'voted' }] },
];
const story = (episode, entries = STORY_ENTRIES) => ({ episode, data: 'ready', entries });
```

and in `beforeEach`, after the `api.getWhosWho.mockResolvedValue(roster(5));` line add:

```jsx
  api.getStory.mockResolvedValue(story(5));
```

Append these tests:

```jsx
test('the Cast tab is open first', async () => {
  await open();
  expect(screen.getByRole('tab', { name: 'Cast' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveAttribute('aria-selected', 'false');
});

test('the Story tab lists the finished episodes instead of the cast', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('heading', { name: 'Episode 4' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pru Quill voted out' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ann Alpha, Tala' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('tab', { name: 'Cast' }));
  expect(screen.getByRole('button', { name: 'Ann Alpha, Tala' })).toBeInTheDocument();
});

test('arrow keys move between the tabs', async () => {
  await open();
  screen.getByRole('tab', { name: 'Cast' }).focus();
  await userEvent.keyboard('{ArrowRight}');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveFocus();
  await userEvent.keyboard('{ArrowLeft}');
  expect(screen.getByRole('tab', { name: 'Cast' })).toHaveFocus();
});

test('a face in the story opens the bio without previous and next', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  await userEvent.click(screen.getByRole('button', { name: 'Pru Quill voted out' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  expect(api.getBio).toHaveBeenLastCalledWith('e', 4, false);
  expect(within(sheet).queryByRole('button', { name: 'Next castaway' })).not.toBeInTheDocument();
  expect(within(sheet).queryByRole('button', { name: 'Previous castaway' })).not.toBeInTheDocument();
});

test('finishing an episode on the Story tab reloads the story', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  api.getWhosWho.mockResolvedValue(roster(6));
  api.getStory.mockResolvedValue(story(6, [
    { episode: 5, items: [{ kind: 'exit', person: person('f', 'Rex Sloan'), how: 'quit' }] }, ...STORY_ENTRIES]));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByRole('heading', { name: 'Episode 5' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Rex Sloan quit' })).toBeInTheDocument();
});

test('a story that fails to load says so on the Story tab', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  api.getStory.mockRejectedValueOnce(new Error('500'));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByText('Could not load the story.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeDisabled();
});

test('the live region describes the story on the Story tab', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 5. 2 episodes in the story.');
});

test('missing episode data shows the same notice on the Story tab', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  api.getStory.mockResolvedValue({ episode: 1, data: 'missing', entries: [] });
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('tab', { name: 'Story' }));
  expect(screen.getByText(/Episode data isn.t available for this season yet/)).toBeInTheDocument();
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/components/WhosWho.test.jsx`
Expected: the new tests fail (no `tab` role found); the older ones still pass.

- [ ] **Step 3: Implement**

In `frontend/src/components/WhosWho.jsx`:

Replace `import { getWhosWho, setEpisode, setStatus } from '../api';` with

```jsx
import { getStory, getWhosWho, setEpisode, setStatus } from '../api';
```

Replace `import EpisodeBar from './EpisodeBar';` with

```jsx
import EpisodeBar from './EpisodeBar';
import StoryList from './StoryList';
```

Above `const NOTICES`, add:

```jsx
const TABS = [['cast', 'Cast'], ['story', 'Story']];
```

Replace

```jsx
  const [selected, setSelected] = useState(null);

  const close
```

with

```jsx
  const [selected, setSelected] = useState(null);
  const [story, setStory] = useState(null);
  const [tab, setTab] = useState('cast');

  const close
```

Replace

```jsx
  const load = useCallback(() => getWhosWho(season.number).then(setData), [season.number]);
```

with

```jsx
  const load = useCallback(
    () => Promise.all([getWhosWho(season.number), getStory(season.number)])
      .then(([who, tale]) => { setData(who); setStory(tale); }),
    [season.number],
  );
```

Replace

```jsx
  const index = selected ? faces.findIndex((p) => p.person_key === selected.key) : -1;
  const step = (delta) => {
    const next = faces[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  };
  const choose = (person, trigger) => setSelected({ key: person.person_key, trigger });
```

with

```jsx
  const storyCount = story?.entries?.length ?? 0;
  // A face tapped in the story opens its bio alone; one tapped in the cast steps through the cast.
  const fromStory = Boolean(selected?.person);
  const index = selected && !fromStory ? faces.findIndex((p) => p.person_key === selected.key) : -1;
  const sheetPerson = fromStory ? selected.person : faces[index];
  const step = (delta) => {
    const next = faces[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  };
  const choose = (person, trigger, source) =>
    setSelected({ key: person.person_key, trigger, person: source === 'story' ? person : null });
  const onTabKey = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const next = tab === 'cast' ? 'story' : 'cast';
    setTab(next);
    document.getElementById(`who-tab-${next}`)?.focus();
  };
```

Replace the block from `{data && <EpisodeBar ...` through the opening of the cast body:

```jsx
        {data && <EpisodeBar episode={data.episode} busy={busy || failed} onGo={go} />}
        {ready && (
          <p className="visually-hidden" role="status">
            Showing episode {data.episode}. {data.tribes.reduce((n, t) => n + t.members.length, 0)} players left, {data.out.length} out.
          </p>
        )}
        <div className="panel-body who-scroll">
          {!data && !failed && <p className="muted">Loading…</p>}
          {failed && (
            <p className="error">Could not load who’s who. <button className="chip" onClick={first}>Try again</button></p>
          )}
          {data && !ready && <p className="muted">{NOTICES[data.data]}</p>}
          {ready && (
            <div className="who-body">
```

with

```jsx
        {data && <EpisodeBar episode={data.episode} busy={busy || failed} onGo={go} />}
        {data && (
          <div className="who-tabs" role="tablist" aria-label="Who’s who view" onKeyDown={onTabKey}>
            {TABS.map(([id, label]) => (
              <button
                key={id}
                id={`who-tab-${id}`}
                role="tab"
                aria-selected={tab === id}
                aria-controls="who-panel"
                tabIndex={tab === id ? 0 : -1}
                className={tab === id ? 'who-tab on' : 'who-tab'}
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {ready && (
          <p className="visually-hidden" role="status">
            {tab === 'story'
              ? `Showing episode ${data.episode}. ${storyCount} ${storyCount === 1 ? 'episode' : 'episodes'} in the story.`
              : `Showing episode ${data.episode}. ${data.tribes.reduce((n, t) => n + t.members.length, 0)} players left, ${data.out.length} out.`}
          </p>
        )}
        <div
          className="panel-body who-scroll"
          {...(data ? { role: 'tabpanel', id: 'who-panel', 'aria-labelledby': `who-tab-${tab}` } : {})}
        >
          {!data && !failed && <p className="muted">Loading…</p>}
          {failed && (
            <p className="error">
              {tab === 'story' ? 'Could not load the story.' : 'Could not load who’s who.'}{' '}
              <button className="chip" onClick={first}>Try again</button>
            </p>
          )}
          {data && !ready && <p className="muted">{NOTICES[data.data]}</p>}
          {ready && tab === 'cast' && (
            <div className="who-body">
```

Replace the end of the body and the start of the footer:

```jsx
            </div>
          )}
        </div>
        <div className="panel-foot who-foot">
```

with

```jsx
            </div>
          )}
          {ready && tab === 'story' && (
            <StoryList
              entries={story?.entries ?? []}
              episode={data.episode}
              onSelect={(person, trigger) => choose(person, trigger, 'story')}
            />
          )}
        </div>
        <div className="panel-foot who-foot">
```

Replace the bio sheet block

```jsx
      {index >= 0 && createPortal(
        <BioSheet
          person={faces[index]}
          season={{ number: season.number, title: season.title }}
          returnFocusTo={selected.trigger}
          onClose={() => setSelected(null)}
          onPrev={index > 0 ? () => step(-1) : null}
          onNext={index < faces.length - 1 ? () => step(1) : null}
          prevName={faces[index - 1]?.name}
          nextName={faces[index + 1]?.name}
        />,
```

with

```jsx
      {sheetPerson && createPortal(
        <BioSheet
          person={sheetPerson}
          season={{ number: season.number, title: season.title }}
          returnFocusTo={selected.trigger}
          onClose={() => setSelected(null)}
          onPrev={!fromStory && index > 0 ? () => step(-1) : null}
          onNext={!fromStory && index < faces.length - 1 ? () => step(1) : null}
          prevName={fromStory ? undefined : faces[index - 1]?.name}
          nextName={fromStory ? undefined : faces[index + 1]?.name}
        />,
```

- [ ] **Step 4: Run the frontend suite and build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: all pass; the build finishes without errors. (Existing `NowWatching` tests mock `getWhosWho` only; the auto-mocked `getStory` returns `undefined`, which `Promise.all` accepts, and `story?.entries` guards it.)

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add frontend/src/components/WhosWho.jsx frontend/src/components/WhosWho.test.jsx
git commit -m "feat: Cast and Story tabs in who's who"
```

---

### Task 8: Styles

**Files:**
- Modify: `frontend/src/styles.css`

No test: styling is checked by the guideline review and the preview in Tasks 11 and 12.

- [ ] **Step 1: Append the styles**

Append to `frontend/src/styles.css`:

```css
.who-tabs { display:flex; gap:8px; margin:8px 14px 0; }
.who-tab { flex:1; min-height:44px; background:transparent; border:1px solid var(--reef-line); border-radius:999px; color:var(--foam); font:600 1rem/1 var(--body); touch-action:manipulation; }
.who-tab.on { background:var(--sand); border-color:var(--sand); color:var(--ink); font-weight:700; }
.story { display:flex; flex-direction:column; gap:14px; }
.story-episode h3 { margin:0 0 6px; font:700 1.3rem/1.2 var(--display); color:var(--sand); }
.story ul { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:8px; }
.story-person { display:flex; align-items:center; gap:10px; min-height:48px; width:100%; padding:0; background:none; border:0; color:var(--foam); text-align:left; touch-action:manipulation; -webkit-tap-highlight-color:transparent; }
.story-person img, .story-person .silhouette { display:block; width:36px; height:48px; flex:none; object-fit:cover; object-position:top; border-radius:6px; background-color:var(--reef-line); }
.story-note { display:flex; align-items:center; gap:8px; margin:0; color:var(--sand); font-weight:700; }
.story-note i, .story-tribe i { width:18px; height:5px; flex:none; border-radius:3px; box-shadow:0 0 0 1px rgba(232,243,239,.45); }
.story-swap ul { margin:6px 0 0 8px; }
.story-tribe { display:flex; align-items:center; gap:8px; color:var(--mist); font-size:.85rem; }
```

- [ ] **Step 2: Build and run the frontend suite**

Run: `cd frontend && npx vitest run && npm run build`
Expected: all pass; the build finishes.

- [ ] **Step 3: Commit (only when the user has said to commit)**

```bash
git add frontend/src/styles.css
git commit -m "style: who's who tabs and the story list"
```

---

### Task 9: End-to-end test

**Files:**
- Modify: `e2e/whos-who.spec.js`

- [ ] **Step 1: Add the test**

In `e2e/whos-who.spec.js`, insert before the final test (`who’s who is refused for a season that is not in progress`):

```js
test('who’s who: the story tab lists what happened in the finished episodes', async ({ page }) => {
  // Start from a known place whatever ran before: the end of episode 4.
  await page.request.put('/api/seasons/4/episode', { data: { episode: 5, confirm: true } });
  await page.goto('/');
  await page.getByRole('region', { name: 'Now watching' }).getByRole('button', { name: 'Coral Reach' }).click();
  await page.getByRole('button', { name: 'Who’s who' }).click();
  const dialog = page.getByRole('dialog', { name: 'Who’s who, Coral Reach' });
  await dialog.getByRole('tab', { name: 'Story' }).click();

  await expect(dialog.getByRole('heading', { name: 'Episode 4' })).toBeVisible();
  await expect(dialog.getByText('The merge: Rakau, 6 players')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ola Pym returned' })).toBeVisible();
  await expect(dialog.getByText('Tribes swapped')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Pru Quill voted out' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Mae Nox left the game (medical)' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ina Joss quit' })).toBeVisible();

  // A face opens the bio; Escape closes only the bio
  await dialog.getByRole('button', { name: 'Pru Quill voted out' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(dialog).toBeVisible();

  // Stepping back hides what has not happened yet
  await dialog.getByRole('button', { name: 'Previous episode' }).click();
  await expect(dialog.getByText('Episode 4', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Episode 4' })).toHaveCount(0);
  await expect(dialog.getByText('The merge: Rakau, 6 players')).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Pru Quill voted out' })).toBeVisible();
});
```

- [ ] **Step 2: Build and run the browser tests**

Run: `cd frontend && npm run build && cd .. && npx playwright test --trace off`
Expected: all pass (5). If the first spec's assertions about episode 4 or 5 fail because the demo changed, re-read the demo events in Task 5; the older spec only looks at tribes through episode 4 and the out list, which are unchanged except for the added Ola Pym.

- [ ] **Step 3: Commit (only when the user has said to commit)**

```bash
git add e2e/whos-who.spec.js
git commit -m "test: story tab end to end"
```

---

### Task 10: Docs

**Files:**
- Modify: `docs/superpowers/specs/2026-12-15-story-so-far-design.md`, `README.md`

- [ ] **Step 1: Bring the spec in line with the build**

In the spec, in the `## Entries` section, replace

```
Episode 0 tribe events (the starting tribes) are never entries. A person appears in an exit or return item as `person_key`, `name`, `image`; swap and merge members are the same shape.
```

with

```
Episode 0 tribe events (the starting tribes) are never entries. Only the first episode that has merged tribe events is the merge; a later merged move (for example a returning player joining the merged tribe) is an ordinary move. A player who returns on E is not also listed as a move or a swap member on E. A person is the same item the roster uses (without a tribe), so the bio sheet works unchanged.
```

In the `## Screen` section, replace `"Pru voted out", "Ina quit", "Mae left the game (medical)"` with `"Pru Quill voted out", "Ina Joss quit", "Mae Nox left the game (medical)"` and replace `"Ola returned", "Kit joined Tala"` with `"Ola Pym returned", "Kit Lowe joined Tala"`. After that sentence's list add: `Names are full names.`

- [ ] **Step 2: README**

In `README.md`, replace

```
It shows nothing from that episode or later, and the saved episode is shared by everyone using the app.
```

with

```
It shows nothing from that episode or later, and the saved episode is shared by everyone using the app. A **Story** tab lists what happened in each episode you have finished: who left and how, tribe swaps, the merge, and players coming back.
```

- [ ] **Step 2b: Check for private strings**

Scan the whole change, including the untracked plan and spec, for private strings: IP addresses, the app's internal hostname, the owner's surname and email. Use `git diff` plus `cat` of the untracked files piped to `grep -nE` with those patterns (kept in the session notes, never written into the repo). Expected: no matches.

- [ ] **Step 3: Commit (only when the user has said to commit)**

```bash
git add README.md docs
git commit -m "docs: story so far spec, plan and README line"
```

---

### Task 11: Review passes

**Files:** none changed unless a finding is real.

- [ ] **Step 1: Web interface guidelines**

Invoke the `web-design-guidelines` skill on `frontend/src/components/StoryList.jsx` and `frontend/src/components/WhosWho.jsx`, and check `frontend/src/styles.css` for the new rules. Fix real findings with a test first where behaviour changes.

- [ ] **Step 2: Modern web guidance for tabs**

Run: `npx -y modern-web-guidance@latest search "accessible tabs" --skill-version 2026_11_26-0b45137d` and retrieve the matching guide(s) with `npx -y modern-web-guidance@latest retrieve "<id>"`. Read the retrieved file in full. Check the tab markup (roles, `aria-selected`, roving `tabIndex`, arrow keys, `aria-controls`) against it. Keep the app's existing custom-dialog pattern, as in build 1.

- [ ] **Step 3: Security review**

The security-guidance hook has watched every Edit and Write. Confirm no warning was ignored, and that the only f-string SQL is `PRAGMA table_info({table})` and `ALTER TABLE ...` in `db.init`, which use constants from `NEW_COLUMNS`.

- [ ] **Step 4: Code review**

Run `/code-review medium`. Fix every real finding test-first, then call ReportFindings again with an `outcome` on each, as the review instructions require.

- [ ] **Step 5: Run everything**

Run: `.venv/bin/python -m pytest -q && (cd frontend && npx vitest run && npm run build) && npx playwright test --trace off`
Expected: all pass.

---

### Task 12: Preview, then stop for approval

- [ ] **Step 1: Preview on invented data**

```bash
cd /home/wheat/survivor-tracker/frontend && npm run build && cd ..
S=/tmp/claude-1000/-home-wheat-ObsidianVault/a3944bf0-94f6-5adc-a3ac-55677ad92841/scratchpad
rm -rf $S/story-preview && systemd-run --user --quiet --unit=survivor-story-preview --working-directory=/home/wheat/survivor-tracker .venv/bin/python scripts/e2e_server.py $S/story-preview 8212
```

(`--working-directory` is needed or the unit cannot find the script.) With Playwright (`NODE_PATH=/home/wheat/survivor-tracker/node_modules`, iPhone 13, `deviceScaleFactor: 2`), open `http://localhost:8212`, skip Coral Reach to episode 5, open the Story tab and take screenshots of the Story tab and of a bio opened from it. Wait about 600 ms after opening the dialog so the slide-in animation has finished. Look at them, then stop the unit: `systemctl --user stop survivor-story-preview`.

- [ ] **Step 2: Ask the user to approve the deploy**

Tell the user: the first Refresh after the deploy fills `how` and `merged` for every season (the same download as before, about 8 MB); until then the Story tab works but shows plain "left" lines and no merge. Do not run `./deploy.sh` without an explicit yes.

- [ ] **Step 3: After a yes**

```bash
./deploy.sh
```

Ask the user to press **Refresh data**, open Who's who on a season they are watching, open the Story tab, and say whether the list matches what they have seen (who left and how, swaps, the merge). When they confirm: update `wiki/software-dev/survivor-tracker.md` (a Story tab section) and the project memory, and append to `wiki/log.md`.

- [ ] **Step 4: Finish the branch**

Use `superpowers:finishing-a-development-branch`. Ask before committing, merging or pushing; the repo is public.
