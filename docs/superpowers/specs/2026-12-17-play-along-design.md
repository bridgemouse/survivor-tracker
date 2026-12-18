# Play along: design

2026-12-17. Mockups: canvas page "Play along".

## Goal

People in a household vote before each episode on who wins immunity and who goes home, and keep a score against each other.

## Picks tab

A fourth tab on the show screen, with two views: **This episode** and **Score**.

### Voting

- Immunity: a tribe, or one player ("One player won instead"). A tribe is the first choice while there is more than one.
- Going home: one player still in the game, shown in tribe groups.
- The two calls are written on a parchment slip with **Lock in my vote**.
- A vote can be changed until everyone in the household has locked, or the episode is finished.
- Other people's votes are sealed until everyone in the household has locked, or the episode is finished.

### Which episodes are open

Only the episode the household is about to watch, and only if it has never been finished. Stepping back to an earlier episode does not reopen voting.

### What happened

- When the official results for the episode are in the app, finishing the episode scores it. There is nothing to type.
- When they are not, anyone in the household can tap them in: immunity (tribes or players, more than one allowed) and who went home (none, one or more). Saving also finishes the episode.
- Tapped results belong to the household that tapped them. They can be corrected until the official ones arrive, which replace them.
- Someone tapped as gone drops off that household's lists for later episodes, until the official data covers that episode.

Official results for an episode count as "in" once the data has that episode and records an immunity win or an exit in it.

## Score

1 point for each correct call. A torch per episode per person: tall for both right, small for one, unlit for none. Under it, each finished episode, newest first: what happened, and each person's calls. An episode still waiting for results says so and offers to tap them in.

The score covers episodes before the one the household is on, like every other view.

## Server

New tables: `picks`, `manual_episodes`, `manual_results`, `episode_reached`. `spoiler.py` stays the only reader of the official event tables. New module `game.py` holds votes and scoring.

- `GET /api/seasons/{n}/game`
- `PUT /api/seasons/{n}/vote` (needs a signed-in person)
- `PUT /api/seasons/{n}/result`

All are gated like the other episode views: season in progress for the asking household, and not locked.

## Testing

No vote, result or name of an episode not yet finished appears in any answer. Another household's votes and tapped results never appear. Invented data only.

## Not in this build

The score of a season already marked watched (kept, not shown), households against each other, reward challenges, odds-based points.
