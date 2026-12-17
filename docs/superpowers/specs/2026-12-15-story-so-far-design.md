# Story so far: design

Build 2 of the episode companion. Builds 3 (scoreboard) and 4 (play along) get their own specs. Builds on the episode position and survivoR import from build 1 (`2026-12-15-episode-whos-who-design.md`).

## Goal

A second tab in the Who's who dialog that lists what happened in each episode you have finished: who left and how, tribe swaps, the merge, and players coming back. It shows episodes 1 to N-1 for the saved episode N and nothing from N or later.

## Scope

In:
- A Cast / Story tab pair in the Who's who dialog. The episode bar, the "Finished episode N" button and the saved position are shared.
- One entry per finished episode, newest first, with items of five kinds: exit, return, swap, merge, single move.
- How a player left: voted, quit, medical, or other.

Out (separate builds, or never):
- Challenge winners, immunity, reward, votes cast, vote counts, jury (build 3 and 4).
- Episode titles or summaries (not imported).
- Per-person timelines, search, or a log for seasons not in progress.

## Principles

- Nothing from episode N or later is ever sent to the browser. The server builds the list, as it does for the roster.
- Only `spoiler.py` reads the event tables; `db.py` creates them; `episodes.py` only writes. The existing boundary test covers the new columns.
- No new download. Exit type comes from the castaways file that build 1 already fetches. Result text is read at import and discarded; no placement or order number is stored.
- Everything works without the new columns: an old database renders "left" entries and no merge until the next Refresh.

## Data model

Two nullable additions to existing tables, added by `db.init` with an idempotent migration (`ALTER TABLE ... ADD COLUMN` only when the column is missing):

- `roster_events.how TEXT CHECK (how IS NULL OR how IN ('voted','quit','medical','other'))`. Set on `out` rows only.
- `tribe_events.merged INTEGER NOT NULL DEFAULT 0`. 1 when the tribe survivoR lists for that move has status "Merged".

No other tables. Entries are derived at read time from `roster_events`, `tribe_events`, `tribes`, `appearances` and `people`.

## Import (extends `episodes.import_season`)

- **Exit type.** From the castaways row's `result` text: "voted out" (any ordinal) gives `voted`, "Quit" gives `quit`, "Medically evacuated" gives `medical`, any other non-empty text for a player who left gives `other`. The text is matched, never stored.
- **Players who left more than once** (Redemption Island, Edge of Extinction, returns): the file keeps only the last exit, so only the player's last `out` event gets a `how`. Earlier ones stay NULL and read as "left".
- **Players who finish the season** have no `out` event and are not touched.
- **Merge flag.** When writing `tribe_events`, `merged` is 1 if that tribe_mapping row's `tribe_status` is "Merged", else 0. A missing status gives 0.
- Unrecognized or missing result text leaves `how` NULL. It never changes the season's data state.
- Re-importing a season rewrites its rows, so a second Refresh fills the new columns on old data.

## Entries

For each episode E with 1 <= E < N, in descending order, include an entry if it has any items. Items in this order:

1. **Merge.** A tribe event on E with `merged` = 1. One item per episode: the tribe (name, colour) and the number of players who moved to it.
2. **Swap.** Tribe events on E with `merged` = 0 and at least two players: grouped by new tribe, each with the players who moved.
3. **Single move.** Exactly one such player on E: the person and the tribe they joined.
4. **Exit.** `out` events on E: the person and `how`, sorted by name.
5. **Return.** `back` events on E: the person, sorted by name.

Episode 0 tribe events (the starting tribes) are never entries. Only the first episode that has merged tribe events is the merge; a later merged move (for example a returning player joining the merged tribe) is an ordinary move. A player who returns on E is not also listed as a move or a swap member on E. A person is the same item the roster uses (without a tribe), so the bio sheet works unchanged.

## Spoiler boundary

- Items come only from events with episode < N. N is the saved position, as for the roster.
- The existing rules hold: only in-progress seasons (409 otherwise), 404 for an unknown season, empty result for missing or incomplete data.
- Nothing about votes, challenges or placement is read or sent.

## API

