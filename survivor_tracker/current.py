"""Updating only the season that is airing: one wiki season, and survivoR only when it has changed."""
import json
from pathlib import Path

import httpx

from . import db, episodes, scrape, spoiler
from .refresh import describe_error
from .wiki import WikiClient


def _survivor(call):
    """Run a survivoR request, turning a failure into a name-free refresh error."""
    try:
        return call()
    except httpx.HTTPError as exc:
        raise scrape.ScrapeError(describe_error(exc, "episode data")) from None


def _cast_of(conn, number):
    return {r["person_id"] for r in conn.execute(
        "SELECT person_id FROM appearances WHERE season_number = ?", (number,))}


def status(conn):
    """For the settings line: the airing season and how far its data goes, or None."""
    number = spoiler.newest_imported(conn)
    if number is None:
        return None
    complete, through = spoiler.data_span(conn, number)
    if complete != 0:
        return None  # a finished season's episode count is never reported
    check = json.loads(db.get_meta(conn, "current_check") or "{}")
    return {"season": number, "through": through, "checked_at": check.get("checked_at")}


def update_current(conn, wiki, meta, images_dir, force=False, etags=None, fetch=None, progress=None):
    """Update the airing season, or the next one once it has ended. Returns a name-free summary.

    Nothing is downloaded, and the wiki is not read, unless survivoR's files changed, the season has no
    cast yet, or `force` is set.
    """
    etags = etags or episodes.current_etags
    fetch = fetch or episodes.fetch_files
    newest = conn.execute("SELECT MAX(number) AS n FROM seasons").fetchone()["n"]
    if newest is None:
        raise scrape.ScrapeError("no data yet: run Refresh data first")

    # The airing season is the newest one with episodes, even if a later cast is already listed.
    imported = spoiler.newest_imported(conn)
    finished, target, title = None, imported if imported is not None else newest, None
    if imported is not None and spoiler.data_span(conn, imported)[0] == 1:
        finished, target = imported, imported + 1
        if not conn.execute("SELECT 1 FROM seasons WHERE number = ?", (target,)).fetchone():
            title = wiki.season_page_title(target)
            if not title or title.startswith("Survivor ("):
                target = None  # nothing after it yet

    tags = _survivor(etags)
    stored = json.loads(db.get_meta(conn, "episode_etags") or "null")
    changed = stored is None or any(tags.get(n) is None or tags[n] != stored.get(n) for n in episodes.FILES)
    unread = target is not None and not _cast_of(conn, target)  # new, or a first read that stopped halfway

    if changed or force or unread:
        recast = False
        if target is not None:
            before = _cast_of(conn, target)
            counts = {"seasons": 0, "people": 0, "images": 0}
            images_dir = Path(images_dir)
            images_dir.mkdir(parents=True, exist_ok=True)
            title = title or wiki.season_page_title(target)
            if scrape._scrape_season(conn, wiki, meta, target, title, images_dir, counts, progress):
                recast = _cast_of(conn, target) != before
            else:
                target = None  # announced, no cast yet
        if changed or recast:
            data = _survivor(fetch)
            # A finished season is imported too: its last results can land after the winner is named.
            for number in (finished, target):
                if number is not None:
                    episodes.import_season(conn, number, data)
            db.set_meta(conn, "episode_etags", json.dumps(tags))

    db.set_meta(conn, "current_check", json.dumps({"checked_at": db.now_iso()}))
    if target is None:
        return {"mode": "current", "season": None, "through": None, "changed": changed}
    complete, through = spoiler.data_span(conn, target)
    return {"mode": "current", "season": target, "through": through if complete == 0 else None, "changed": changed}


def update_current_default(db_path, images_dir, meta_path, force=False, progress=None):
    conn = db.connect(db_path)
    db.init(conn)
    try:
        return update_current(conn, WikiClient(), scrape.load_meta(meta_path), images_dir,
                              force=force, progress=progress)
    except scrape.ScrapeError:
        raise
    except Exception as exc:  # noqa: BLE001 - httpx text embeds URLs that list the cast
        conn.rollback()
        raise scrape.ScrapeError(describe_error(exc)) from None
    finally:
        conn.close()
        scrape._make_face_crops(images_dir)
