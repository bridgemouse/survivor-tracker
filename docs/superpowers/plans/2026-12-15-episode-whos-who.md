# Episode tracking and who's who Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pick the episode you are about to watch in an in-progress season and see a spoiler-safe who's who (faces by current tribe, people who are out greyed), fed by survivoR data fetched on Refresh.

**Architecture:** Two event tables (`roster_events`, `tribe_events`) plus a per-season saved position. `episodes.py` fetches survivoR JSON during Refresh and writes events. `spoiler.py` is the only module that reads them: it replays events with `episode < position` into a roster, and gates the position changes. A new full-height dialog in the React app shows the roster.

**Tech Stack:** FastAPI, SQLite, httpx, pytest; React 18, Vite, vitest, Testing Library; Playwright e2e.

Spec: `docs/superpowers/specs/2026-12-15-episode-whos-who-design.md`. Read it first.

## Ground rules

- Work in `/home/wheat/survivor-tracker`. The repo is **public**: no real cast names, results, IPs or personal details in any file, test or commit message. All fixtures are invented.
- Never open or print real survivoR result rows for seasons that are not marked watched. Tests use the invented fixtures below.
- Edit app code with the Edit and Write tools, not shell scripts (the security plugin only checks those).
- Keep the repo-local git identity. Commit only when the user says so. Never push unless the user asks. Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` and never name a model otherwise.
- Test commands (run from `/home/wheat/survivor-tracker`):
  - Backend: `.venv/bin/python -m pytest -q` (baseline: 190 passed)
  - Frontend: `cd frontend && npx vitest run`
  - End to end: `npx playwright test --trace off`
- Do not deploy. Deploying needs the user's explicit OK (Task 15).

## File structure

| File | Responsibility |
|---|---|
| `survivor_tracker/db.py` (modify) | New tables; `set_status` starts or clears the saved position |
| `survivor_tracker/episodes.py` (create) | Fetch survivoR files, match names, write events. Writes only |
| `survivor_tracker/spoiler.py` (modify) | `whos_who`, `set_episode`, `EpisodeError`. Only reader of the event tables |
| `survivor_tracker/api.py` (modify) | `GET .../whos-who`, `PUT .../episode` |
| `survivor_tracker/scrape.py` (modify) | `import_episode_data` second refresh step |
| `survivor_tracker/refresh.py` (modify) | `describe_error(exc, source)` |
| `scripts/make_demo_db.py` (modify) | Invented in-progress season with episode events |
| `tests/episode_helpers.py` (create) | `make_season` shared by tests |
| `tests/test_episode_schema.py`, `test_whos_who.py`, `test_whos_who_api.py`, `test_episodes_import.py`, `test_episode_boundary.py` (create) | Backend tests |
| `frontend/src/api.js` (modify) | `getWhosWho`, `setEpisode` |
| `frontend/src/useWakeLock.js` (create) | Keep the screen on while mounted |
| `frontend/src/components/EpisodeBar.jsx` (create) | Arrows, label, episode list, skip ahead with confirm |
| `frontend/src/components/WhosWho.jsx` (create) | The dialog |
| `frontend/src/components/NowWatching.jsx`, `App.jsx`, `RefreshPanel.jsx`, `styles.css` (modify) | Entry button, wiring, summary text, styles |
| `e2e/whos-who.spec.js` (create) | Browser test |
| `README.md`, `THIRD_PARTY.md`, spec (modify) | Docs |

---

### Task 1: Schema and saved position

**Files:**
- Modify: `survivor_tracker/db.py` (SCHEMA end, `set_status`)
- Create: `tests/test_episode_schema.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_episode_schema.py`:

```python
from survivor_tracker import db

NEW_TABLES = {"episodes", "roster_events", "tribe_events", "episode_position", "episode_data_status"}


def season(conn, number=1):
    conn.execute("INSERT INTO seasons (number, title) VALUES (?, 'One')", (number,))
    db.ensure_watch_status(conn, number)


def position(conn):
    row = conn.execute("SELECT episode FROM episode_position WHERE season_number = 1").fetchone()
    return row["episode"] if row else None


