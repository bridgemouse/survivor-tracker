# Record book

Ranked records from the survivoR data, behind the app's spoiler rule.

## Spoilers

- Spoiler protection is on every time the record book opens. With it on, only seasons the household has marked
  watched count; the season being watched is left out.
- Turning it off needs a signed-in person and a warning ("Show spoilers?") that names the cost. It counts every
  season. Turning it back on needs no warning. The choice is not remembered.
- `spoiler.record_data(conn, household, reveal)` is the only reader of the event tables and placements; `records.py`
  only ranks what it is given. The Claude tools and the CLI have no person and cannot ask for spoilers off.

## Delivery 1: players and votes (from tallies already imported)

Players, over every counted season: most individual immunity wins (career and in one season), most individual reward
wins, most votes received, most correct votes, best and lowest vote accuracy (at least 15 counted votes), most seasons
played. Votes: most votes against in one episode (and whether they went home, or stayed), most votes received in one
season, most correct votes in one season, winners who took the most votes, most votes cast without a wrong one.

Lists show the top five with "See all" up to 25 plus anyone tied with the last, never more than 50. Ties share a rank.
A tap on a name opens their bio on the season of the record, or their latest counted season for a career record.

## Where

`GET /api/records?spoilers=on|off`. A "Record book" card on the home screen, under the household score, links to
`#records`, a full screen with Players and Votes tabs.

## Delivery 2: finales (from survivoR's jury_votes)

The importer stores each juror's vote for each finalist (`jury_votes`). Finales tab: biggest win at the final tribal
council, the closest (a tie included), winners of every jury vote, most jury votes in one final and without winning,
most over a career, most finals with none, and how often a juror backed the winner (at least three juries). They count
the same seasons as the rest, so with protection on a season's jury is told only once it is watched.

## Later

Season records (`season_summary`, `viewers`,
`confessionals`) and advantage records (`advantage_details`, `advantage_movement`).
