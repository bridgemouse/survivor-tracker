# Survivor Tracker

A self-hosted, spoiler-safe tracker for the US version of *Survivor*. Keep track of which seasons you have watched and look up any cast without finding out who won.

This is an unofficial fan project. It is not affiliated with or endorsed by CBS, Paramount, or the makers of *Survivor*. See [Content and credits](#content-and-credits).

## Screenshots

<p>
  <img src="docs/screenshots/home.png" width="260" alt="Season list with progress torches, a card for the season being watched and winners of finished seasons">
  <img src="docs/screenshots/show.png" width="260" alt="The screen for a season being watched: who is left on each tribe as of an episode, who is out, and tabs for cast, story and scores">
  <img src="docs/screenshots/season.png" width="260" alt="An opened returnee season with its cast in finish order and starting tribe colours">
  <img src="docs/screenshots/bio.png" width="260" alt="A castaway page with facts, other seasons played and a spoiler warning">
</p>

The names, seasons and artwork in these screenshots are invented demo data.

## Features

- Every US season in one list, each with its logo until you finish it, then its winner.
- A side-scrolling cast for each season, with starting tribes in their colours.
- Player pages with age, birthdate, hometown, career, a full-size photo and the wiki biography.
- "Road to" filters that show what to watch before a returnee season.
- Filters for watch status, era, location and returnee seasons, plus castaway search.
- A "Now watching" card for each season you are in the middle of.
- Households: people who watch together share a watched list, and everyone else has their own.
- Works well on a phone and can be added to the home screen.

## Spoiler safety

Spoiler rules are enforced on the server, so hidden information never reaches the browser.

- Winners and finish order are sent only for seasons marked **Watched**.
- Unwatched casts are grouped by starting tribe.
- Each season you are watching has a card on the home screen that opens its own screen with three tabs. **Cast** shows the players as of the episode you are about to watch: current tribes, and who is out. It shows nothing from that episode or later, and the saved episode is shared by the people in your household. **Story** lists what happened in each episode you have finished: reward and immunity winners, who left and how, tribe swaps, the merge, and players coming back. **Scores** is a sortable table over the same finished episodes: individual immunity and reward wins, votes against, and how often each player voted for the person who left.
- A season whose cast is made up of past winners stays locked until you mark it watched.
- Biographies are hidden section by section until you have seen the seasons they talk about. You can choose to reveal the rest.

Sections written by wiki editors can still hint at things this app cannot detect.

## Quick start

You need Docker with Compose.

```bash
git clone https://github.com/bridgemouse/survivor-tracker.git
cd survivor-tracker
docker compose up -d --build
```

Open `http://localhost:8200`, open **Settings**, and press **Refresh data**. The first run takes about 10 to 15 minutes while it reads the wiki and downloads around a thousand images. The first visit asks who you are: the first name entered owns the watched list and looks after the data. Watched lists are stored in a Docker volume and a refresh never changes them.

Press **Refresh data** again to rebuild everything. For a season that is airing, **Update current season** re-reads only that season, and the server does the same check once a day: it asks survivoR whether anything changed and does nothing if it has not. You can mark an episode finished before its results have arrived (up to three ahead); the screens say what is missing and fill in later.

Refresh also downloads episode data (who left, tribe changes, challenge winners and votes) from [survivoR](https://github.com/doehm/survivoR), about 22 MB. If that step fails, your wiki data is untouched and the refresh summary says so.

## Sharing it

Each device picks a name on its first visit, or adds one, choosing its own watched list or joining someone's. A cookie remembers it; **Switch person** in Settings forgets it. The first household can refresh the data and remove names, except the owner: the first person who arrived.

## Read this before you expose it

There is **no password**. A name only says which list to show: everyone who can reach the app can pick any name, change that list and, through the first household's names, use its admin buttons. Run it on your home network or behind a VPN, for people you trust. Do not put it on the public internet as it stands.

Upgrading from a version without households copies the database to `survivor.db.before-households` first, then gives the existing list to the first person who opens the app.

## Configuration

| Setting | Default | Purpose |
|---|---|---|
| `seasons_meta.yaml` | included | Which seasons count as returnee seasons, and which casts stay locked. Refresh after editing. |
| `SURVIVOR_DATA_DIR` | `data` (`/data` in Docker) | Database and downloaded images |
| `SURVIVOR_META` | `seasons_meta.yaml` | Path to the season settings |
| `SURVIVOR_FRONTEND` | `frontend/dist` | Built web app to serve |

Command line, inside the container or a local install:

```bash
survivor-tracker scrape
survivor-tracker set-status --watched 1,2,3 --in-progress 4   # --household N for another list
```

## Development

Python 3.12 or newer and Node 22.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest

cd frontend && npm ci && npm test && npm run build && cd ..
.venv/bin/survivor-tracker serve
```

For live reload, run `npm run dev` in `frontend` while the server is running.

Browser smoke test, which uses invented demo data and needs no network:

```bash
npm ci && npx playwright install chromium && npx playwright test
```

```
survivor_tracker/   FastAPI app, wiki scraper, spoiler rules (spoiler.py)
frontend/           React and Vite web app
mcp/                Optional MCP server for AI assistants
tests/, e2e/        Python and browser tests
```

## Optional: MCP server

`mcp/server.py` lets an AI assistant that speaks the Model Context Protocol list seasons, set watch status and search castaways. It goes through the same API, so it cannot see outcomes for seasons you have not watched. It works on the first household's list.

```bash
python3 -m venv mcp/.venv && mcp/.venv/bin/pip install -r mcp/requirements.txt
```

Register `mcp/.venv/bin/python mcp/server.py` with your client and set `SURVIVOR_API_URL` if the app is not on `http://localhost:8200`.

## Optional: deploy to another machine

`deploy.sh` copies the project to a Docker host over SSH and rebuilds it. Create an untracked `.env.deploy`:

```bash
DEPLOY_HOST=user@docker-host
DEPLOY_DIR=survivor-tracker
# DEPLOY_SSH_KEY=/path/to/key
```

## Content and credits

**Check the terms before you run a refresh.** The app reads the wiki through its public API, slowly and with an identifying user agent, but Fandom's Terms of Use restrict automated collection of content. Read the [current terms](https://www.fandom.com/terms-of-use) and decide for yourself; you are responsible for how you use it.

- *Survivor*, its logos, photographs and episode content belong to CBS and the show's producers. "Survivor" is their trademark.
- **This repository contains no show artwork, photographs or biographies.** When you run a refresh, your own copy downloads them from the [Survivor Wiki](https://survivor.fandom.com) for personal use.
- Episode data is downloaded at refresh time from [survivoR](https://github.com/doehm/survivoR) (MIT licence). Nothing from it is stored in this repository.
- Wiki text is available under [CC BY-SA](https://www.fandom.com/licensing). Some profile text on the wiki was copied from CBS and is not covered by that licence.
- If you want to run this as a public website, you would need to remove or license the show artwork and profile text, credit the wiki, and add user accounts.

Third-party software and models are listed in [THIRD_PARTY.md](THIRD_PARTY.md).

## License

The code in this repository is released under the [MIT License](LICENSE). The licence does not cover any content downloaded by the app.