def test_new_tables_exist(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert NEW_TABLES <= names


def test_marking_in_progress_starts_at_episode_one(conn):
    season(conn)
    db.set_status(conn, 1, "in_progress")
    assert position(conn) == 1


def test_marking_in_progress_again_keeps_the_position(conn):
    season(conn)
    db.set_status(conn, 1, "in_progress")
    conn.execute("UPDATE episode_position SET episode = 4 WHERE season_number = 1")
    db.set_status(conn, 1, "in_progress")
    assert position(conn) == 4


def test_leaving_in_progress_clears_the_position(conn):
    season(conn)
    for status in ("unwatched", "watched"):
        db.set_status(conn, 1, "in_progress")
        db.set_status(conn, 1, status)
        assert position(conn) is None
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_episode_schema.py -q`
Expected: 4 failures (`no such table: episode_position`, and the table-name assertion).

- [ ] **Step 3: Add the tables**

In `survivor_tracker/db.py`, replace

```python
CREATE TABLE IF NOT EXISTS bio_cache (
  person_id INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
  fetched_at TEXT NOT NULL,
  wikitext TEXT NOT NULL
);
"""
```

with

```python
CREATE TABLE IF NOT EXISTS bio_cache (
  person_id INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
  fetched_at TEXT NOT NULL,
  wikitext TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS episodes (
  season_number INTEGER NOT NULL REFERENCES seasons(number) ON DELETE CASCADE,
  number INTEGER NOT NULL,
  PRIMARY KEY (season_number, number)
);
CREATE TABLE IF NOT EXISTS roster_events (
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('out','back')),
  PRIMARY KEY (appearance_id, episode, kind)
);
CREATE TABLE IF NOT EXISTS tribe_events (
  appearance_id INTEGER NOT NULL REFERENCES appearances(id) ON DELETE CASCADE,
  episode INTEGER NOT NULL,
  tribe_key TEXT NOT NULL,
  PRIMARY KEY (appearance_id, episode)
);
CREATE TABLE IF NOT EXISTS episode_position (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  episode INTEGER NOT NULL CHECK (episode >= 1),
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS episode_data_status (
  season_number INTEGER PRIMARY KEY REFERENCES seasons(number) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('ready','incomplete'))
);
"""
```

- [ ] **Step 4: Start and clear the position in `set_status`**

In `survivor_tracker/db.py`, replace

```python
    conn.execute(
        "UPDATE watch_status SET status=?, updated_at=? WHERE season_number=?",
        (status, now_iso(), season_number),
    )
    conn.commit()
```

with

```python
    conn.execute(
        "UPDATE watch_status SET status=?, updated_at=? WHERE season_number=?",
        (status, now_iso(), season_number),
    )
    if status == "in_progress":
        conn.execute(
            "INSERT OR IGNORE INTO episode_position (season_number, episode, updated_at) VALUES (?, 1, ?)",
            (season_number, now_iso()),
        )
    else:
        conn.execute("DELETE FROM episode_position WHERE season_number = ?", (season_number,))
    conn.commit()
```

- [ ] **Step 5: Run the tests and the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: 194 passed.

- [ ] **Step 6: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/db.py tests/test_episode_schema.py
git commit -m "feat: episode event tables and a saved episode position"
```

---

### Task 2: The roster at an episode, and the position rules

**Files:**
- Create: `tests/episode_helpers.py`, `tests/test_whos_who.py`
- Modify: `survivor_tracker/spoiler.py`

- [ ] **Step 1: Create the shared test helper**

Create `tests/episode_helpers.py`:

```python
"""An invented in-progress season with episode events, for the who's who tests.

Six episodes. Tribes: Tala (a) and Moku (b).
  Ann, Ben start on Tala; Cy, Dee, Eli start on Moku.
  Ben leaves in episode 2. Cy leaves in episode 3 and is back in episode 5.
  Eli changes to Tala in episode 4.
"""
from survivor_tracker import db

TRIBES = {"a": ("Tala", "#e07b39", "#ffffff"), "b": ("Moku", "#4ec0ce", "#10242a")}
CAST = [("Ann Alpha", "a"), ("Ben Beta", "a"), ("Cy Gamma", "b"), ("Dee Delta", "b"), ("Eli Eps", "b")]
EPISODES = 6
ROSTER = [("Ben Beta", 2, "out"), ("Cy Gamma", 3, "out"), ("Cy Gamma", 5, "back")]
TRIBE_CHANGES = [("Eli Eps", 4, "a")]


def make_season(conn, number=1, status="in_progress", data="ready", events=True):
    conn.execute("INSERT INTO seasons (number, title) VALUES (?, 'Coral')", (number,))
    db.ensure_watch_status(conn, number)
    for key, (name, color, text) in TRIBES.items():
        conn.execute("INSERT INTO tribes VALUES (?, ?, ?, ?, ?)", (number, key, name, color, text))
    ids = {}
    for name, start in CAST:
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        person = conn.execute("SELECT id FROM people WHERE wiki_title = ?", (name,)).fetchone()["id"]
        cur = conn.execute(
            "INSERT INTO appearances (season_number, person_id, age) VALUES (?, ?, 30)", (number, person))
        ids[name] = cur.lastrowid
        conn.execute("INSERT INTO starting_tribes VALUES (?, ?)", (cur.lastrowid, start))
    for episode in range(1, EPISODES + 1):
        conn.execute("INSERT INTO episodes VALUES (?, ?)", (number, episode))
    if events:
        for name, episode, kind in ROSTER:
            conn.execute("INSERT INTO roster_events VALUES (?, ?, ?)", (ids[name], episode, kind))
        for name, episode, key in TRIBE_CHANGES:
            conn.execute("INSERT INTO tribe_events VALUES (?, ?, ?)", (ids[name], episode, key))
    if data:
        conn.execute("INSERT INTO episode_data_status VALUES (?, ?)", (number, data))
    db.set_status(conn, number, status)
    conn.commit()
    return ids


def at(conn, episode, number=1):
    conn.execute(
        "INSERT INTO episode_position (season_number, episode, updated_at) VALUES (?, ?, 'now') "
        "ON CONFLICT(season_number) DO UPDATE SET episode = excluded.episode", (number, episode))
    conn.commit()
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_whos_who.py`:

```python
import json

import pytest
from episode_helpers import at, make_season

from survivor_tracker import db, spoiler

FORBIDDEN = ("finish_position", "is_winner", "placement", "winner")


def roster(conn):
    data = spoiler.whos_who(conn, 1)
    tribes = {t["name"]: [m["name"] for m in t["members"]] for t in data["tribes"]}
    out = {m["name"]: m["left_episode"] for m in data["out"]}
    return tribes, out


@pytest.fixture
def season(conn):
    make_season(conn)
    return conn


def test_everyone_is_in_their_starting_tribe_at_episode_one(season):
    at(season, 1)
    tribes, out = roster(season)
    assert tribes == {"Moku": ["Cy Gamma", "Dee Delta", "Eli Eps"], "Tala": ["Ann Alpha", "Ben Beta"]}
    assert out == {}


def test_someone_who_leaves_stays_until_the_episode_after(season):
    at(season, 2)
    assert "Ben Beta" in roster(season)[0]["Tala"]
    at(season, 3)
    tribes, out = roster(season)
    assert "Ben Beta" not in tribes["Tala"]
    assert out == {"Ben Beta": 2}


def test_a_returnee_is_out_until_the_episode_after_they_return(season):
    at(season, 4)
    assert roster(season)[1] == {"Ben Beta": 2, "Cy Gamma": 3}
    at(season, 5)
    assert roster(season)[1] == {"Ben Beta": 2, "Cy Gamma": 3}
    at(season, 6)
    tribes, out = roster(season)
    assert out == {"Ben Beta": 2}
    assert "Cy Gamma" in tribes["Moku"]


def test_a_tribe_change_shows_from_the_episode_after(season):
    at(season, 4)
    assert "Eli Eps" in roster(season)[0]["Moku"]
    at(season, 5)
    assert "Eli Eps" in roster(season)[0]["Tala"]


def test_out_list_is_in_order_of_leaving(season):
    at(season, 5)
    data = spoiler.whos_who(season, 1)
    assert [m["name"] for m in data["out"]] == ["Ben Beta", "Cy Gamma"]


def test_no_episode_at_or_after_the_position_shows(season):
    expected_out = {1: set(), 2: set(), 3: {"Ben Beta"}, 4: {"Ben Beta", "Cy Gamma"},
                    5: {"Ben Beta", "Cy Gamma"}, 6: {"Ben Beta"}}
    for episode, names in expected_out.items():
        at(season, episode)
        assert set(roster(season)[1]) == names, episode


def test_payload_has_no_outcome_fields(season):
    at(season, 3)
    blob = json.dumps(spoiler.whos_who(season, 1)).lower()
    assert not any(word in blob for word in FORBIDDEN)


def test_member_shape_matches_the_cast(season):
    member = spoiler.whos_who(season, 1)["tribes"][0]["members"][0]
    assert {"person_key", "name", "age", "image", "tribe", "other_watched_seasons"} <= set(member)


def test_a_season_that_is_not_in_progress_is_refused(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.whos_who(conn, 1)
    assert err.value.code == "not_in_progress"


def test_a_watched_season_is_refused(conn):
    make_season(conn, status="watched")
    with pytest.raises(spoiler.EpisodeError):
        spoiler.whos_who(conn, 1)


def test_unknown_season_is_none(conn):
    assert spoiler.whos_who(conn, 9) is None


def test_missing_data_gives_an_empty_roster(conn):
    make_season(conn, data=None, events=False)
    assert spoiler.whos_who(conn, 1) == {"episode": 1, "data": "missing", "tribes": [], "out": []}


def test_incomplete_data_gives_an_empty_roster(conn):
    make_season(conn, data="incomplete")
    data = spoiler.whos_who(conn, 1)
    assert data["data"] == "incomplete" and data["tribes"] == [] and data["out"] == []


def test_no_saved_position_means_episode_one(conn):
    make_season(conn)
    conn.execute("DELETE FROM episode_position")
    conn.commit()
    assert spoiler.whos_who(conn, 1)["episode"] == 1


def stored(conn):
    return conn.execute("SELECT episode FROM episode_position WHERE season_number = 1").fetchone()["episode"]


def test_forward_one_is_free(season):
    assert spoiler.set_episode(season, 1, 2) == {"episode": 2, "season_complete": False}
    assert stored(season) == 2


def test_back_any_distance_is_free(season):
    at(season, 5)
    assert spoiler.set_episode(season, 1, 1)["episode"] == 1


def test_skipping_ahead_needs_confirmation(season):
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(season, 1, 4)
    assert err.value.code == "confirm_required"
    assert stored(season) == 1
    assert spoiler.set_episode(season, 1, 4, confirm=True)["episode"] == 4


def test_an_episode_that_does_not_exist_is_refused(season):
    for bad in (0, -1, 8):
        with pytest.raises(spoiler.EpisodeError) as err:
            spoiler.set_episode(season, 1, bad, confirm=True)
        assert err.value.code == "no_such_episode"


def test_finishing_the_last_episode_completes_the_season_and_stays_on_it(season):
    at(season, 6)
    assert spoiler.set_episode(season, 1, 7) == {"episode": 6, "season_complete": True}
    assert stored(season) == 6


def test_skipping_to_the_end_needs_confirmation_and_lands_on_the_last_episode(season):
    with pytest.raises(spoiler.EpisodeError):
        spoiler.set_episode(season, 1, 7)
    assert spoiler.set_episode(season, 1, 7, confirm=True) == {"episode": 6, "season_complete": True}
    assert stored(season) == 6


def test_set_episode_refuses_a_season_that_is_not_in_progress(conn):
    make_season(conn, status="unwatched")
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(conn, 1, 2)
    assert err.value.code == "not_in_progress"


def test_set_episode_refuses_without_episode_data(conn):
    make_season(conn, data=None, events=False)
    conn.execute("DELETE FROM episodes")
    conn.commit()
    with pytest.raises(spoiler.EpisodeError) as err:
        spoiler.set_episode(conn, 1, 2)
    assert err.value.code == "no_episode_data"


def test_set_episode_unknown_season_is_none(conn):
    assert spoiler.set_episode(conn, 9, 2) is None
```

- [ ] **Step 3: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_whos_who.py -q`
Expected: every test fails with `AttributeError: module 'survivor_tracker.spoiler' has no attribute 'whos_who'` (or `EpisodeError`).

- [ ] **Step 4: Implement**

In `survivor_tracker/spoiler.py`, change the imports block

```python
import json

from . import bio as bio_parse
from . import parse
```

to

```python
import json

from . import bio as bio_parse
from . import db, parse
```

and append at the end of the file:

```python


class EpisodeError(Exception):
    """A refused episode request. `code` is not_in_progress, no_episode_data, confirm_required or no_such_episode."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _in_progress(conn, number):
    season = season_summary(conn, number)
    if season is None:
        return None
    if season["status"] != "in_progress":
        raise EpisodeError("not_in_progress")
    return season


def _position(conn, number):
    row = conn.execute("SELECT episode FROM episode_position WHERE season_number = ?", (number,)).fetchone()
    return row["episode"] if row else 1


def _data_state(conn, number):
    row = conn.execute("SELECT state FROM episode_data_status WHERE season_number = ?", (number,)).fetchone()
    return row["state"] if row else None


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
    episode = _position(conn, number)
    state = _data_state(conn, number)
    if state != "ready":
        return {"episode": episode, "data": state or "missing", "tribes": [], "out": []}
    return {"episode": episode, "data": "ready", **_roster_at(conn, number, episode)}


def set_episode(conn, number, episode, confirm=False):
    """Move the saved episode. The episode after the last means the season is finished."""
    if _in_progress(conn, number) is None:
        return None
    last = conn.execute(
        "SELECT MAX(number) AS last FROM episodes WHERE season_number = ?", (number,)).fetchone()["last"]
    if _data_state(conn, number) != "ready" or last is None:
        raise EpisodeError("no_episode_data")
    if episode < 1 or episode > last + 1:
        raise EpisodeError("no_such_episode")
    if episode > _position(conn, number) + 1 and not confirm:
        raise EpisodeError("confirm_required")
    stored = min(episode, last)
    conn.execute(
        "INSERT INTO episode_position (season_number, episode, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(season_number) DO UPDATE SET episode = excluded.episode, updated_at = excluded.updated_at",
        (number, stored, db.now_iso()),
    )
    conn.commit()
    return {"episode": stored, "season_complete": episode == last + 1}
```

- [ ] **Step 5: Run the tests and the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass (about 215).

- [ ] **Step 6: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/spoiler.py tests/episode_helpers.py tests/test_whos_who.py
git commit -m "feat: spoiler-gated roster at an episode and position rules"
```

---

### Task 3: API endpoints

**Files:**
- Modify: `survivor_tracker/api.py`
- Create: `tests/test_whos_who_api.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_whos_who_api.py`:

```python
import pytest
from episode_helpers import at, make_season
from fastapi.testclient import TestClient

from survivor_tracker import api, db


@pytest.fixture
def client(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    make_season(conn)
    conn.close()
    return TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}))


def test_get_whos_who_at_the_start(client):
    body = client.get("/api/seasons/1/whos-who").json()
    assert body["episode"] == 1 and body["data"] == "ready"
    assert [t["name"] for t in body["tribes"]] == ["Moku", "Tala"]
    assert body["out"] == []


def test_finishing_an_episode_moves_the_roster(client):
    assert client.put("/api/seasons/1/episode", json={"episode": 2}).json() == {"episode": 2, "season_complete": False}
    client.put("/api/seasons/1/episode", json={"episode": 3})
    body = client.get("/api/seasons/1/whos-who").json()
    assert body["episode"] == 3
    assert [m["name"] for m in body["out"]] == ["Ben Beta"]


def test_skipping_ahead_needs_confirm(client):
    r = client.put("/api/seasons/1/episode", json={"episode": 5})
    assert r.status_code == 409 and r.json()["detail"] == "confirm_required"
    r = client.put("/api/seasons/1/episode", json={"episode": 5, "confirm": True})
    assert r.status_code == 200 and r.json()["episode"] == 5


def test_an_episode_that_does_not_exist_is_422(client):
    r = client.put("/api/seasons/1/episode", json={"episode": 99, "confirm": True})
    assert r.status_code == 422 and r.json()["detail"] == "no_such_episode"


def test_the_last_episode_completes_the_season(client):
    client.put("/api/seasons/1/episode", json={"episode": 6, "confirm": True})
    r = client.put("/api/seasons/1/episode", json={"episode": 7})
    assert r.json() == {"episode": 6, "season_complete": True}


def test_unknown_season_is_404(client):
    assert client.get("/api/seasons/9/whos-who").status_code == 404
    assert client.put("/api/seasons/9/episode", json={"episode": 2}).status_code == 404


def test_a_season_not_in_progress_is_409(client):
    client.put("/api/seasons/1/status", json={"status": "unwatched"})
    r = client.get("/api/seasons/1/whos-who")
    assert r.status_code == 409 and r.json()["detail"] == "not_in_progress"
    assert client.put("/api/seasons/1/episode", json={"episode": 2}).status_code == 409


def test_responses_are_not_cached(client):
    assert client.get("/api/seasons/1/whos-who").headers["cache-control"] == "no-store"
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_whos_who_api.py -q`
Expected: failures with 404 or 405 responses for the new routes.

- [ ] **Step 3: Implement**

In `survivor_tracker/api.py`, after the `StatusBody` class add:

```python
class EpisodeBody(BaseModel):
    episode: int
    confirm: bool = False


def episode_refusal(exc):
    return HTTPException(422 if exc.code == "no_such_episode" else 409, exc.code)
```

and after the `put_status` route (before `@app.get("/api/roads")`) add:

```python
    @app.get("/api/seasons/{number}/whos-who")
    def get_whos_who(number: int, conn=Depends(get_conn)):
        try:
            data = spoiler.whos_who(conn, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.put("/api/seasons/{number}/episode")
    def put_episode(number: int, body: EpisodeBody, conn=Depends(get_conn)):
        try:
            result = spoiler.set_episode(conn, number, body.episode, body.confirm)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if result is None:
            raise HTTPException(404, "season not found")
        return result
```

- [ ] **Step 4: Run the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/api.py tests/test_whos_who_api.py
git commit -m "feat: who's who and episode endpoints"
```

---

### Task 4: The survivoR importer

**Files:**
- Create: `survivor_tracker/episodes.py`, `tests/test_episodes_import.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_episodes_import.py`. The data below is invented and shaped like survivoR's JSON.

```python
import pytest
from episode_helpers import at

from survivor_tracker import db, episodes, spoiler


def cast(cid, short, full, age):
    return {"castaway_id": cid, "castaway": short, "full_name": full, "age": age, "season": 1, "version": "US"}


def boot(cid, episode, status):
    return {"castaway_id": cid, "episode": episode, "game_status": status, "season": 1, "version": "US"}


def tribe(cid, day, episode, name, status):
    return {"castaway_id": cid, "day": day, "episode": episode, "tribe": name, "tribe_status": status,
            "season": 1, "version": "US"}


DATA = {
    "castaways": [
        cast("C1", "Ann", "Ann Alpha", 30), cast("C2", "Ben", "Benjamin Beta", 31),
        cast("C3", "Cy", "Cy Gamma", 32), cast("C4", "Dee", "Dee Delta", 33),
    ],
    "episodes": [{"season": 1, "episode": e, "version": "US"} for e in (1, 2, 3, 4)],
    "boot_mapping": (
        [boot("C1", e, "In the game") for e in (1, 2, 3, 4)]
        + [boot("C2", e, "In the game") for e in (1, 2)]
        + [boot("C3", 1, "In the game"), boot("C3", 2, "In the game"),
           boot("C3", 3, "Redemption Island"), boot("C3", 4, "Returned")]
        + [boot("C4", 1, "Never started")]
    ),
    "tribe_mapping": [
        tribe("C1", 1, 1, "Tala", "Original"), tribe("C1", 12, 3, "Rakau", "Merged"),
        tribe("C2", 1, 1, "Moku", "Original"), tribe("C2", 4, 2, "Moku", "Original"),
        tribe("C3", 1, 1, "Moku", "Original"), tribe("C3", 8, 3, "No Tribe", "Redemption Island"),
        tribe("C4", 1, 1, "None", "None"),
    ],
}


@pytest.fixture
def seeded(conn):
    conn.execute("INSERT INTO seasons (number, title) VALUES (1, 'Coral')")
    db.ensure_watch_status(conn, 1)
    conn.execute("INSERT INTO tribes VALUES (1, 'a', 'Tala', '#e07b39', '#ffffff')")
    conn.execute("INSERT INTO tribes VALUES (1, 'b', 'Moku', '#4ec0ce', '#10242a')")
    ids = {}
    for name, age in (("Ann Alpha", 30), ("Ben Beta", 31), ("Cy Gamma", 32), ("Dee Delta", 33)):
        conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        pid = conn.execute("SELECT id FROM people WHERE name = ?", (name,)).fetchone()["id"]
        ids[name] = conn.execute(
            "INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, ?)", (pid, age)).lastrowid
    conn.commit()
    return conn, ids


def events(conn, table, appearance_id):
    return [tuple(r) for r in conn.execute(
        f"SELECT episode, {'kind' if table == 'roster_events' else 'tribe_key'} FROM {table} "
        "WHERE appearance_id = ? ORDER BY episode", (appearance_id,))]


def test_names_match_even_when_survivor_uses_a_longer_first_name(seeded):
    conn, ids = seeded
    apps = [{"id": i, "name": n, "age": 30} for n, i in ids.items()]
    matched, unmatched = episodes.match_cast(apps, DATA["castaways"])
    assert unmatched == 0
    assert matched[ids["Ben Beta"]] == "C2"


def test_two_people_with_the_same_name_are_told_apart_by_age():
    people = [cast("X1", "Sam", "Sam Roe", 25), cast("X2", "Sam", "Sam Roe", 41)]
    matched, unmatched = episodes.match_cast([{"id": 7, "name": "Sam Roe", "age": 41}], people)
    assert matched == {7: "X2"} and unmatched == 0


def test_someone_with_no_survivor_row_is_unmatched(seeded):
    conn, ids = seeded
    matched, unmatched = episodes.match_cast([{"id": 1, "name": "Zed Zeta", "age": 20}], DATA["castaways"])
    assert matched == {} and unmatched == 1


def test_exits_and_returns_from_the_games_in_the_game_episodes(seeded):
    conn, ids = seeded
    assert episodes.import_season(conn, 1, DATA) == "ready"
    assert events(conn, "roster_events", ids["Ann Alpha"]) == []  # still playing in the last aired episode
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]
    assert events(conn, "roster_events", ids["Cy Gamma"]) == [(2, "out"), (4, "back")]
    assert events(conn, "roster_events", ids["Dee Delta"]) == [(1, "out")]  # never started


def test_roster_events_pure_function():
    assert episodes.roster_events([1, 2, 3], last_aired=3) == []
    assert episodes.roster_events([1, 2], last_aired=3) == [(2, "out")]
    assert episodes.roster_events([1, 2, 5, 6], last_aired=6) == [(2, "out"), (5, "back")]
    assert episodes.roster_events([1, 2, 5, 6], last_aired=8) == [(2, "out"), (5, "back"), (6, "out")]
    assert episodes.roster_events([], last_aired=3) == [(1, "out")]


def test_tribe_changes_are_recorded_on_the_first_episode_of_the_new_tribe(seeded):
    conn, ids = seeded
    episodes.import_season(conn, 1, DATA)
    assert events(conn, "tribe_events", ids["Ann Alpha"]) == [(0, "a"), (3, "sv-rakau")]
    assert events(conn, "tribe_events", ids["Ben Beta"]) == [(0, "b")]  # same tribe again is not a change
    assert events(conn, "tribe_events", ids["Cy Gamma"]) == [(0, "b")]  # Redemption Island is not a tribe
    assert events(conn, "tribe_events", ids["Dee Delta"]) == []


def test_a_tribe_the_wiki_scrape_lacked_is_added_with_a_palette_colour(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, DATA)
    row = conn.execute("SELECT name, color FROM tribes WHERE season_number = 1 AND key = 'sv-rakau'").fetchone()
    assert row["name"] == "Rakau" and row["color"] == episodes.NEW_TRIBE_COLORS[0]


def test_importing_twice_gives_the_same_rows(seeded):
    conn, _ = seeded
    episodes.import_season(conn, 1, DATA)
    first = [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")]
    first_tribes = [tuple(r) for r in conn.execute("SELECT * FROM tribes ORDER BY 1, 2")]
    episodes.import_season(conn, 1, DATA)
    assert [tuple(r) for r in conn.execute("SELECT * FROM roster_events ORDER BY 1, 2, 3")] == first
    assert [tuple(r) for r in conn.execute("SELECT * FROM tribes ORDER BY 1, 2")] == first_tribes
    assert conn.execute("SELECT COUNT(*) c FROM episodes").fetchone()["c"] == 4


def test_a_season_survivor_does_not_have_is_left_alone(seeded):
    conn, _ = seeded
    assert episodes.import_season(conn, 1, {**DATA, "episodes": []}) is None
    assert conn.execute("SELECT COUNT(*) c FROM episode_data_status").fetchone()["c"] == 0


def test_an_unmatched_player_makes_the_season_incomplete(seeded):
    conn, _ = seeded
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Zed Zeta', 'Zed Zeta')")
    pid = conn.execute("SELECT id FROM people WHERE name = 'Zed Zeta'").fetchone()["id"]
    conn.execute("INSERT INTO appearances (season_number, person_id, age) VALUES (1, ?, 20)", (pid,))
    conn.commit()
    assert episodes.import_season(conn, 1, DATA) == "incomplete"
    assert conn.execute("SELECT state FROM episode_data_status").fetchone()["state"] == "incomplete"


def test_import_all_counts_seasons_by_state(seeded):
    conn, _ = seeded
    assert episodes.import_all(conn, DATA) == {"ready": 1, "incomplete": 0}


def test_imported_events_drive_the_roster(seeded):
    conn, ids = seeded
    episodes.import_all(conn, DATA)
    db.set_status(conn, 1, "in_progress")
    at(conn, 3)
    data = spoiler.whos_who(conn, 1)
    assert [m["name"] for m in data["out"]] == ["Dee Delta", "Ben Beta", "Cy Gamma"]
    assert {t["name"]: [m["name"] for m in t["members"]] for t in data["tribes"]} == {"Tala": ["Ann Alpha"]}
    at(conn, 4)
    data = spoiler.whos_who(conn, 1)
    assert [m["name"] for m in data["out"]] == ["Dee Delta", "Ben Beta", "Cy Gamma"]
    assert [t["name"] for t in data["tribes"]] == ["Rakau"]
```

(Ann's move to the merge tribe happened in episode 3, so it shows from episode 4. Cy returns in episode 4, so Cy is still out at episode 4. Dee never started, so is out after episode 1.)

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_episodes_import.py -q`
Expected: collection error or failures: `module 'survivor_tracker' has no attribute 'episodes'`.

- [ ] **Step 3: Implement**

Create `survivor_tracker/episodes.py`:

```python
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


def match_cast(appearances, castaways):
    """Pair each appearance ({id, name, age}) with a castaway. Returns ({appearance id: castaway id}, unmatched count)."""
    people = {r["castaway_id"]: r for r in castaways if _words(r.get("full_name"))}
    taken, matched = set(), {}
    for a in appearances:
        if not _words(a["name"]):
            continue
        for hits in _tiers(a["name"], people):
            hits = [cid for cid in hits if cid not in taken]
            if len(hits) > 1 and a.get("age") is not None:
                same_age = [cid for cid in hits if people[cid].get("age") == a["age"]]
                if len(same_age) == 1:
                    hits = same_age
            if len(hits) == 1:
                matched[a["id"]] = hits[0]
                taken.add(hits[0])
                break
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
    for appearance_id, cid in matched.items():
        for episode, kind in roster_events(sorted(in_game.get(cid, ())), last_aired):
            conn.execute("INSERT OR REPLACE INTO roster_events VALUES (?, ?, ?)", (appearance_id, episode, kind))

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
            conn.execute("INSERT OR REPLACE INTO tribe_events VALUES (?, ?, ?)",
                         (appearance_id, 0 if first else int(r["episode"]), key))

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
```

- [ ] **Step 4: Run the tests and the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass. If `test_imported_events_drive_the_roster` fails on the tribe list at episode 3 or 4, re-read the comment under that test and check the events in `test_tribe_changes_are_recorded_on_the_first_episode_of_the_new_tribe` before changing code.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/episodes.py tests/test_episodes_import.py
git commit -m "feat: import episode events from survivoR"
```

---

### Task 5: Run the import on Refresh

**Files:**
- Modify: `survivor_tracker/refresh.py`, `survivor_tracker/scrape.py`
- Modify: `tests/test_episodes_import.py` (append), `tests/test_refresh.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_refresh.py`:

```python
def test_describe_error_names_the_source():
    from survivor_tracker.refresh import describe_error
    request = httpx.Request("GET", "https://example.test/x.json")
    assert describe_error(httpx.ConnectError("boom", request=request), "episode data") == \
        "network error contacting episode data"
    response = httpx.Response(503, request=request)
    status = httpx.HTTPStatusError("bad", request=request, response=response)
    assert describe_error(status, "episode data") == "episode data returned HTTP 503"
    assert describe_error(httpx.ConnectError("boom", request=request)) == "network error contacting wiki"
```

Append to `tests/test_episodes_import.py`:

```python
def test_the_refresh_step_reports_counts(seeded):
    from survivor_tracker import scrape
    conn, _ = seeded
    assert scrape.import_episode_data(conn, fetch=lambda: DATA) == {"ready": 1, "incomplete": 0}


def test_a_failed_download_is_reported_without_raising_and_keeps_earlier_data(seeded):
    import httpx
    from survivor_tracker import scrape
    conn, ids = seeded
    episodes.import_all(conn, DATA)

    def broken():
        raise httpx.ConnectError("boom", request=httpx.Request("GET", "https://example.test/x.json"))

    result = scrape.import_episode_data(conn, fetch=broken)
    assert result == {"error": "network error contacting episode data"}
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]


def test_a_failed_import_rolls_back_the_season(seeded):
    from survivor_tracker import scrape
    conn, ids = seeded
    episodes.import_all(conn, DATA)
    bad = {**DATA, "boot_mapping": [{"season": 1}]}  # no episode or status: the import raises midway
    result = scrape.import_episode_data(conn, fetch=lambda: bad)
    assert "error" in result
    assert events(conn, "roster_events", ids["Ben Beta"]) == [(2, "out")]
```

In `tests/test_scrape.py`, the existing `test_run_default_forwards_progress` would now reach the network and fail on a non-dict summary. Replace its body, and add a second test after it:

```python
def test_run_default_forwards_progress(tmp_path, monkeypatch):
    got = {}
    monkeypatch.setattr(scrape, "load_meta", lambda p: META)
    monkeypatch.setattr(scrape, "WikiClient", lambda: FakeWiki())
    monkeypatch.setattr(scrape, "run", lambda conn, wiki, meta, images_dir, progress=None, **k: got.setdefault("p", progress) and {"seasons": 0})
    monkeypatch.setattr(scrape, "import_episode_data", lambda conn, fetch=None, progress=None: {"ready": 0, "incomplete": 0})
    cb = lambda m: None  # noqa: E731
    scrape.run_default(tmp_path / "t.db", tmp_path / "images", "ignored.yaml", progress=cb)
    assert got["p"] is cb


def test_run_default_adds_episode_counts_to_the_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(scrape, "load_meta", lambda p: META)
    monkeypatch.setattr(scrape, "WikiClient", lambda: FakeWiki())
    monkeypatch.setattr(scrape, "run", lambda conn, wiki, meta, images_dir, progress=None, **k: {"seasons": 2})
    monkeypatch.setattr(scrape, "import_episode_data", lambda conn, fetch=None, progress=None: {"ready": 1, "incomplete": 0})
    monkeypatch.setattr(scrape, "_make_face_crops", lambda images_dir: None)
    counts = scrape.run_default(tmp_path / "t.db", tmp_path / "images", "ignored.yaml")
    assert counts == {"seasons": 2, "episodes": {"ready": 1, "incomplete": 0}}
```

- [ ] **Step 2: Run them and watch them fail**

Run: `.venv/bin/python -m pytest tests/test_refresh.py tests/test_episodes_import.py tests/test_scrape.py -q`
Expected: failures: `describe_error() takes 1 positional argument`, `module 'survivor_tracker.scrape' has no attribute 'import_episode_data'` (the two `run_default` tests fail on the same missing name).

- [ ] **Step 3: Name the source in `describe_error`**

In `survivor_tracker/refresh.py`, replace

```python
def describe_error(exc):
```

with

```python
def describe_error(exc, source="wiki"):
```

and replace

```python
        return f"wiki returned HTTP {code}"
    if isinstance(exc, httpx.HTTPError):
        log.error("refresh failed: %s", type(exc).__name__)
        return "network error contacting wiki"
```

with

```python
        return f"{source} returned HTTP {code}"
    if isinstance(exc, httpx.HTTPError):
        log.error("refresh failed: %s", type(exc).__name__)
        return f"network error contacting {source}"
```

- [ ] **Step 4: Add the refresh step**

In `survivor_tracker/scrape.py`, change `from . import db, parse` to `from . import db, episodes, parse` and replace the whole `run_default` function with:

```python
def import_episode_data(conn, fetch=None, progress=None):
    """Second refresh step. Never raises: a failure is returned as {"error": ...} and earlier data stays."""
    from .refresh import describe_error  # late: refresh imports this module
    try:
        data = (fetch or episodes.fetch_files)()
        return episodes.import_all(conn, data, progress)
    except Exception as exc:  # noqa: BLE001 - reported in the refresh summary
        conn.rollback()
        return {"error": describe_error(exc, "episode data")}


def run_default(db_path, images_dir, meta_path, progress=None):
    conn = db.connect(db_path)
    db.init(conn)
    try:
        counts = run(conn, WikiClient(), load_meta(meta_path), images_dir, progress=progress)
        counts["episodes"] = import_episode_data(conn, progress=progress)
        db.set_meta(conn, "last_refresh_summary", json.dumps(counts))
        return counts
    finally:
        conn.close()
        _make_face_crops(images_dir)
```

- [ ] **Step 5: Run the whole backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 6: Commit (only when the user has said to commit)**

```bash
git add survivor_tracker/refresh.py survivor_tracker/scrape.py tests/test_refresh.py tests/test_episodes_import.py tests/test_scrape.py
git commit -m "feat: fetch episode data as the second step of Refresh"
```

---

### Task 6: Module boundary test

**Files:**
- Create: `tests/test_episode_boundary.py`

- [ ] **Step 1: Write the test**

Create `tests/test_episode_boundary.py`:

```python
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "survivor_tracker"
TABLES = r"(?:roster_events|tribe_events|episode_position|episode_data_status|episodes)"
TOUCHES = re.compile(rf"\b(?:FROM|JOIN|INTO|UPDATE)\s+{TABLES}\b", re.I)
SELECTS = re.compile(rf"(?<!DELETE )\bFROM\s+{TABLES}\b", re.I)
ALLOWED = {"spoiler.py", "db.py", "episodes.py"}


def test_only_the_allowed_modules_touch_the_episode_tables():
    offenders = [p.name for p in PACKAGE.glob("*.py") if p.name not in ALLOWED and TOUCHES.search(p.read_text())]
    assert offenders == []


def test_the_importer_only_writes_to_them():
    assert SELECTS.search((PACKAGE / "episodes.py").read_text()) is None
```

- [ ] **Step 2: Run it**

Run: `.venv/bin/python -m pytest tests/test_episode_boundary.py -q`
Expected: 2 passed. It should pass straight away because the earlier tasks already respect the rule. To prove it can fail, temporarily add the line `# SELECT 1 FROM roster_events` to `survivor_tracker/api.py`, re-run (expect 1 failure naming `api.py`), then remove the line and re-run (expect 2 passed).

- [ ] **Step 3: Commit (only when the user has said to commit)**

```bash
git add tests/test_episode_boundary.py
git commit -m "test: only spoiler.py reads the episode tables"
```

---

### Task 7: Invented episode data in the demo database

**Files:**
- Modify: `scripts/make_demo_db.py`, `tests/test_make_demo_db.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_make_demo_db.py`:

```python
def test_demo_has_an_in_progress_season_with_episode_events(tmp_path):
    from survivor_tracker import db, spoiler
    mod = load_script()
    mod.main(tmp_path)
    conn = db.connect(tmp_path / "survivor.db")
    assert spoiler.season_summary(conn, 4)["status"] == "in_progress"
    first = spoiler.whos_who(conn, 4)
    assert first["episode"] == 1 and first["out"] == []
    assert [t["name"] for t in first["tribes"]] == ["Moku", "Sina", "Tala"]
    conn.execute("UPDATE episode_position SET episode = 4 WHERE season_number = 4")
    conn.commit()
    later = spoiler.whos_who(conn, 4)
    assert [m["name"] for m in later["out"]] == ["Ina Joss", "Mae Nox", "Pru Quill"]
```

- [ ] **Step 2: Run it and watch it fail**

Run: `.venv/bin/python -m pytest tests/test_make_demo_db.py -q`
Expected: failure on `spoiler.season_summary(conn, 4)` being `None`.

- [ ] **Step 3: Add season 4**

In `scripts/make_demo_db.py`, replace the last lines of `main`

```python
            conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, ?)", (aid, pos))
    conn.commit()
```

with

```python
            conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, ?)", (aid, pos))
    conn.commit()
    add_in_progress_season(conn, out)
```

and add this function above `if __name__ == "__main__":`:

```python
def add_in_progress_season(conn, out):
    """Season 4: invented, in progress, three tribes, five episodes, a swap in episode 3."""
    conn.execute("INSERT OR REPLACE INTO seasons (number, title, year, location, themes, cast_reveals_winners) "
                 "VALUES (4, 'Coral Reach', 2003, '', '[]', 0)")
    db.ensure_watch_status(conn, 4)
    for key, name, color in (("t", "Tala", "#e07b39"), ("m", "Moku", "#4ec0ce"), ("s", "Sina", "#e3cd4f")):
        conn.execute("INSERT INTO tribes VALUES (4, ?, ?, ?, '#10242a')", (key, name, color))
    players = [("Gia Hart", "t"), ("Hal Iver", "t"), ("Ina Joss", "t"), ("Kit Lowe", "m"), ("Mae Nox", "m"),
               ("Ned Orr", "m"), ("Ola Pym", "s"), ("Pru Quill", "s"), ("Rex Sloan", "s")]
    ids = {}
    for name, tribe in players:
        conn.execute("INSERT OR IGNORE INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        pid = conn.execute("SELECT id FROM people WHERE name=?", (name,)).fetchone()["id"]
        aid = conn.execute("INSERT INTO appearances (season_number, person_id, age, occupation, image_path) "
                           "VALUES (4, ?, 30, 'Tester', NULL)", (pid,)).lastrowid
        rel = f"a{aid}.png"
        (out / "images" / rel).write_bytes(PNG)
        conn.execute("UPDATE appearances SET image_path=? WHERE id=?", (rel, aid))
        conn.execute("INSERT INTO starting_tribes VALUES (?, ?)", (aid, tribe))
        ids[name] = aid
    for episode in range(1, 6):
        conn.execute("INSERT INTO episodes VALUES (4, ?)", (episode,))
    for name, episode in (("Ina Joss", 1), ("Mae Nox", 2), ("Pru Quill", 3)):
        conn.execute("INSERT INTO roster_events VALUES (?, ?, 'out')", (ids[name], episode))
    conn.execute("INSERT INTO tribe_events VALUES (?, 3, 'm')", (ids["Gia Hart"],))
    conn.execute("INSERT INTO tribe_events VALUES (?, 3, 't')", (ids["Kit Lowe"],))
    conn.execute("INSERT INTO episode_data_status VALUES (4, 'ready')")
    db.set_status(conn, 4, "in_progress")
    conn.commit()
```

In `main`, `out` is already a `Path`. The function is called after `conn.commit()`.

- [ ] **Step 4: Run the backend suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add scripts/make_demo_db.py tests/test_make_demo_db.py
git commit -m "test: demo season with invented episode events"
```

---

### Task 8: Frontend API calls and the wake lock hook

**Files:**
- Modify: `frontend/src/api.js`
- Create: `frontend/src/useWakeLock.js`, `frontend/src/useWakeLock.test.jsx`

- [ ] **Step 1: Write the failing wake lock tests**

Create `frontend/src/useWakeLock.test.jsx`:

```jsx
import { renderHook, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import useWakeLock from './useWakeLock';

afterEach(() => { delete navigator.wakeLock; });

function install(request) {
  Object.defineProperty(navigator, 'wakeLock', { value: { request }, configurable: true });
}

test('keeps the screen on while mounted and lets go on unmount', async () => {
  const release = vi.fn(() => Promise.resolve());
  const request = vi.fn(() => Promise.resolve({ release }));
  install(request);
  const { unmount } = renderHook(() => useWakeLock());
  await waitFor(() => expect(request).toHaveBeenCalledWith('screen'));
  unmount();
  await waitFor(() => expect(release).toHaveBeenCalled());
});

test('a lock that arrives after unmount is released at once', async () => {
  const release = vi.fn(() => Promise.resolve());
  let arrive;
  install(() => new Promise((resolve) => { arrive = () => resolve({ release }); }));
  const { unmount } = renderHook(() => useWakeLock());
  unmount();
  arrive();
  await waitFor(() => expect(release).toHaveBeenCalled());
});

test('asks again when the page becomes visible', async () => {
  const request = vi.fn(() => Promise.resolve({ release: () => Promise.resolve() }));
  install(request);
  Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
  renderHook(() => useWakeLock());
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  document.dispatchEvent(new Event('visibilitychange'));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
});

test('does nothing where the browser has no wake lock', () => {
  expect(() => renderHook(() => useWakeLock())).not.toThrow();
});

test('a refused request is ignored', async () => {
  const request = vi.fn(() => Promise.reject(new Error('NotAllowedError')));
  install(request);
  expect(() => renderHook(() => useWakeLock())).not.toThrow();
  await waitFor(() => expect(request).toHaveBeenCalled());
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/useWakeLock.test.jsx`
Expected: failure: cannot resolve `./useWakeLock`.

- [ ] **Step 3: Implement the hook and the API calls**

Create `frontend/src/useWakeLock.js`:

```js
import { useEffect } from 'react';

/** Keeps the screen on while mounted. Needs https; quietly does nothing where unsupported or refused. */
export default function useWakeLock() {
  useEffect(() => {
    if (!('wakeLock' in navigator)) return undefined;
    let lock = null;
    let cancelled = false;
    const acquire = async () => {
      try {
        const next = await navigator.wakeLock.request('screen');
        if (cancelled) next.release().catch(() => {});
        else lock = next;
      } catch { /* refused, or an insecure page */ }
    };
    const onVisible = () => { if (document.visibilityState === 'visible') acquire(); };
    acquire();
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener('visibilitychange', onVisible);
      lock?.release().catch(() => {});
    };
  }, []);
}
```

In `frontend/src/api.js`, add after `getRoads`:

```js
export const getWhosWho = (n) => request(`/api/seasons/${n}/whos-who`);
export const setEpisode = (n, episode, confirm = false) =>
  request(`/api/seasons/${n}/episode`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ episode, confirm }),
  });
```

- [ ] **Step 4: Run the frontend suite**

Run: `cd frontend && npx vitest run`
Expected: all pass.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add frontend/src/api.js frontend/src/useWakeLock.js frontend/src/useWakeLock.test.jsx
git commit -m "feat: who's who API calls and a wake lock hook"
```

---

### Task 9: The episode bar

**Files:**
- Create: `frontend/src/components/EpisodeBar.jsx`, `frontend/src/components/EpisodeBar.test.jsx`

- [ ] **Step 1: Write the failing tests**

Create `frontend/src/components/EpisodeBar.test.jsx`:

```jsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import EpisodeBar from './EpisodeBar';

function setup(props = {}) {
  const onGo = vi.fn();
  render(<EpisodeBar episode={5} busy={false} onGo={onGo} {...props} />);
  return onGo;
}

test('shows the episode and what it covers', () => {
  setup();
  expect(screen.getByText('Episode 5')).toBeInTheDocument();
  expect(screen.getByText('Shows everything through episode 4')).toBeInTheDocument();
});

test('episode one says nothing has happened yet', () => {
  setup({ episode: 1 });
  expect(screen.getByText('Shows the cast before the first episode')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Previous episode' })).toBeDisabled();
});

test('the arrows step one episode at a time', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: 'Previous episode' }));
  await userEvent.click(screen.getByRole('button', { name: 'Next episode' }));
  expect(onGo.mock.calls).toEqual([[4], [6]]);
});

test('both arrows are disabled while saving', () => {
  setup({ busy: true });
  expect(screen.getByRole('button', { name: 'Previous episode' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Next episode' })).toBeDisabled();
});

test('the list goes back to any earlier episode', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Episode 2' }));
  expect(onGo).toHaveBeenCalledWith(2);
});

test('skipping ahead asks before it goes', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).not.toHaveBeenCalled();
  expect(screen.getByRole('alert')).toHaveTextContent('Skip ahead to episode 9?');
  await userEvent.click(screen.getByRole('button', { name: 'Show episode 9' }));
  expect(onGo).toHaveBeenCalledWith(9, true);
});

test('declining the skip stays put', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.click(screen.getByRole('button', { name: 'Stay on episode 5' }));
  expect(onGo).not.toHaveBeenCalled();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

test('the next episode in the box needs no confirmation', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '6');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).toHaveBeenCalledWith(6);
});

test('nothing happens for a blank or current number', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '5');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).not.toHaveBeenCalled();
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/components/EpisodeBar.test.jsx`
Expected: cannot resolve `./EpisodeBar`.

- [ ] **Step 3: Implement**

Create `frontend/src/components/EpisodeBar.jsx`:

```jsx
import { useState } from 'react';
import { NextIcon, PrevIcon } from './icons';

export default function EpisodeBar({ episode, busy, onGo }) {
  const [open, setOpen] = useState(false);
  const [skip, setSkip] = useState('');
  const [ask, setAsk] = useState(null);

  function finish(target, confirm) {
    setAsk(null);
    setOpen(false);
    setSkip('');
    if (confirm) onGo(target, true);
    else onGo(target);
  }

  function submit(e) {
    e.preventDefault();
    const target = Number.parseInt(skip, 10);
    if (!Number.isInteger(target) || target < 1 || target === episode) return;
    if (target > episode + 1) setAsk(target);
    else finish(target);
  }

  const earlier = Array.from({ length: episode - 1 }, (_, i) => i + 1);
  return (
    <>
      <div className="ep-bar">
        <button className="icon-btn" aria-label="Previous episode" disabled={busy || episode <= 1} onClick={() => onGo(episode - 1)}><PrevIcon /></button>
        <button className="ep-label" aria-expanded={open} onClick={() => setOpen(!open)}>
          <strong>Episode {episode}</strong>
          <span>{episode > 1 ? `Shows everything through episode ${episode - 1}` : 'Shows the cast before the first episode'}</span>
        </button>
        <button className="icon-btn" aria-label="Next episode" disabled={busy} onClick={() => onGo(episode + 1)}><NextIcon /></button>
      </div>
      {open && (
        <div className="ep-picker">
          {earlier.length > 0 && (
            <>
              <p className="muted">Go back to</p>
              <div className="ep-numbers">
                {earlier.map((n) => (
                  <button key={n} className="chip" aria-label={`Episode ${n}`} onClick={() => finish(n)}>{n}</button>
                ))}
              </div>
            </>
          )}
          <form onSubmit={submit}>
            <label htmlFor="skip-ahead">Skip ahead to episode</label>
            <input id="skip-ahead" inputMode="numeric" autoComplete="off" value={skip} onChange={(e) => setSkip(e.target.value)} />
            <button className="chip">Go</button>
          </form>
          {ask && (
            <div className="ep-ask" role="alert">
              <p>Skip ahead to episode {ask}? That shows who has left through episode {ask - 1}.</p>
              <button className="chip" onClick={() => finish(ask, true)}>Show episode {ask}</button>
              <button className="chip" onClick={() => setAsk(null)}>Stay on episode {episode}</button>
            </div>
          )}
        </div>
      )}
    </>
  );
}
```

- [ ] **Step 4: Run the frontend suite**

Run: `cd frontend && npx vitest run`
Expected: all pass. (Where the label reads `Episode 5` inside a button that also holds the description, the accessible name is the whole text; the tests use a regex for that button.)

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add frontend/src/components/EpisodeBar.jsx frontend/src/components/EpisodeBar.test.jsx
git commit -m "feat: episode bar with list and confirmed skip ahead"
```

---

### Task 10: The who's who dialog

**Files:**
- Create: `frontend/src/components/WhosWho.jsx`, `frontend/src/components/WhosWho.test.jsx`

- [ ] **Step 1: Write the failing tests**

Create `frontend/src/components/WhosWho.test.jsx`:

```jsx
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import WhosWho from './WhosWho';
import * as api from '../api';

vi.mock('../api');

const person = (key, name, extra = {}) => ({
  person_key: key, name, age: 30, image: `/img/${key}.jpg`, other_watched_seasons: [],
  tribe: { name: 'Tala', color: '#e07b39', text_color: '#fff' }, ...extra,
});
const roster = (episode, extra = {}) => ({
  episode, data: 'ready',
  tribes: [
    { name: 'Moku', color: '#4ec0ce', text_color: '#000', members: [person('c', 'Cy Gamma', { tribe: { name: 'Moku', color: '#4ec0ce', text_color: '#000' } })] },
    { name: 'Tala', color: '#e07b39', text_color: '#fff', members: [person('a', 'Ann Alpha')] },
  ],
  out: [person('b', 'Ben Beta', { left_episode: 2 })],
  ...extra,
});
const season = { number: 4, title: 'Coral Reach' };
const facts = { age_when_aired: 30, birthdate: null, hometown: null, career: null };

beforeEach(() => {
  api.getWhosWho.mockResolvedValue(roster(5));
  api.setEpisode.mockResolvedValue({ episode: 6, season_complete: false });
  api.getBio.mockResolvedValue({ facts, bio: { available: true, more_hidden: false, sections: [] } });
});
afterEach(() => vi.resetAllMocks());

async function open(props = {}) {
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} {...props} />);
  await screen.findByText('Ann');
}

test('groups faces by tribe with a count, and lists who is out', async () => {
  await open();
  const tribes = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
  expect(tribes).toEqual(['Moku1 left', 'Tala1 left', 'Out of the game']);
  expect(screen.getByText('Ep 2')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ben Beta, out in episode 2' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ann Alpha, Tala' })).toBeInTheDocument();
});

test('faces show first names only', async () => {
  await open();
  expect(screen.getByText('Ann')).toBeInTheDocument();
  expect(screen.queryByText('Ann Alpha')).not.toBeInTheDocument();
});

test('says nothing about being out when nobody is', async () => {
  api.getWhosWho.mockResolvedValue(roster(1, { out: [] }));
  await open();
  expect(screen.queryByText('Out of the game')).not.toBeInTheDocument();
});

test('Finished episode N saves, then shows the next roster', async () => {
  await open();
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(api.setEpisode).toHaveBeenCalledWith(4, 6, false);
  expect(await screen.findByText('Episode 6')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 6' })).toBeInTheDocument();
});

test('the back arrow goes to the previous episode', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: 'Previous episode' }));
  expect(api.setEpisode).toHaveBeenCalledWith(4, 4, false);
});

test('a confirmed skip is sent with confirm', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.click(screen.getByRole('button', { name: 'Show episode 9' }));
  expect(api.setEpisode).toHaveBeenCalledWith(4, 9, true);
});

test('a failed save keeps the screen and says what to do', async () => {
  await open();
  api.setEpisode.mockRejectedValue(new Error('500'));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the episode. Check your connection and try again.');
  expect(screen.getByText('Episode 5')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeEnabled();
});

test('finishing the last episode offers to mark the season watched', async () => {
  await open();
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByText('That was the last episode.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Finished episode/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Mark season watched' }));
  expect(screen.getByRole('alertdialog', { name: 'Read the votes?' })).toBeInTheDocument();
});

test('confirming marks the season watched and closes', async () => {
  const onClose = vi.fn();
  const onChanged = vi.fn();
  await open({ onClose, onChanged });
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  api.setStatus.mockResolvedValue({ number: 4, status: 'watched' });
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.click(screen.getByRole('button', { name: 'Read the votes' }));
  expect(api.setStatus).toHaveBeenCalledWith(4, 'watched');
  await vi.waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(onChanged).toHaveBeenCalled();
});

test('missing episode data shows a notice and disables the button', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/Episode data isn.t available for this season yet/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 1' })).toBeDisabled();
});

test('incomplete episode data says so', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'incomplete', tribes: [], out: [] });
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/some players could not be matched/i)).toBeInTheDocument();
});

test('a load failure offers a retry', async () => {
  api.getWhosWho.mockRejectedValueOnce(new Error('500'));
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/Could not load/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Ann')).toBeInTheDocument();
});

test('tapping a face opens the bio, and Escape closes only the bio', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  await userEvent.click(screen.getByRole('button', { name: 'Ann Alpha, Tala' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  expect(sheet).toBeInTheDocument();
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('dialog', { name: /bio$/ })).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
  await userEvent.keyboard('{Escape}');
  expect(onClose).toHaveBeenCalled();
});

test('the bio steps through everyone shown, out people last', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: 'Cy Gamma, Moku' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  await userEvent.click(within(sheet).getByRole('button', { name: 'Next castaway' }));
  await userEvent.click(within(sheet).getByRole('button', { name: 'Next castaway' }));
  expect(api.getBio).toHaveBeenLastCalledWith('b', 4, false);
});

test('every face image has a size', async () => {
  await open();
  for (const img of document.querySelectorAll('.who-face img')) {
    expect(img).toHaveAttribute('width');
    expect(img).toHaveAttribute('height');
  }
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/components/WhosWho.test.jsx`
Expected: cannot resolve `./WhosWho`.

- [ ] **Step 3: Implement**

Create `frontend/src/components/WhosWho.jsx`:

```jsx
import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { getWhosWho, setEpisode, setStatus } from '../api';
import useDialog from '../useDialog';
import useWakeLock from '../useWakeLock';
import BioSheet from './BioSheet';
import ConfirmVotes from './ConfirmVotes';
import EpisodeBar from './EpisodeBar';
import { CloseIcon } from './icons';

function Face({ person, out, onSelect }) {
  const label = out
    ? `${person.name}, out in episode ${person.left_episode}`
    : `${person.name}${person.tribe ? `, ${person.tribe.name}` : ''}`;
  return (
    <li className={out ? 'who-face out' : 'who-face'}>
      <button aria-label={label} onClick={(e) => onSelect(person, e.currentTarget)}>
        {person.image
          ? <img src={person.image} alt="" width="66" height="88" loading="lazy" />
          : <span className="silhouette" />}
        <span className="who-name">{person.name.split(' ')[0]}</span>
        {out && <span className="who-ep">Ep {person.left_episode}</span>}
      </button>
    </li>
  );
}

const NOTICES = {
  missing: 'Episode data isn’t available for this season yet. Open settings and press Refresh data.',
  incomplete: 'Episode data is only partly available: some players could not be matched. The cast strip still works.',
};

export default function WhosWho({ season, onClose, onChanged }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [complete, setComplete] = useState(false);
  const [asking, setAsking] = useState(false);
  const [selected, setSelected] = useState(null);

  const close = useCallback(() => { if (!selected) onClose(); }, [selected, onClose]);
  const ref = useDialog(close);
  useWakeLock();

  const load = useCallback(() => getWhosWho(season.number).then(setData), [season.number]);
  const first = useCallback(() => { setFailed(false); load().catch(() => setFailed(true)); }, [load]);
  useEffect(() => { first(); }, [first]);

  async function go(target, confirm = false) {
    setBusy(true);
    setProblem(null);
    try {
      const result = await setEpisode(season.number, target, confirm);
      await load();
      setComplete(result.season_complete);
    } catch {
      setProblem('Could not save the episode. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  async function markWatched() {
    setAsking(false);
    try {
      await setStatus(season.number, 'watched');
      onChanged();
      onClose();
    } catch {
      setProblem('Could not mark the season watched. Try again.');
    }
  }

  const ready = data?.data === 'ready';
  const faces = ready ? [...data.tribes.flatMap((t) => t.members), ...data.out] : [];
  const index = selected ? faces.findIndex((p) => p.person_key === selected.key) : -1;
  const step = (delta) => {
    const next = faces[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  };
  const choose = (person, trigger) => setSelected({ key: person.person_key, trigger });

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <div className="panel who" role="dialog" aria-modal="true" aria-label={`Who’s who, ${season.title}`} tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h2>{season.title}</h2>
          <button className="icon-btn" aria-label="Close who’s who" onClick={onClose}><CloseIcon /></button>
        </div>
        {data && <EpisodeBar episode={data.episode} busy={busy} onGo={go} />}
        <div className="panel-body who-scroll">
          {!data && !failed && <p className="muted">Loading…</p>}
          {failed && (
            <p className="error">Could not load who’s who. <button className="chip" onClick={first}>Try again</button></p>
          )}
          {data && !ready && <p className="muted">{NOTICES[data.data]}</p>}
          {ready && (
            <div className="who-body">
              {data.tribes.map((t) => (
                <section key={t.name ?? 'none'} className="who-tribe">
                  <h3>
                    {t.color && <i aria-hidden="true" style={{ background: t.color }} />}
                    {t.name ?? 'Castaways'}
                    <span>{t.members.length} left</span>
                  </h3>
                  <ul className="who-faces">
                    {t.members.map((p) => <Face key={p.person_key} person={p} onSelect={choose} />)}
                  </ul>
                </section>
              ))}
              {data.out.length > 0 && (
                <section className="who-tribe">
                  <h3>Out of the game</h3>
                  <ul className="who-faces">
                    {data.out.map((p) => <Face key={p.person_key} person={p} out onSelect={choose} />)}
                  </ul>
                </section>
              )}
            </div>
          )}
        </div>
        <div className="panel-foot who-foot">
          {problem && <p className="error" role="alert">{problem}</p>}
          {complete ? (
            <>
              <p>That was the last episode.</p>
              <button className="finish" onClick={() => setAsking(true)}>Mark season watched</button>
            </>
          ) : (
            <button className="finish" disabled={!ready || busy} onClick={() => go(data.episode + 1)}>
              Finished episode {data?.episode ?? ''}
            </button>
          )}
        </div>
      </div>
      {asking && <ConfirmVotes onCancel={() => setAsking(false)} onConfirm={markWatched} />}
      {/* Rendered on <body> so styles from the dialog cannot reach the sheet. */}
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
        document.body,
      )}
    </div>
  );
}
```

Notes for the implementer:
- `ConfirmVotes` portals itself to `<body>`, so rendering it inside the backdrop `div` is fine. Its Escape handler and the dialog's both run on Escape; the dialog closes only when no sheet is open, and `ConfirmVotes` only cancels its own prompt.
- The ellipsis in `Loading…` and the curly apostrophes are intentional.

- [ ] **Step 4: Run the frontend suite**

Run: `cd frontend && npx vitest run`
Expected: all pass. If `Escape closes only the bio` fails with `onClose` called, check that `close` closes over `selected` and that `useDialog` is passed `close`, not `onClose`.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add frontend/src/components/WhosWho.jsx frontend/src/components/WhosWho.test.jsx
git commit -m "feat: who's who dialog"
```

---

### Task 11: Entry button, wiring, refresh summary and styles

**Files:**
- Modify: `frontend/src/components/NowWatching.jsx`, `frontend/src/App.jsx`, `frontend/src/components/RefreshPanel.jsx`, `frontend/src/styles.css`
- Create: `frontend/src/components/NowWatching.test.jsx`
- Modify: `frontend/src/components/RefreshPanel.test.jsx` (append)

- [ ] **Step 1: Write the failing tests**

Create `frontend/src/components/NowWatching.test.jsx`:

```jsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import NowWatching from './NowWatching';
import * as api from '../api';

vi.mock('../api');

const seasons = [{ number: 4, title: 'Coral Reach', status: 'in_progress' }];
const season = { number: 4, title: 'Coral Reach', status: 'in_progress', locked: false, cast: [] };

beforeEach(() => {
  api.getSeason.mockResolvedValue(season);
  api.getWhosWho.mockResolvedValue({ episode: 2, data: 'ready', tribes: [], out: [] });
});
afterEach(() => vi.resetAllMocks());

test('the Who’s who button opens the dialog for the season shown', async () => {
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Who’s who' }));
  expect(await screen.findByRole('dialog', { name: 'Who’s who, Coral Reach' })).toBeInTheDocument();
  expect(api.getWhosWho).toHaveBeenCalledWith(4);
});

test('closing the dialog returns to the section', async () => {
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Who’s who' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Close who’s who' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

test('a locked season has no Who’s who button', async () => {
  api.getSeason.mockResolvedValue({ ...season, locked: true });
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await screen.findByText('Now watching');
  expect(screen.queryByRole('button', { name: 'Who’s who' })).not.toBeInTheDocument();
});
```

Append to `frontend/src/components/RefreshPanel.test.jsx`:

```jsx
test('the summary mentions episode data', async () => {
  api.getRefreshStatus.mockResolvedValue({
    state: 'done', last_refresh_at: null,
    summary: { seasons: 51, people: 0, images: 0, episodes: { ready: 49, incomplete: 2 } },
  });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(/Episode data for 49 seasons/)).toBeInTheDocument();
  expect(screen.getByText(/2 seasons incomplete/)).toBeInTheDocument();
});

test('a failed episode import is named but does not fail the refresh', async () => {
  api.getRefreshStatus.mockResolvedValue({
    state: 'done', last_refresh_at: null,
    summary: { seasons: 51, people: 0, images: 0, episodes: { error: 'network error contacting episode data' } },
  });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(/Episode data failed: network error contacting episode data/)).toBeInTheDocument();
  expect(screen.getByText(/Done: 51 seasons/)).toBeInTheDocument();
});
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd frontend && npx vitest run src/components/NowWatching.test.jsx src/components/RefreshPanel.test.jsx`
Expected: failures: no `Who’s who` button; no episode text.

- [ ] **Step 3: Wire the button**

Replace `frontend/src/components/NowWatching.jsx` with:

```jsx
import { useEffect, useState } from 'react';
import { getSeason } from '../api';
import CastWithSheet from './CastWithSheet';
import WhosWho from './WhosWho';

export default function NowWatching({ seasons, onChanged }) {
  const current = seasons.filter((s) => s.status === 'in_progress');
  const [picked, setPicked] = useState(null);
  const number = current.some((s) => s.number === picked) ? picked : current[0]?.number;
  const [season, setSeason] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (number == null) return undefined;
    let live = true;
    getSeason(number).then((s) => live && setSeason(s)).catch(() => {});
    return () => { live = false; };
  }, [number]);

  if (!current.length) return null;
  const shown = season?.number === number && !season.locked;
  return (
    <section className="now" aria-label="Now watching">
      <h2>Now watching</h2>
      <div className="now-tabs">
        {current.map((s) => (
          <button key={s.number} className={s.number === number ? 'now-tab on' : 'now-tab'} aria-pressed={s.number === number} onClick={() => setPicked(s.number)}>
            {s.logo && <img src={s.logo} alt="" />}
            <span>{s.title}</span>
          </button>
        ))}
      </div>
      {shown && <button className="chip who-open" onClick={() => setOpen(true)}>Who’s who</button>}
      {shown && <CastWithSheet key={number} season={season} />}
      {open && shown && <WhosWho season={season} onClose={() => setOpen(false)} onChanged={onChanged} />}
    </section>
  );
}
```

In `frontend/src/App.jsx` replace `<NowWatching seasons={seasons} />` with `<NowWatching seasons={seasons} onChanged={load} />`.

In `frontend/src/components/RefreshPanel.jsx` replace

```jsx
      {status?.state === 'done' && status.summary && (
        <span className="muted">Done: {status.summary.seasons} seasons, {status.summary.people} new people, {status.summary.images} new images</span>
      )}
```

with

```jsx
      {status?.state === 'done' && status.summary && (
        <span className="muted">Done: {status.summary.seasons} seasons, {status.summary.people} new people, {status.summary.images} new images</span>
      )}
      {status?.state === 'done' && status.summary?.episodes?.error && (
        <span className="error">Episode data failed: {status.summary.episodes.error}</span>
      )}
      {status?.state === 'done' && status.summary?.episodes?.ready !== undefined && (
        <span className="muted">
          Episode data for {status.summary.episodes.ready} seasons
          {status.summary.episodes.incomplete > 0 && `, ${status.summary.episodes.incomplete} seasons incomplete`}
        </span>
      )}
```

- [ ] **Step 4: Add the styles**

Append to `frontend/src/styles.css`:

```css
.who-open { margin:0 0 10px; min-height:44px; }
.ep-bar { display:flex; align-items:center; margin:8px 14px 0; padding:2px; background:var(--lagoon); border-radius:12px; }
.ep-label { flex:1; min-height:48px; background:none; border:0; color:var(--foam); text-align:center; touch-action:manipulation; }
.ep-label strong { display:block; font:700 1.5rem/1.1 var(--display); }
.ep-label span { display:block; font-size:.78rem; color:var(--mist); }
.ep-picker { margin:8px 14px 0; padding:10px 12px; background:var(--lagoon); border-radius:12px; }
.ep-picker p { margin:0 0 6px; }
.ep-numbers { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px; }
.ep-picker .chip { min-height:44px; min-width:44px; touch-action:manipulation; }
.ep-picker form { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.ep-picker label { font-size:.85rem; color:var(--mist); }
.ep-picker input { width:4.5rem; min-height:44px; padding:0 10px; background:var(--reef); border:1px solid var(--reef-line); border-radius:10px; color:var(--foam); font-size:1rem; }
.ep-ask { margin-top:10px; padding-top:10px; border-top:1px solid var(--reef-line); display:flex; flex-wrap:wrap; gap:8px; }
.ep-ask p { flex-basis:100%; }
.who-scroll { overscroll-behavior:contain; padding-top:10px; }
.who-body { display:flex; flex-direction:column; gap:14px; }
.who-tribe h3 { display:flex; align-items:center; gap:8px; margin:0 0 6px; font:700 1.3rem/1.2 var(--display); color:var(--sand); }
.who-tribe h3 i { width:18px; height:5px; border-radius:3px; box-shadow:0 0 0 1px rgba(232,243,239,.45); }
.who-tribe h3 span { font:400 .8rem/1 var(--body); color:var(--mist); }
.who-faces { list-style:none; margin:0; padding:0; display:grid; grid-template-columns:repeat(auto-fill, 66px); gap:8px; }
.who-face button { display:block; width:66px; padding:0; background:none; border:0; color:var(--foam); text-align:center; touch-action:manipulation; -webkit-tap-highlight-color:transparent; }
.who-face img, .who-face .silhouette { display:block; width:66px; height:88px; object-fit:cover; object-position:top; border-radius:8px; background-color:var(--reef-line); }
.who-name { display:block; margin-top:4px; font:600 1rem/1.1 var(--display); }
.who-face.out img, .who-face.out .silhouette { filter:grayscale(1); opacity:.55; }
.who-face.out button { color:var(--mist); }
.who-ep { display:block; font-size:.75rem; line-height:1.3; }
.who-foot { flex-direction:column; align-items:stretch; }
.who-foot p { margin:0; }
.finish { min-height:52px; width:100%; border:0; border-radius:12px; background:var(--idol); color:var(--ink); font:700 1.3rem/1 var(--display); touch-action:manipulation; }
.finish:disabled { opacity:.45; }
```

- [ ] **Step 5: Run the frontend suite and build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: all tests pass and the build finishes without errors.

- [ ] **Step 6: Commit (only when the user has said to commit)**

```bash
git add frontend/src
git commit -m "feat: who's who button, refresh summary and styles"
```

---

### Task 12: End-to-end test

**Files:**
- Create: `e2e/whos-who.spec.js`

- [ ] **Step 1: Write the test**

Create `e2e/whos-who.spec.js`:

```js
import { test, expect } from '@playwright/test';

test('who’s who: finish episodes, step back, skip ahead, finish the season', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Who’s who' }).click();
  const dialog = page.getByRole('dialog', { name: 'Who’s who, Coral Reach' });

  // Episode 1: everyone is in, nobody is out
  await expect(dialog.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: /Tala/ })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Out of the game' })).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Ina Joss, Tala' })).toBeVisible();

  // Finishing episode 1 shows who left in it
  await dialog.getByRole('button', { name: 'Finished episode 1' }).click();
  await expect(dialog.getByText('Episode 2', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ina Joss, out in episode 1' })).toBeVisible();
  await expect(dialog.getByText('Ep 1', { exact: true })).toBeVisible();

  // Stepping back hides it again
  await dialog.getByRole('button', { name: 'Previous episode' }).click();
  await expect(dialog.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Out of the game' })).toHaveCount(0);

  // The swap in episode 3 only shows once episode 3 is finished
  await dialog.getByRole('button', { name: /^Episode 1/ }).click();
  await dialog.getByLabel('Skip ahead to episode').fill('3');
  await dialog.getByRole('button', { name: 'Go' }).click();
  await dialog.getByRole('button', { name: 'Show episode 3' }).click();
  await expect(dialog.getByText('Episode 3', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Gia Hart, Tala' })).toBeVisible();
  await dialog.getByRole('button', { name: 'Finished episode 3' }).click();
  await expect(dialog.getByRole('button', { name: 'Gia Hart, Moku' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Pru Quill, out in episode 3' })).toBeVisible();

  // A face opens the bio; Escape closes only the bio
  await dialog.getByRole('button', { name: 'Gia Hart, Moku' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(dialog).toBeVisible();

  // Finish the season
  await dialog.getByRole('button', { name: 'Finished episode 4' }).click();
  await dialog.getByRole('button', { name: 'Finished episode 5' }).click();
  await expect(dialog.getByText('That was the last episode.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Mark season watched' })).toBeVisible();
});

test('who’s who is refused for a season that is not in progress', async ({ request }) => {
  const res = await request.get('/api/seasons/1/whos-who');
  expect(res.status()).toBe(409);
});
```

- [ ] **Step 2: Build and run the whole e2e suite**

Run: `cd frontend && npm run build && cd .. && npx playwright test --trace off`
Expected: all pass. If the existing `smoke.spec.js` now fails because season 4's "Now watching" cast strip or tabs match one of its unscoped locators, scope that locator to its season (for example `#season-1 …`) in `e2e/smoke.spec.js`, never loosen the new test.

- [ ] **Step 3: Commit (only when the user has said to commit)**

```bash
git add e2e/whos-who.spec.js e2e/smoke.spec.js
git commit -m "test: who's who end to end"
```

---

### Task 13: Docs

**Files:**
- Modify: `README.md`, `THIRD_PARTY.md`, `docs/superpowers/specs/2026-12-15-episode-whos-who-design.md`

- [ ] **Step 1: README**

In `README.md`, replace

```
- Unwatched casts are grouped by starting tribe. Tribe swaps and merges are never stored.
```

with

```
- Unwatched casts are grouped by starting tribe.
- For a season you are watching, **Who's who** shows the cast as of the episode you are about to watch: current tribes, and who is out. It shows nothing from that episode or later, and the saved episode is shared by everyone using the app.
```

After the paragraph that starts `Press **Refresh data** again whenever a new season or cast appears.` add:

```
Refresh also downloads episode data (who left and tribe changes) from [survivoR](https://github.com/doehm/survivoR), about 8 MB. If that step fails, your wiki data is untouched and the refresh summary says so.
```

In the legal section, after the bullet `- **This repository contains no show artwork, ...` add:

```
- Episode data is downloaded at refresh time from [survivoR](https://github.com/doehm/survivoR) (MIT licence). Nothing from it is stored in this repository.
```

- [ ] **Step 2: THIRD_PARTY**

Fetch survivoR's licence text and append a section. Run:

```bash
curl -fsSL -A "survivor-tracker-docs" https://raw.githubusercontent.com/doehm/survivoR/master/LICENSE -o /tmp/survivor-license.txt && wc -l /tmp/survivor-license.txt
```

Read `/tmp/survivor-license.txt`. If it is the short CRAN stub (two lines: `YEAR:` and `COPYRIGHT HOLDER:`), also fetch `LICENSE.md` the same way and use that text. Then insert before the `## Fonts` heading in `THIRD_PARTY.md`:

````markdown
## survivoR episode data

Downloaded at refresh time from [survivoR](https://github.com/doehm/survivoR) and stored only in the app's own database, never in this repository. MIT licence:

```
<the licence text you just read, unchanged>
```
````

- [ ] **Step 3: Spec**

In the spec, replace

```
- A "Who's who, episode N" button under the season tabs in Now watching
```

with

```
- A "Who's who" button under the season tabs in Now watching
```

- [ ] **Step 4: Check for private strings**

Run: `git diff --stat && git diff | grep -nE "192\.168|[a-z]\.home\b" || echo clean`
Expected: `clean`.

- [ ] **Step 5: Commit (only when the user has said to commit)**

```bash
git add README.md THIRD_PARTY.md docs
git commit -m "docs: who's who, survivoR data source and credit"
```

---

### Task 14: Review passes

**Files:** none changed unless a finding is real.

- [ ] **Step 1: Web interface guidelines review**

Invoke the `web-design-guidelines` skill on `frontend/src/components/WhosWho.jsx`, `frontend/src/components/EpisodeBar.jsx` and `frontend/src/useWakeLock.js`. Fix real findings in the new files only, test first for behaviour changes. Do not touch the known findings in `CastStrip.jsx` and `BioSheet.jsx`.

- [ ] **Step 2: Modern web guidance check**

Invoke the `modern-web-guidance` skill with the query `numeric input pattern` (the skip-ahead box) and `dialog` and compare against `EpisodeBar.jsx` and `WhosWho.jsx`. Apply only what the guides say fits the existing dialog pattern.

- [ ] **Step 3: Security guidance**

Run: `.venv/bin/python -m pytest -q && (cd frontend && npx vitest run) && npx playwright test --trace off`
Expected: all green. Then invoke `/code-review` at medium effort on the working tree and fix confirmed findings.

---

### Task 15: Preview, then stop for approval

- [ ] **Step 1: Preview on invented data**

```bash
cd /home/wheat/survivor-tracker/frontend && npm run build && cd ..
S=/tmp/claude-1000/-home-wheat-ObsidianVault/a3944bf0-94f6-5adc-a3ac-55677ad92841/scratchpad
rm -rf $S/who-preview && systemd-run --user --quiet --unit=survivor-whos-who-preview .venv/bin/python scripts/e2e_server.py $S/who-preview 8211
```

Open `http://<this machine>:8211`, tap **Who's who** under Now watching (Coral Reach), and walk through episodes 1 to 5. Take screenshots with Playwright for the user. Stop it afterwards with `systemctl --user stop survivor-whos-who-preview`.

- [ ] **Step 2: Ask the user to approve the deploy**

Tell the user what to expect: first Refresh after deploy downloads about 8 MB and may take a minute longer; seasons 19 and 51 start at episode 1 and need one "Skip ahead" to catch up; the Who's who screen needs the app's https address to keep the screen awake. Do not run `./deploy.sh` without an explicit yes.

- [ ] **Step 3: After a yes**

```bash
./deploy.sh
```

Then ask the user to press **Refresh data**, open Who's who on one watching season, skip ahead to their episode, and tell you whether the roster matches what they have seen. Add a note to `wiki/software-dev/survivor-tracker.md` and the project memory when it is confirmed.
