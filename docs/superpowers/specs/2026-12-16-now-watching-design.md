# Now watching: cards and a full-screen show

Approved from the design canvas: direction B (home cards opening a full-screen show), compact cards.

## Home

One card per in-progress season, stacked, in season order.

- Logo, title and "N left" on one line (the count at the right), then up to four faces of players still in (decorative), and a gold text link "Episode E", which is the only place the card names the episode. The whole card is clickable through that link.
- A thin strip along the bottom shows how many are left on each tribe, in tribe colours. Hidden when the season is over or nobody has a tribe.
- No "Finished episode" button: one stray tap would remove whoever just left.
- Locked season: "Cast stays hidden until you mark it watched.", no link, no request for its roster.
- Missing or incomplete episode data: "Episode data isn't available yet", link "Open".
- Notes get their own small line, only when there is one. Ahead of the data: "Results to come".
- Season ended while ahead: "Ready to mark watched".
- A failed request: "Could not load this season", link "Open".
- Cards re-read their data after the show is closed.

The "Who's who" button, the season tabs and the home cast strip are removed. Season cards in the list keep their side-scrolling strips.

## Show screen

The former Who's who dialog, full screen: back button ("Back to home") and title, episode bar, waiting line, content, "Finished episode N", and a bottom tab bar Cast / Story / Scores (room for a fourth).

- The last tab used is remembered on the device (`localStorage`; Cast if unavailable).
- The open show is in the address as `#watch/N`. Browser and phone back close it. Reloading reopens it. A link to a season that is not being watched, or is locked, is cleared and the home screen shows.
- The page title names the show while open.
- Bio sheet, votes prompt, wake lock, keyboard and focus behaviour are unchanged.

## Server

The roster, story, scores and episode endpoints refuse a locked season (409, `locked`). Before this, they answered for a season such as 40 if it was set to in progress, although the screen hid the button.

## Testing (written first)

Locked refusal. Card states. Open, back button, browser back, direct address, bad address, re-read after close. Tab memory and tab bar. Existing screen tests move to the new names. Browser walk on the demo season, including back and reload.
