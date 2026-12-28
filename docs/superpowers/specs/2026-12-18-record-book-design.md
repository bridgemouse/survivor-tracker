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

## Delivery 3: seasons and confessionals (survivoR season_summary, viewers, confessionals)

The importer stores each season's numbers (`season_stats`), each episode's viewers and rating (`episode_ratings`) and
confessionals per player per episode (`confessionals`, summed). Players tab gains most confessionals in a season, in an
episode and over a career, and winners with the fewest. Seasons tab: largest and smallest cast, most starting tribes
(three or more), largest jury, most and fewest episodes, most-watched premiere, finale and episodes, highest average
viewers, best and worst rated episodes (at least 50 ratings). A season is a plain row with a season badge; there is
no one to open. Same rule as the rest: only watched seasons count while spoiler protection is on.

## Delivery 4: every vote (survivoR vote_history, already downloaded)

The importer now also keeps each vote of each tribal council (`tribal_votes`: voter, who they voted for, round, who left,
tie, nullified). Votes tab: the per-episode records become per council (most votes against, and staying), and gain the
biggest unanimous vote-out (at least five votes), most rounds of voting in one council (ties and revotes), most tribal
councils attended (career and in one season) and most votes taken at councils and stayed. Until the votes are
imported the older per-episode records stand in.

## Delivery 5: advantages (survivoR advantage_details and advantage_movement)

The importer stores each hidden advantage (`advantages`: what it was) and every event (`advantage_events`: found, played,
passed on, voted out holding it; who it was played for, whether it was needed, votes negated). Advantages tab: most idols
found (career and in a season), most advantages of any kind found, most idols played, played for someone else, plays that
saved someone, most votes negated by one idol and in total, most times voted out holding an advantage, and the seasons
with the most idols found and played. An idol is any hidden immunity idol, half and super included; a find logged twice
is one find. The data starts at season 11.

## Later

Tailscale access rule for other households (a step on the owner's network, with the owner's say-so).
