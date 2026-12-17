# Current-Season Update Implementation Plan

> Executed inline with superpowers:executing-plans and superpowers:test-driven-development: each task writes tests, watches them fail, then writes code.

**Goal:** An airing season is never treated as finished, and it can be updated on its own, by hand or daily.

**Spec:** `docs/superpowers/specs/2026-12-16-current-season-design.md`

**Rules:** branch `current-season`; invented names only; commit, push and deploy only when the user says so.

## Task 1: Completeness and the latest exit
`db.py` (`episode_data_status.complete INTEGER`, nullable, added by `NEW_COLUMNS`), `episodes.py` (`import_season` sets it; latest-exit rule). Tests in `tests/test_episodes_import.py`.

## Task 2: Positions for an open season
`spoiler.py`: `_season_data(conn, n) -> (state, complete, last)`; `set_episode` limits and no early completion; `_position` clamps a finished season; `waiting` on roster, story and scores; `finished` on the roster. Tests in `tests/test_airing.py`.

## Task 3: The update
`episodes.py`: `current_etags(client)`. `current.py` (new): `update_current(conn, wiki, meta, images_dir, force, client, progress)` returning `{mode, season, through, changed}`. `refresh.py`: `RefreshJob.start(runner=None)`, `run_daily(start, stop, first, every)`. `api.py`: `POST /api/refresh/current`, `current` in the status, `app.state.check_current`. `cli.py`: start the daily thread in `serve`. Tests in `tests/test_current.py`, `tests/test_refresh.py`, `tests/test_api.py`.

## Task 4: Screen
`api.js`, `RefreshPanel.jsx`, `WhosWho.jsx`, `EpisodeBar.jsx`, styles. Tests beside each component.

## Task 5: Docs, review, preview
README; web-design-guidelines; code-review on the repo path; verification-before-completion; preview with the demo season marked open; ask before deploy.
