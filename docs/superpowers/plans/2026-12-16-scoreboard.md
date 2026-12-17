# Scoreboard Implementation Plan

> Executed inline with superpowers:executing-plans and superpowers:test-driven-development: every task writes its tests, watches them fail, then writes the code.

**Goal:** A Scores tab in the Who's who dialog: a sortable table of individual wins, votes against and right votes, counting finished episodes only.

**Architecture:** The importer turns `challenge_results` and `vote_history` into per-episode totals (`player_tallies`). `spoiler.py` sums the rows before the saved episode and serves `GET /api/seasons/{n}/scores`. A `ScoreTable` component renders it.

**Spec:** `docs/superpowers/specs/2026-12-16-scoreboard-design.md` (counting rules are defined there).

**Rules:** branch `scoreboard`; invented names only; commit, push and deploy only when the user says so.

## Task 1: Table and import

Files: `survivor_tracker/db.py`, `survivor_tracker/episodes.py`, `tests/test_tallies.py` (new), `tests/test_episodes_import.py`, `tests/test_episode_boundary.py`.

- [ ] `episodes.tallies(challenge_rows, vote_rows)` returns `{(episode, castaway_id): Counter}` with keys `immunity_wins`, `reward_wins`, `votes_against`, `right_votes`, `counted_votes`. Tests: team and tribe wins ignored; duels ignored; one win per challenge; cancelled votes count against, revotes do not; right uses the voter's last round; fire, rocks and quit tribals not counted; extra vote; two tribals in one episode.
- [ ] `player_tallies` table with the columns in the spec; `vote_history` in `FILES`; `import_season` deletes and rewrites the season's rows for matched players. Tests: rows stored against appearances; unmatched skipped; importing twice is identical; the boundary test names the table.

## Task 2: Scores on the server

Files: `survivor_tracker/spoiler.py`, `survivor_tracker/api.py`, `tests/test_scores.py` (new).

- [ ] Factor the people lookup and the out/back replay already in `_roster_at` and `_story_at` into `_season_people(conn, number)` and `_left_before(conn, number, episode)`; existing tests stay green.
- [ ] `spoiler.scores(conn, number)` returns `{episode, data, tallied, players}`; players are the roster item plus `immunity`, `reward`, `votes_against`, `right`, `counted`, `left_episode`, sorted by name. Tests: stops at N-1, out players, `tallied` false, missing and incomplete data, unknown season, not in progress, no outcome fields.
- [ ] `GET /api/seasons/{number}/scores`, same refusals as the story route. Tests: 200, 404 with detail, 409, no-store.

## Task 3: The screen

Files: `frontend/src/api.js`, `frontend/src/components/ScoreTable.jsx` and test (new), `WhosWho.jsx` and test, `styles.css`.

- [ ] `ScoreTable({players, episode, tallied, onSelect})`: default order immunity, reward, name; header buttons sort (highest first, Player A to Z, Right by share then count with uncounted last); `aria-sort`; out players in a second `tbody`; face opens bio; the two empty notices; legend line.
- [ ] Third tab in `WhosWho`; arrow keys cycle all three, Home and End jump; load fetches all three and refetches once if their episodes differ; per-tab load failure message and live region text.

## Task 4: Demo data, end to end, docs

Files: `scripts/make_demo_db.py`, `tests/test_make_demo_db.py`, `e2e/whos-who.spec.js`, `README.md`.

- [ ] Demo tallies for season 4; the browser test reads a row, sorts, opens a bio and steps back an episode.
- [ ] README: the Scores tab and the 22 MB download.

## Task 5: Review and preview

- [ ] web-design-guidelines and modern-web-guidance (sortable table) on the new UI; review the branch diff by hand (a forked review from the vault folder sees no diff); private-string scan.
- [ ] Preview on invented data, screenshots at phone width, check no sideways scrolling at 360 px, stop the unit, then ask before `./deploy.sh`.