`GET /api/seasons/{number}/story` returns `{episode, data, entries}` where `data` is `ready`, `incomplete` or `missing` (entries empty unless ready), and each entry is `{episode, items}` with items shaped as:

- `{kind: "exit", person, how}` with `how` one of voted, quit, medical, other, or null
- `{kind: "return", person}`
- `{kind: "swap", tribes: [{name, color, text_color, members}]}`
- `{kind: "merge", tribe: {name, color, text_color}, count}`
- `{kind: "move", person, tribe: {name, color, text_color}}`

Sent with `Cache-Control: no-store`. Position changes keep using `PUT /api/seasons/{number}/episode`.

## Screen

- A tab pair (Cast, Story) under the episode bar, as a `tablist`. Cast is the default and the open tab is kept while the dialog is open.
- Story tab: a list with a heading per episode ("Episode 3") and one line per item: "Pru Quill voted out", "Ina Joss quit", "Mae Nox left the game (medical)", "Tribes swapped" with the moved players grouped by tribe, "The merge: Rakau, 9 players", "Ola Pym returned", "Kit Lowe joined Tala". Names are full names. Wording by `how`: voted gives "voted out", quit gives "quit", medical gives "left the game (medical)", and other or null gives "left".
- Names come with small faces; tapping one opens the bio sheet without the previous/next arrows.
- Episode 1 says "Nothing yet. Finish episode 1 to see what happened."
- Missing or incomplete data shows the Cast tab's notice.
- The story reloads when the position changes. The polite live region announces the entry count with the episode.
- A failed story load shows "Could not load the story" with a Try again button and Finished stays disabled, like the Cast tab. A failed save keeps its own message.
- Plain sentence case, no emoji, tap targets at least 44 px, reduced motion respected.

## Testing (written first, invented data only)

- **Importer:** result strings map to voted, quit, medical and other; a player who left twice gets `how` only on the last exit; `merged` is set only for "Merged" tribes; importing twice gives the same rows; missing result text leaves `how` NULL and the season `ready`.
- **Migration:** a database created before this build gains both columns and keeps its rows.
- **Story logic:** entries stop at N-1; swap versus single move; merge detection; returns; finalists never appear as exits; newest first; unknown season, season not in progress and missing data each give the right response; the API never contains episode N or later.
- **Boundary:** only `spoiler.py` reads the tables (existing test).
- **Screen:** tab switch, each item kind, empty state, load failure with retry, a face opening the bio sheet, the live region.
- **End to end:** the demo season gets a merge, a return and a quit added, and the spec walks the Story tab as the position advances.

## Rollout

- Deploy as before, after a preview on the invented demo season. Press Refresh data once to fill `how` and `merged` on existing seasons.
- Public repo: invented names only in code, tests, docs and screenshots.

## Accepted trade-offs

- Earlier exits of a player who left more than once show as plain "left", because the data does not say how.
- A merge is detected from survivoR's tribe status; a season where that status is missing shows no merge entry.
- No vote counts or challenge results here; they are held for builds 3 and 4.

## Amendment: challenge winners

Added after the first version shipped. It replaces "Challenge winners, immunity, reward" in the Out list and "no new download" under Principles.

- **Source:** one more survivoR file, `challenge_results` (US rows, about 11 MB, 19 MB for the whole download).
- **Data:** a new table `challenge_wins(season_number, episode, prize, tribe_key, appearance_id)`; `prize` is `immunity` or `reward`, and exactly one of `tribe_key` and `appearance_id` is set. A tribe's win is stored once for the tribe. A team's or one player's win is stored per player.
- **Left out:** duels on Redemption Island and Edge of Extinction, and players only chosen to share a reward.
- **Item:** `{kind: "challenge", prize: "reward"|"immunity"|"both", tribes, people}`. `both` is used when the same side won both prizes in an episode. Items sit after swaps and the merge and before exits, reward first.
- **Screen:** "Moku won reward", "Moku and Tala won immunity", "Gia Hart won immunity", or "Reward won by" above the players.
- **Boundary:** as for every other event, only episodes before the saved one, read only by `spoiler.py`.
- **Old data:** no rows until the next Refresh, so the story reads as it did before.
