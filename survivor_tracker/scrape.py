import json
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yaml

from . import db, episodes, parse
from .wiki import WikiClient, scale_url

MIN_CAST = 16
MAX_SEASONS = 200
IMAGE_WIDTH = 400


class ScrapeError(Exception):
    pass


def load_meta(path):
    """Load seasons_meta.yaml; fail closed so a broken config can never unlock hidden casts."""
    try:
        data = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as exc:
        raise ScrapeError(f"seasons meta config unreadable ({type(exc).__name__})") from None
    if not isinstance(data, dict) or not all(
        isinstance(data.get(k), list) for k in ("returnee_seasons", "cast_reveals_winners")
    ):
        raise ScrapeError("seasons meta config must define returnee_seasons and cast_reveals_winners as lists")
    return {
        "returnee": set(data["returnee_seasons"]),
        "cast_reveals_winners": set(data["cast_reveals_winners"]),
    }


def _extension(url):
    path = urlparse(url).path.split("/revision")[0]
    suffix = Path(path).suffix.lower()
    return suffix if suffix in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"


def _upsert_person(conn, wiki_title, name):
    row = conn.execute("SELECT id FROM people WHERE wiki_title=?", (wiki_title,)).fetchone()
    if row:
        return row["id"], False
    cur = conn.execute("INSERT INTO people (name, wiki_title) VALUES (?, ?)", (name, wiki_title))
    return cur.lastrowid, True


def _upsert_appearance(conn, season_number, person_id, age, hometown, occupation):
    conn.execute(
        "INSERT INTO appearances (season_number, person_id, age, hometown, occupation) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(season_number, person_id) DO UPDATE SET "
        "age=excluded.age, hometown=excluded.hometown, occupation=excluded.occupation",
        (season_number, person_id, age, hometown, occupation),
    )
    return conn.execute(
        "SELECT id, key, image_path FROM appearances WHERE season_number=? AND person_id=?",
        (season_number, person_id),
    ).fetchone()


def logo_path(images_dir, number):
    return Path(images_dir) / "logos" / f"{number}.png"


def _save_logo(wiki, name, number, images_dir):
    dest = logo_path(images_dir, number)
    if not name or dest.exists():
        return
    url = wiki.file_urls([name]).get(name)
    if url:
        dest.parent.mkdir(parents=True, exist_ok=True)
        partial = dest.with_suffix(".part")
        wiki.download(scale_url(url, IMAGE_WIDTH), partial)
        partial.replace(dest)


def _scrape_season(conn, wiki, meta, number, page_title, images_dir, counts, progress):
    """Scrape one season. Returns False when the page is a future/unannounced season."""
    fetched = wiki.pages([page_title])
    if page_title not in fetched:
        raise ScrapeError(f"season {number}: page not found")
    final, text = fetched[page_title]
    season = parse.parse_season(text, final, number)
    if season is None:
        raise ScrapeError(f"season {number}: no Season infobox on page")
    # The wiki table is in reverse finish order; never let row/id order follow it.
    rows = sorted(parse.parse_cast_rows(text), key=lambda r: r["name"].casefold())
    if not rows:
        if not season["winner_declared"]:
            return False  # future season: no cast table yet and no winner
        raise ScrapeError(f"season {number}: no cast rows parsed")
    themes = ["returnee"] if number in meta["returnee"] else []
    conn.execute(
        "INSERT INTO seasons (number, title, year, location, themes, cast_reveals_winners) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(number) DO UPDATE SET title=excluded.title, "
        "year=excluded.year, location=excluded.location, themes=excluded.themes, "
        "cast_reveals_winners=MAX(seasons.cast_reveals_winners, excluded.cast_reveals_winners)",
        (number, season["title"], season["year"], season["location"], json.dumps(themes),
         1 if number in meta["cast_reveals_winners"] else 0),
    )
    db.ensure_watch_status(conn, number)
    counts["seasons"] += 1
    if progress:
        progress(f"season {number}")

    styles_for = getattr(wiki, "tribe_styles", None)
    keys = sorted({r["tribe"] for r in rows if r["tribe"]})
    for key, style in (styles_for(keys) if styles_for and keys else {}).items():
        conn.execute(
            "INSERT OR REPLACE INTO tribes (season_number, key, name, color, text_color) VALUES (?, ?, ?, ?, ?)",
            (number, key, style["name"], style["color"], style["text_color"]),
        )
    _save_logo(wiki, season["logo"], number, images_dir)
    castaway_pages = wiki.pages([r["wiki_title"] for r in rows])
    pending = []  # (appearance_id, appearance_key, existing_image_path, [candidate file names])
    for r in rows:
        fetched_page = castaway_pages.get(r["wiki_title"])
        final_title, ctext = fetched_page or (r["wiki_title"], "")
        info = parse.parse_castaway(ctext, number)
        if info is None and fetched_page is not None:
            continue  # page exists but has no entry for this season: not a castaway (e.g. a mentor)
        info = info or {}
        person_id, created = _upsert_person(conn, final_title, r["name"])
        counts["people"] += 1 if created else 0
        app = _upsert_appearance(
            conn, number, person_id, r["age"],
            r["hometown"] or info.get("hometown"), r["occupation"] or info.get("occupation"),
        )
        if r["tribe"]:
            conn.execute(
                "INSERT OR REPLACE INTO starting_tribes (appearance_id, key) VALUES (?, ?)",
                (app["id"], r["tribe"]),
            )
        if info.get("place") is not None:
            conn.execute(
                "INSERT INTO placements (appearance_id, finish_position) VALUES (?, ?) "
                "ON CONFLICT(appearance_id) DO UPDATE SET finish_position=excluded.finish_position",
                (app["id"], info["place"]),
            )
        candidates = [c for c in (info.get("image"), r["thumb"]) if c]
        pending.append((app["id"], app["key"], app["image_path"], candidates))
    conn.commit()

    need = [(aid, key, c) for aid, key, existing, c in pending
            if not (existing and (images_dir / existing).exists())]
    urls = wiki.file_urls(sorted({n for _, _, c in need for n in c})) if need else {}
    for aid, key, candidates in need:
        chosen = next((urls[c] for c in candidates if c in urls), None)
        if not chosen:
            continue
        rel = f"{key}{_extension(chosen)}"
        wiki.download(scale_url(chosen, IMAGE_WIDTH), images_dir / rel)
        conn.execute("UPDATE appearances SET image_path=? WHERE id=?", (rel, aid))
        conn.commit()  # never hold a write transaction across the next download
        counts["images"] += 1
    return True


