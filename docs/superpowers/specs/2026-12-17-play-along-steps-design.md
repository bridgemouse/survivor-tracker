# Play along by step: design

2026-12-17. Replaces the single vote before an episode in `2026-12-17-play-along-design.md`. Mockups: canvas page "Play along, by step".

## Why

The household watches together and wants to play live: pause, vote, resume. So an episode is voted on a step at a time, as each part of the show arrives.

## Steps

An episode starts with two steps, only the first open:

1. **Immunity Challenge**: a tribe, or one player ("One player won instead").
2. **Tribal Council**: who goes home. A player.

A **Reward Challenge** step goes first when someone says there was one. Its choice is a tribe, or a player (a player counts if they were on the winning team).

Each step is its own vote: lock it in, and it can change until everyone in the household has locked it. A step's votes stay sealed until then. The next step opens with **Next**, which either person can press once every open step is read. Nobody is asked who goes home before that.

## Curveballs

A quiet "Curveball?" link under the slip opens a sheet of failsafes, each a switch that can be turned on and off while the episode is current:

- There was a reward challenge: adds the Reward Challenge step, open at once.
- There was a second vote: adds a second Tribal Council after the first.
- Nobody went home: takes the Tribal Council steps away.
- One player won immunity, not a tribe: stays as the link on the step itself.

Switching a step off keeps its votes but they no longer count.

## What happened

As before, only when the official results are not in. The form has Immunity, Who went home, and Reward when the reward step was switched on (or by a link in the form). Saving also finishes the episode and stays in the household.

## Score

One point for each correct vote: reward, immunity, and each Tribal Council (right if that player left in the episode). The torch for an episode is as tall as the number right.

## Server

`votes` replaces `picks`: one row per person, episode and step (`reward`, `immunity`, `tribal`, `tribal2`). `game_episodes` holds each household's curveball switches and which steps are open. `manual_results` gains the `reward` kind. A database with `picks` is moved over on start.

- `GET /api/seasons/{n}/game`
- `PUT /api/seasons/{n}/vote` takes the step and the choice
- `PUT /api/seasons/{n}/steps` sets the curveball switches
- `PUT /api/seasons/{n}/next` opens the next step
- `PUT /api/seasons/{n}/result` also takes the reward winners

Only the episode about to be watched, and one never finished, can be played, as before.

## Not in this build

Stopping someone voting out an immunity winner, reward challenges on the score of past seasons without data, per-step typing of results as you go.
