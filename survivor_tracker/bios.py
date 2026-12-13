"""Fetch a castaway's wiki page (with season subpages expanded) and cache it in SQLite."""
import logging
from datetime import datetime, timedelta, timezone

from . import bio, db

log = logging.getLogger(__name__)
TTL = timedelta(days=7)


def _fresh(fetched_at, now):
    try:
        return timedelta(0) <= now - datetime.fromisoformat(fetched_at) < TTL
    except (ValueError, TypeError):
        return False


def load_wikitext(conn, wiki, person_id, wiki_title, now=None):
    """Wikitext for the person, or None if unavailable. Serves a stale copy when a refetch fails.

    Exception text is never logged: httpx messages embed request URLs.
    """
    now = now or datetime.now(timezone.utc)
    cached = db.get_bio_cache(conn, person_id)
    if cached and _fresh(cached["fetched_at"], now):
        return cached["wikitext"]
    try:
        fetched = wiki.pages([wiki_title])
        if wiki_title not in fetched:
            raise LookupError("page not found")
        text = fetched[wiki_title][1]
        subs = bio.transcluded_titles(text)
        sub_pages = {k: v[1] for k, v in wiki.pages(subs).items()} if subs else {}
        text = bio.expand_transclusions(text, sub_pages)
    except Exception as exc:  # noqa: BLE001 - any failure falls back to the cache
        log.warning("bio fetch failed: %s", type(exc).__name__)
        return cached["wikitext"] if cached else None
    if len(sub_pages) < len(subs):
        return text  # some subpages were missing: serve this text but do not cache it
    try:
        db.set_bio_cache(conn, person_id, text)
    except Exception as exc:  # noqa: BLE001 - a cache write failure must not lose the fetched text
        log.warning("bio cache write failed: %s", type(exc).__name__)
    return text
