# Households and viewers: design

2026-12-17

## Goal

Let a few trusted people use one copy of the app, each household with its own watched list, without passwords or sign-up.

## Who can reach it

Only people already on the owner's private network (Tailscale). The app is not exposed to the internet. Picking a name is identification, not security: anyone who can reach the app can pick any name.

## Words

- **Viewer:** someone who uses the app. The `people` table already means castaways, so this is a separate `viewers` table.
- **Household:** viewers who watch together. It owns a watched list and the episode positions. Picks (next build) belong to a viewer.
- **First household:** household 1. It takes over the existing watched list and is the admin household.

## First visit

A full-screen "Who are you?" page, shown whenever the device has no remembered viewer.

- Existing names, grouped by household. Tapping one signs the device in as that viewer.
- "I'm new": type a name, then choose "Start my own list" or "Watch with <names>".
- While no viewer exists yet, there is only the name box, and that viewer joins the first household.
- Names are 1 to 24 characters after trimming, and unique ignoring case. A taken name says: "That name is taken. If it's you, tap it above."

The choice is kept in a cookie (`HttpOnly`, `SameSite=Lax`, one year, renewed on each visit). The app is served over plain http on some devices, so the cookie is not marked `Secure`.

## Settings

- Shows who you are and who you watch with.
- **Switch person** forgets this device's viewer and returns to "Who are you?".
- First household only: the two data update buttons, and a list of viewers with **Remove**.
  - You cannot remove yourself, and nobody can remove the owner (the first person to arrive), so the first household is never empty.
  - Removing the last viewer of a household also deletes that household's watched list and positions. The confirm says so.
- Moving a viewer between households is not part of this build (remove and add again).

## Server

New tables `households` and `viewers`. `watch_status` and `episode_position` gain `household_id`, with primary key `(household_id, season_number)`. A missing `watch_status` row means unwatched, so a new household starts with everything unwatched and no rows.

Every read that is gated on what has been watched takes the household: season list, season detail, search, roads, bio, photo, who's who, story, scores, and setting the episode. `spoiler.py` stays the only reader of results.

Every `/api/` route needs a viewer, except:

- `GET /healthz`
- `GET /api/session`: who this device is (or nobody) and the names to choose from
- `POST /api/session`: pick an existing viewer, or create one
- `DELETE /api/session`: Switch person

Removing a viewer is `DELETE /api/viewers/{id}`.

Without a viewer the answer is 401, and the app shows "Who are you?". Changes must be sent as `application/json`, as refresh already requires.

The refresh routes and removing a viewer answer 403 outside the first household. The daily check the server runs itself is unaffected.

Images under `/img/` stay open: their names are random and they are only reachable through gated answers.

## Claude tools and command line

The MCP server has no cookie. It sends the header `X-Household: 1`, the only value accepted, and so keeps working on the first household only. `set-status` on the command line takes `--household`, default 1.

## Moving the existing data

On start, if `watch_status` has no `household_id`:

1. Copy the database to `survivor.db.before-households`.
2. In one transaction, create the first household and rebuild the two tables with every existing row assigned to it.

If it fails, nothing changes and the app does not start. Running it again after success does nothing.

The first person to open the app after the update claims the existing list, so the owner opens it before inviting anyone.

## Testing

- The existing data survives the move: same statuses, same positions.
- Two households: what one has watched never shows results to the other, on every gated route.
- Routes refuse without a viewer, and admin routes refuse other households.
- First visit, adding, picking, switching and removing, in unit and browser tests.
- Invented names and seasons only.

## Not in this build

Play along, passwords, invite links, public hosting, per-viewer watched lists, renaming.

## After the build

Adding a Tailscale access rule so others can reach the app is a separate step on the owner's network, done only with the owner's say-so.
