import logging
import threading

import httpx

from .scrape import ScrapeError

log = logging.getLogger(__name__)


def describe_error(exc, source="wiki"):
    """Name-free, one-line description of a refresh failure.

    httpx error text embeds the request URL (which lists cast names in finish order),
    so only ScrapeError text is passed through. The server log gets the exception
    class and status code only.
    """
    if isinstance(exc, ScrapeError):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        log.error("refresh failed: %s status=%s", type(exc).__name__, code)
        return f"{source} returned HTTP {code}"
    if isinstance(exc, httpx.HTTPError):
        log.error("refresh failed: %s", type(exc).__name__)
        return f"network error contacting {source}"
    log.error("refresh failed: %s", type(exc).__name__)
    return "unexpected error (see server log)"


class RefreshJob:
    """Runs one background refresh at a time. Error strings must stay name-free."""

    def __init__(self, runner):
        self._runner = runner
        self._lock = threading.Lock()
        self._state = {"state": "idle", "summary": None, "error": None}

    def start(self, runner=None):
        with self._lock:
            if self._state["state"] == "running":
                return False
            self._state = {"state": "running", "summary": None, "error": None, "progress": None}
        threading.Thread(target=self._run, args=(runner or self._runner,), daemon=True).start()
        return True

    def _run(self, runner):
        try:
            summary = runner()
            result = {"state": "done", "summary": summary, "error": None}
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI as a message
            result = {"state": "failed", "summary": None, "error": describe_error(exc)}
        with self._lock:
            self._state = result

    def set_progress(self, text):
        """Counts-only progress text (e.g. 'season 12'); ignored unless a refresh is running."""
        with self._lock:
            if self._state["state"] == "running":
                self._state["progress"] = text

    def status(self):
        with self._lock:
            return dict(self._state)


def run_daily(start, stop, first=300, every=86400, retry=3600):
    """Call start() after `first` seconds and then every `every` seconds, until `stop` is set.

    start() returns False when another refresh holds the slot; that check is tried again after `retry`.
    """
    wait = first
    while not stop.wait(wait):
        wait = retry if start() is False else every
