# Households and viewers: plan

Spec: `docs/superpowers/specs/2026-12-17-households-design.md`. Test first at every step; run inline.

## 1. Data (`db.py`, new `viewers.py`)

- Tables `households(id, created_at)` and `viewers(id, household_id, name unique ignoring case, created_at)`.
- `watch_status` and `episode_position` keyed by `(household_id, season_number)`.
- `init` backs an old database up to `<db>.before-households`, then rebuilds the two tables in one transaction.
- `db.set_status(conn, season, status, household=1)`.
- `viewers.households(conn)`, `viewers.get(conn, id)`, `viewers.add(conn, name, join)`, `viewers.remove(conn, id)`.
- Tests: `tests/test_households_db.py`.

## 2. Spoiler rules (`spoiler.py`)

- Every gated function takes `household` as a required second argument, so a missed caller fails loudly.
- Watched state is joined through one helper that fills in "unwatched" for missing rows.
- Existing tests pass `1`. New `tests/test_households_spoiler.py`: two households, every gated function.

## 3. API, command line, Claude tools

- Cookie `viewer`; header `X-Household: 1`; otherwise 401. Refresh routes and viewer removal: first household only (403).
- `GET/POST/DELETE /api/session`, `DELETE /api/viewers/{id}`.
- `set-status --household`; MCP client sends the header.
- Tests: `tests/test_session_api.py`, additions to `test_cli.py` and `mcp/test_server.py`.

## 4. Frontend

- `Gate.jsx` (session, "Who are you?", signed-out handling) wraps `App` in `main.jsx`, so `App` tests stay as they are.
- `WhoAreYou.jsx`, a `Session` context, and in Settings: who you are, Switch person, and for the first household the data buttons and the people list.
- Tests beside each component.

## 5. Browser tests and docs

- `scripts/e2e_server.py` seeds one viewer; Playwright starts signed in as them.
- `e2e/households.spec.js`: first visit, new household, separate lists, switch back, remove.
- README: how sharing works and that picking a name is not a password.

## 6. Check

- All suites, build, code review, and a migration dry run on a throwaway copy of an old-shape database.
