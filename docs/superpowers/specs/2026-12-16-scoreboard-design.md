# Scoreboard: design

Build 3 of the episode companion. Builds on the saved episode (build 1) and the Story tab with challenge winners (build 2). Build 4 (play along) gets its own spec.

## Goal

A **Scores** tab in the Who's who dialog: one sortable table of every player in the season, counting only the episodes you have finished.

## Scope

In:
- A third tab, Cast / Story / Scores. The episode bar, saved position and Finished button are shared.
- Four numbers per player: individual immunity wins, individual reward wins, votes against, right votes.
- Sort by any column or by name.

Out:
- Tribe and team wins (they are in the Story tab).
- Who voted for whom, idols and advantages, jury votes, confessionals.
- Seasons not in progress. Comparing seasons.

## Counting rules

All counts use episodes 1 to N-1 for saved episode N.

- **Immunity, Reward:** individual wins only (`won_individual_immunity`, `won_individual_reward`), at most one of each per challenge.
- **Votes against:** every first-round vote naming the player, including votes an idol cancelled. Revotes are not counted.
- **Right votes:** shown as "3/4". A tribal council is one group of (episode, `sog_id`, person who left); the row's `tribe` is the voter's own, so grouping by it would split a joint council. It counts when someone left it and at least one vote named that person, so fire challenges, rock draws and quits do not count. A player's vote at a counted tribal is their last cast vote there; it is right when it names the person who left. With an extra vote in that last round, one right vote is enough. A player who cast no vote is not counted for that tribal.

## Principles

- Nothing from episode N or later is sent to the browser.
- Only `spoiler.py` reads the new table; `db.py` creates it; `episodes.py` only writes. The boundary test covers it.
- Only totals per episode are stored. Individual votes are read at import and not kept.
- Invented names only in code, tests, docs and screenshots.

## Data model

One new table:

```
player_tallies(season_number, episode, appearance_id,
               immunity_wins, reward_wins, votes_against, right_votes, counted_votes)
```

Primary key (season_number, episode, appearance_id); all five counts are non-negative integers, default 0. A row exists only where at least one count is above zero. Season and appearance deletes cascade. Scores are the sum of rows with `episode < N`.

## Import (extends `episodes.import_season`)

- Adds `vote_history` to the downloaded files (about 3 MB, 22 MB for the whole download).
- Wins come from `challenge_results`, votes from `vote_history` (`castaway_id` is the voter, `vote_id` the target, `voted_out_id` who left, `vote_order` the round).
- Rows for players that could not be matched are skipped; the season is already marked `incomplete`.
- Re-importing a season rewrites its rows. A season is all-or-nothing, as before.

## API

`GET /api/seasons/{number}/scores` returns `{episode, data, tallied, players}`.

- Same refusals as the other endpoints: 404 unknown season, 409 unless in progress. `no-store`.
- `data` is `ready`, `incomplete` or `missing`; `players` is empty unless ready.
- `tallied` is false when the season has no tally rows at all, which means the database predates this build.
- Each player is the roster item (without a tribe) plus `immunity`, `reward`, `votes_against`, `right`, `counted`, and `left_episode` (null while in the game). Players arrive sorted by name.

## Screen

- A table with columns Player, Immunity, Reward, Votes, Right. The player cell has a small face and the name, and opens the bio sheet without previous/next.
- Default order: immunity wins, then reward wins, then name. Tapping a column heading sorts by it, highest first; Player sorts A to Z. Right sorts by share of right votes, then by number right; players with no counted tribal sort last. The sorted column is marked with `aria-sort` and an arrow.
- Players who are out form a second group below those still in, greyed, with "Ep N". Sorting applies inside each group.
- Numbers use tabular figures and zeros are dimmed. An info icon beside the Player heading (labelled "What the columns mean") opens a pop-up explaining each column; Escape or a tap outside closes only the pop-up.
- At episode 1: "No scores yet. Finish episode 1 to start the board."
- `tallied` false past episode 1: "Scores aren't available yet. Open settings and press Refresh data."
- Missing or incomplete data shows the Cast tab's notice. A failed load shows "Could not load the scores" with Try again, and Finished stays disabled.
- Fits a 360 px wide screen without sideways scrolling. Tap targets at least 44 px.

## Testing (written first, invented data only)

- **Importer:** individual wins only; first-round votes against, cancelled ones included, revotes excluded; right and counted across a revote, a fire challenge, a rock draw, an extra vote and two tribals in one episode; importing twice gives the same rows.
- **Scores logic:** totals stop at N-1; out players carry `left_episode`; `tallied` false with no rows; unknown season, season not in progress and missing data.
- **Boundary:** only `spoiler.py` reads the table.
- **Screen:** default order, each sort, the out group, empty and notice states, a face opening the bio, tab keyboard handling across three tabs.
- **End to end:** the demo season gets tallies and the walk checks the board before and after going back an episode.

## Rollout

Deploy after a preview on the invented demo season, then press Refresh data once.

## Accepted trade-offs

- Because individual votes are not stored, a later build that shows who voted for whom would need to extend the import.
- A player who left and returned is listed as in the game, with totals across both stints.
- Counts follow survivoR; where it differs from the broadcast, the board does too.
