# Current-season update: design

A light update for the season that is airing, and correct behaviour while its data is still arriving.

## Problem

The app treats the last episode in the data as the finale. For an airing season that offers "Mark season watched" early and never shows who left in the latest episode. The only way to get new data is a full refresh of every season.

## Airing or complete

A season is **complete** when its survivoR data names a winner ("Sole Survivor" in the castaways result), otherwise **open**. The import records this in `episode_data_status.complete`: 1, 0, or NULL for rows written before this build. NULL behaves as before, so nothing changes until the season is imported again.

## Open seasons

- Finishing the last episode in the data is not the end: no "That was the last episode", no "Mark season watched".
- The saved position may run ahead of the data: up to three episodes past the last one can be marked finished (position <= last + 4). Beyond that the request is refused (422).
- While the user is ahead, roster, story and scores responses carry `waiting: {"through": L}` (L = last episode in the data) and the screen says "Episode L+1 results aren't in yet. Showing through episode L." Otherwise `waiting` is null. The number of the last episode is sent in no other case.
- The latest exit is visible once that episode is finished. If the data has no rows for the following episode yet, the castaways file's exit (voted, quit, medical) for the last episode is used.
- When the data completes a season, a position past the end reads as finished: the roster response carries `finished: true` and the screen offers "Mark season watched".

Complete seasons behave as they do now.

## The update

Target: the newest season that has episode data, even if a later cast is already listed. If it is complete, the next season is the target (looked for on the wiki if not yet listed), and the complete one is still re-imported when the files change, because its last results can arrive after the winner is named. A target with no cast is read again even if nothing changed.

An open season's episodes end where its challenge, vote and who-remains rows do, since the episode list can run ahead of them.

1. Ask survivoR whether any of the six files changed (HEAD, compare the ETag with the one stored at the last import). Nothing is downloaded.
2. Unchanged, and not forced: stop. No wiki request.
3. Otherwise read that one season from the wiki (page, cast, new photos).
4. Download the data files and import, if they changed or the cast changed. Store the ETags.

A failure in either step is reported without names and leaves earlier data in place.

- **Daily check:** the server runs the update five minutes after start and then every 24 hours, not forced. It shares the single refresh slot with the manual buttons: if it finds the slot busy it retries in an hour, a button pressed while it runs says an update is already running, and it does nothing on an install with no seasons.
- **"Update current season" button** (settings): the same, forced, so the wiki season is always re-read.
- **Refresh data** stays as the full rebuild and also stores the ETags.

## API

- `POST /api/refresh/current` (JSON content type required, 409 if a refresh is running).
- `GET /api/refresh/status` adds `current`: `{season, through, checked_at}` for an open season, else null.

## Screen

- Settings: the button, progress, a one-line result, and "Season N data runs through episode L. Last checked <date>."
- Who's who: the waiting line above the tabs' content; the episode bar says "Shows everything through episode L" while waiting.
- A refused episode number says "That episode isn't available yet. Check the number, or update the season in settings."

## Testing (written first, invented data)

Importer: complete flag; latest-exit rule with and without following-episode rows. Positions: open, complete, NULL, ahead, limit, completion while ahead. Update: unchanged files make no wiki or download call; forced; new season; completed season; download failure. Daily loop with a fake clock. Screen: waiting line, no early finale, finished offer, button and status lines.

## Trade-offs

- survivoR ships all seasons in one file per kind, so a changed day still downloads about 22 MB; the saving is in unchanged days and in not re-reading the other seasons from the wiki.
- The wiki's own delay is not handled beyond the daily retry: cast and photos appear when the wiki has them.
