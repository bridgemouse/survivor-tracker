# Episode tracking and who's who: design

Build 1 of the episode companion. Later builds (story so far, scoreboard, play along) get their own specs.

## Goal

Pick the episode you are about to watch in a season marked "watching". A who's who screen shows the cast as of that point: who is on which tribe, and who is out. It shows everything through the previous episode and nothing from the episode you are on or later.

## Scope

In:
- A saved episode position per in-progress season, shared by everyone using the app.
- A who's who screen: faces grouped by current tribe, people who are out greyed in their own row with the episode they left.
- Episode data (exits, tribe changes) fetched during Refresh data from survivoR (MIT, public JSON files) and stored in the app's own database.

Out (later builds): story so far, scoreboard, play along, user accounts, reward and immunity results, episode titles.

## Principles

- The repository holds code only. All data is fetched by the live app on Refresh and lives in the `survivor-data` volume. Nothing from survivoR is committed, and test fixtures are invented.
- Spoilers are enforced on the server. The client cannot ask for data past the saved position.
- Nothing is marked watched automatically.

## Data model

New tables, created in `db.init`:

- `episodes(season_number, number)`: the episodes that exist. Used for validation only. The count is never sent to the client.
- `roster_events(appearance_id, episode, kind, seq)`: `kind` is `out` or `back`. Returnees have several rows.
- `tribe_events(appearance_id, episode, tribe_key)`: one row per tribe change. A swap or the merge is a tribe change. `episode` is the first episode the person is on that tribe.
- `episode_position(season_number, episode, updated_at)`: the episode about to be watched.
- `episode_data_status(season_number, state)`: `ready` or `incomplete` (some players could not be matched).

Roster at episode N: for each person, the last `roster_events` row with `episode < N` decides in or out (default in), and the last `tribe_events` row with `episode < N` decides the tribe. The tribe of anyone who has not yet appeared in `tribe_events` is their starting tribe.

## Import (runs after the wiki scrape in `scrape.run_default`)

1. Download survivoR's castaways, boot mapping, tribe mapping and episodes JSON (US version only, about 8 MB) from the `master` branch with `httpx` and a generic user agent. Vote history is not needed.
2. Match each survivoR castaway to an `appearances` row for that season: normalised name first, then close names within the same season, with age as a tie-break. Anyone unmatched makes the season `incomplete`. Unmatched counts appear in the refresh summary, with no names.
3. Exits: boot mapping has one row per castaway per episode with a game status. A person is in the game for the episodes where the status is "In the game" or "Returned". An unbroken stretch of those episodes ends with an `out` event on its last episode, and a later stretch starts with a `back` event on its first episode, which covers returnees. A stretch that runs to the last aired episode has no `out` event, so finalists and anyone still playing in an airing season are never shown out. This also gets the three quit and medical exits right: the castaways file files them one episode early (3 of 16 checked cases) but boot mapping's last in-game episode was correct in all three, so no "one episode later" correction is needed. The castaways file is used only for matching names and ages. Someone with no in-game rows is out after episode 1.
4. Tribes: for each castaway, in day order, every change of tribe is a `tribe_events` row on the first episode of the new tribe (the first tribe is recorded as episode 0). Rows for Edge of Extinction, Redemption Island and Exile Island, or with no tribe, are skipped. survivoR tribe names are matched to the `tribes` rows the wiki scrape created, ignoring case and punctuation. A tribe with no match gets a new `tribes` row with a colour from a small fixed palette, in order. (survivoR's separate tribe-colours file is not used in this build.)
5. Replace the season's event rows in one transaction. A failed import leaves the wiki data and the previous events untouched, and reports a name-free reason through `describe_error`.

Episode titles are never imported.

## Spoiler boundary

- `spoiler.py` is the only module that reads the new tables, as it is for `placements`. `db.py` creates them and clears the position row, and `episodes.py` only deletes and inserts. A test fails if any other module's SQL touches them, or if `episodes.py` selects from them.
- The who's who payload uses the existing person shape plus `tribe` and, for people who are out, `left_episode`. It contains no finish positions or outcome words, and `test_spoiler.leaks` covers it.
- Seasons that are not in progress get a refusal from both endpoints.

## API

- `GET /api/seasons/{n}/whos-who`: `{episode, tribes: [{name, color, text_color, members}], out: [...], data: "ready" | "incomplete" | "missing"}` at the saved position.
- `PUT /api/seasons/{n}/episode` with `{episode, confirm?}`:
  - Back any distance: allowed.
  - Forward by one: allowed.
  - Forward by more than one: refused unless `confirm` is true.
  - An episode that does not exist: refused with a generic message.
  - Asking for the episode after the last one means "finished the last episode": the position stays on the last episode and the response says `season_complete: true`.
  - A season with no ready episode data is refused.
- Marking a season in progress sets the position to 1. Marking it unwatched deletes the position row.

## Screen

Layout A from the design canvas (faces by tribe).

- A "Who's who" button under the season tabs in Now watching opens a full-height dialog built with `useDialog`, like All seasons and the bio sheet.
- Header: season title and an episode control with arrows, the label "Episode N" and the line "Shows everything through episode N-1". Tapping the label opens the list of earlier episodes and a "Skip ahead" box that asks for confirmation.
- Body: a heading per tribe with its colour and a count, a row of first-name faces, then "Out of the game" with greyed faces and "Ep N".
- Footer: "Finished episode N". It saves, then reloads. On failure it keeps the old state and offers a retry.
- Tapping a face opens the existing bio sheet, stepping through everyone shown.
- After the last episode: "Mark season watched". Tapping it is the confirmation.
- The screen is kept awake while the dialog is open (Wake Lock, feature-detected, released on close). It needs https.
- The new screen fixes the earlier UI checklist items in its own code: image width and height, `overscroll-behavior: contain` on the body, `touch-action: manipulation`, curly apostrophes, errors that say what to do next.

## Edge cases

- Episode 1: starting tribes, nobody out.
- Merge: one tribe heading. A returnee reappears in a tribe.
- `incomplete` or `missing` data: a notice, a disabled button, the normal cast strip stays.
- Two people using the app share one position.

## Testing (written first)

- pytest: roster replay (swap, merge, returnee, the non-vote delay), gate and PUT rules, no data from the current or later episodes in any payload, importer and matcher on an invented survivoR-shaped fixture, a failed import leaving earlier data intact, the module-boundary test.
- vitest: stepper, episode list, confirm, grouping, out row, bio sheet stepping.
- Playwright against the invented demo database: open from Now watching, finish an episode, step back, skip ahead with confirm, finish the last episode and mark watched.
- `scripts/make_demo_db.py` gains invented episode events, which also feed the README screenshots.

## Rollout

1. Preview on invented demo data.
2. Deploy on approval.
3. Press Refresh once on the live app.
4. Check one season's roster at the episode in progress.

README: replace "Tribe swaps and merges are never stored". `THIRD_PARTY.md`: add survivoR's MIT notice.

## Accepted trade-offs

- Probing "Skip ahead" can reveal how many episodes a season has, nothing more.
- The shared position means one person moving ahead moves it for both.
- A season with unmatched players shows no roster until the matcher handles them.
- Seasons already marked in progress before this ships have no saved position and start at episode 1. Use "Skip ahead" once to catch up.
