import logging
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from survivor_tracker import bios, db


class Wiki:
    def __init__(self, pages, fail=False):
        self.data = pages
        self.fail = fail
        self.calls = []

    def pages(self, titles):
        self.calls.append(list(titles))
        if self.fail:
            raise RuntimeError("boom for titles Alice|Bob")
        return {t: (t, self.data[t]) for t in titles if t in self.data}


PAGES = {
    "Alice": "{{Contestant\n| season = {{S2|1}}\n}}\n==Survivor==\n===One===\n{{:Alice/One}}\n",
    "Alice/One": "==Survivor==\nSUB TEXT\n==References==\nx",
}


@pytest.fixture
def person(conn):
    conn.execute("INSERT INTO people (name, wiki_title) VALUES ('Alice', 'Alice')")
    conn.commit()
    return conn.execute("SELECT id FROM people").fetchone()["id"]


def test_fetch_expands_subpages_and_caches(conn, person):
    wiki = Wiki(PAGES)
    text = bios.load_wikitext(conn, wiki, person, "Alice")
    assert "SUB TEXT" in text and "{{:" not in text
    assert wiki.calls == [["Alice"], ["Alice/One"]]
    assert db.get_bio_cache(conn, person)["wikitext"] == text


def test_fresh_cache_is_not_refetched(conn, person):
    wiki = Wiki(PAGES)
    bios.load_wikitext(conn, wiki, person, "Alice")
    wiki.calls.clear()
    bios.load_wikitext(conn, wiki, person, "Alice")
    assert wiki.calls == []


def test_stale_cache_is_refetched(conn, person):
    wiki = Wiki(PAGES)
    bios.load_wikitext(conn, wiki, person, "Alice")
    wiki.calls.clear()
    later = datetime.now(timezone.utc) + timedelta(days=8)
    bios.load_wikitext(conn, wiki, person, "Alice", now=later)
    assert wiki.calls[0] == ["Alice"]


def test_failure_serves_stale_copy_or_none(conn, person, caplog):
    wiki = Wiki(PAGES)
    bios.load_wikitext(conn, wiki, person, "Alice")
    broken = Wiki(PAGES, fail=True)
    later = datetime.now(timezone.utc) + timedelta(days=8)
    with caplog.at_level(logging.WARNING):
        assert "SUB TEXT" in bios.load_wikitext(conn, broken, person, "Alice", now=later)
    assert "RuntimeError" in caplog.text
    assert "Alice" not in caplog.text and "boom" not in caplog.text  # exception text never logged
    conn.execute("DELETE FROM bio_cache")
    conn.commit()
    assert bios.load_wikitext(conn, broken, person, "Alice") is None


def test_missing_page_returns_none(conn, person):
    assert bios.load_wikitext(conn, Wiki({}), person, "Alice") is None


def test_cache_write_failure_still_returns_the_text(conn, person, monkeypatch, caplog):
    def boom(*a, **k):
        raise sqlite3.OperationalError("disk full Alice")
    monkeypatch.setattr(db, "set_bio_cache", boom)
    with caplog.at_level(logging.WARNING):
        text = bios.load_wikitext(conn, Wiki(PAGES), person, "Alice")
    assert "SUB TEXT" in text
    assert "OperationalError" in caplog.text and "disk full" not in caplog.text


def test_missing_subpages_are_returned_but_not_cached(conn, person):
    pages = {"Alice": PAGES["Alice"]}  # the transcluded subpage is missing
    text = bios.load_wikitext(conn, Wiki(pages), person, "Alice")
    assert text is not None and "{{:" not in text
    assert db.get_bio_cache(conn, person) is None


def test_future_fetched_at_is_stale(conn, person):
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    conn.execute("INSERT INTO bio_cache (person_id, fetched_at, wikitext) VALUES (?, ?, 'OLD')", (person, future))
    conn.commit()
    wiki = Wiki(PAGES)
    assert "SUB TEXT" in bios.load_wikitext(conn, wiki, person, "Alice")
    assert wiki.calls[0] == ["Alice"]