def validate(conn, min_cast):
    problems = []
    for s in conn.execute("SELECT number FROM seasons ORDER BY number").fetchall():
        n = s["number"]
        cast = conn.execute("SELECT COUNT(*) c FROM appearances WHERE season_number=?", (n,)).fetchone()["c"]
        if cast < min_cast:
            problems.append(f"season {n}: only {cast} castaways")
        missing = conn.execute(
            "SELECT COUNT(*) c FROM appearances WHERE season_number=? AND image_path IS NULL", (n,)
        ).fetchone()["c"]
        if missing:
            problems.append(f"season {n}: {missing} castaways without an image")
        placed = conn.execute(
            "SELECT COUNT(*) c FROM placements pl JOIN appearances a ON a.id=pl.appearance_id "
            "WHERE a.season_number=?", (n,)
        ).fetchone()["c"]
        if placed < cast:
            continue  # incomplete (still airing): not every castaway has a placement yet
        winners = conn.execute(
            "SELECT COUNT(*) c FROM placements pl JOIN appearances a ON a.id=pl.appearance_id "
            "WHERE a.season_number=? AND pl.finish_position=1", (n,)
        ).fetchone()["c"]
        if winners != 1:
            problems.append(f"season {n}: expected exactly 1 winner row, found {winners}")
    return problems


def _failure_message(number, exc):
    """Name-free failure line. ScrapeError text is name-free by contract; nothing else is echoed."""
    if isinstance(exc, ScrapeError):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        kind = f"HTTP {exc.response.status_code}"
    elif isinstance(exc, httpx.HTTPError):
        kind = "network error"
    else:
        kind = "parse error"
    return f"season {number}: failed ({kind})"


def run(conn, wiki, meta, images_dir, progress=None, min_cast=MIN_CAST):
    images_dir = Path(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)
    counts = {"seasons": 0, "people": 0, "images": 0}
    failures = []
    for number in range(1, MAX_SEASONS):
        try:
            title = wiki.season_page_title(number)
        except Exception as exc:  # noqa: BLE001 - cannot tell where the list ends; stop
            failures.append(_failure_message(number, exc))
            break
        if not title or title.startswith("Survivor ("):
            break
        try:
            if not _scrape_season(conn, wiki, meta, number, title, images_dir, counts, progress):
                break
        except Exception as exc:  # noqa: BLE001 - isolate per-season failures
            conn.rollback()
            failures.append(_failure_message(number, exc))
    problems = failures + validate(conn, min_cast)
    if problems:
        raise ScrapeError("; ".join(problems))
    db.set_meta(conn, "last_refresh_at", db.now_iso())
    db.set_meta(conn, "last_refresh_summary", json.dumps(counts))
    return counts


def _make_face_crops(images_dir):
    from .faces import ensure_face_crops  # imported late: OpenCV is heavy
    ensure_face_crops(images_dir)


def import_episode_data(conn, fetch=None, progress=None, etags=None):
    """Second refresh step. Never raises: a failure is returned as {"error": ...} and earlier data stays."""
    from .refresh import describe_error  # late: refresh imports this module
    try:
        if etags is None and fetch is None:
            etags = episodes.current_etags
        tags = etags() if etags else None  # read before downloading, so a change in between is seen next time
        data = (fetch or episodes.fetch_files)()
        counts = episodes.import_all(conn, data, progress)
        if tags:
            db.set_meta(conn, "episode_etags", json.dumps(tags))
        return counts
    except Exception as exc:  # noqa: BLE001 - reported in the refresh summary
        conn.rollback()
        return {"error": describe_error(exc, "episode data")}


def run_default(db_path, images_dir, meta_path, progress=None):
    conn = db.connect(db_path)
    db.init(conn)
    try:
        counts = run(conn, WikiClient(), load_meta(meta_path), images_dir, progress=progress)
        counts["episodes"] = import_episode_data(conn, progress=progress)
        db.set_meta(conn, "last_refresh_summary", json.dumps(counts))
        return counts
    finally:
        conn.close()
        _make_face_crops(images_dir)
