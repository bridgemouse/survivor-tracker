# Play along: plan

Spec: `docs/superpowers/specs/2026-12-17-play-along-design.md`. Test first; inline.

1. **Tables** (`db.py`): `picks`, `manual_episodes`, `manual_results`, `episode_reached`.
2. **Spoiler layer** (`spoiler.py`): `set_episode` records the furthest episode reached; the roster leaves out people tapped as gone; `voting_board`, `has_official` and `official_outcomes(before)` for the game.
3. **Game rules** (`game.py`): board payload, vote, result, scoring. `tests/test_game.py`.
4. **API**: three routes. `tests/test_game_api.py`.
5. **Screens**: `PicksPanel`, `VoteForm`, `Ballot`, `Scoreboard`; a fourth tab in `ShowScreen`. Tests beside each.
6. **Browser test**: two people vote, the vote is sealed, finishing scores it.
7. **Check**: all suites, web-design-guidelines and code review, screenshots.
