# Now Watching Redesign Implementation Plan

> Executed inline with superpowers:executing-plans and superpowers:test-driven-development.

**Spec:** `docs/superpowers/specs/2026-12-16-now-watching-design.md`. Branch `now-watching-cards`. Commit, push and deploy only when the user says so.

1. **Locked seasons refused** in `spoiler._in_progress`. Tests in `tests/test_whos_who.py` and `tests/test_whos_who_api.py`.
2. **Cards:** `ShowCard.jsx` (new), `NowWatching.jsx` reduced to the list of cards. Tests in `NowWatching.test.jsx`.
3. **Route:** `useShowRoute.js` (new): `{number, opened(), close()}` over the `#watch/N` hash; `App.jsx` renders the show screen. Tests in `App.test.jsx`.
4. **Show screen:** rename `WhosWho.jsx` to `ShowScreen.jsx` (and its test); full-screen layout, back button, bottom tab bar with icons, remembered tab.
5. **Styles, browser tests, README.**
6. **Review and preview:** code-review on the repo path, web-design-guidelines, verification; screenshots; ask before deploy.
