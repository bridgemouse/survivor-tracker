import logging
import threading
import time

import httpx

from survivor_tracker.refresh import RefreshJob
from survivor_tracker.scrape import ScrapeError


def wait_done(job, timeout=5):
    deadline = time.time() + timeout
    while job.status()["state"] == "running":
        assert time.time() < deadline, "refresh did not finish"
        time.sleep(0.01)


def test_success_records_summary():
    job = RefreshJob(lambda: {"seasons": 2})
    assert job.status()["state"] == "idle"
    assert job.start() is True
    wait_done(job)
    assert job.status() == {"state": "done", "summary": {"seasons": 2}, "error": None}


def test_failure_records_error():
    def boom():
        raise ScrapeError("season 1: only 3 castaways")
    job = RefreshJob(boom)
    job.start()
    wait_done(job)
    s = job.status()
    assert s["state"] == "failed" and "only 3 castaways" in s["error"]


def test_second_start_while_running_is_rejected():
    gate = threading.Event()
    job = RefreshJob(lambda: gate.wait(5) and {"seasons": 1})
    assert job.start() is True
    assert job.start() is False
    gate.set()
    wait_done(job)


def _leaky_status_error(code=503):
    request = httpx.Request("GET", "https://wiki.test/api.php?action=query&titles=Alice%7CBob&format=json")
    response = httpx.Response(code, request=request)
    return httpx.HTTPStatusError(f"Server error '{code}' for url '{request.url}'", request=request, response=response)


def test_http_status_error_text_is_sanitised():
    def boom():
        raise _leaky_status_error(503)
    job = RefreshJob(boom)
    job.start()
    wait_done(job)
    s = job.status()
    assert s["state"] == "failed"
    assert s["error"] == "wiki returned HTTP 503"
    assert "Alice" not in str(s) and "Bob" not in str(s)


def test_other_http_errors_and_unknown_errors_are_generic():
    def net():
        raise httpx.ConnectError("cannot reach https://wiki.test/?titles=Alice|Bob")
    job = RefreshJob(net)
    job.start()
    wait_done(job)
    assert job.status()["error"] == "network error contacting wiki"

    def other():
        raise KeyError("Alice")
    job = RefreshJob(other)
    job.start()
    wait_done(job)
    assert job.status()["error"] == "unexpected error (see server log)"


def test_scrape_error_text_passes_through():
    def boom():
        raise ScrapeError("season 1: only 3 castaways")
    job = RefreshJob(boom)
    job.start()
    wait_done(job)
    assert job.status()["error"] == "season 1: only 3 castaways"


def test_server_log_has_no_exception_text(caplog):
    def boom():
        raise _leaky_status_error(500)
    job = RefreshJob(boom)
    with caplog.at_level(logging.DEBUG):
        job.start()
        wait_done(job)
    logged = caplog.text + "".join(str(r.exc_info) for r in caplog.records if r.exc_info)
    assert "Alice" not in logged and "Bob" not in logged
    assert "HTTPStatusError" in caplog.text and "500" in caplog.text


def test_progress_is_reported_only_while_running():
    gate = threading.Event()
    job = RefreshJob(lambda: gate.wait(5) and {"seasons": 1})
    job.start()
    job.set_progress("season 12")
    assert job.status()["progress"] == "season 12"
    gate.set()
    wait_done(job)
    assert "progress" not in job.status()


def test_progress_resets_on_new_run():
    job = RefreshJob(lambda: {"seasons": 1})
    job.start()
    wait_done(job)
    job.set_progress("late")  # ignored: not running
    assert "progress" not in job.status()


def test_describe_error_names_the_source():
    from survivor_tracker.refresh import describe_error
    request = httpx.Request("GET", "https://example.test/x.json")
    assert describe_error(httpx.ConnectError("boom", request=request), "episode data") == \
        "network error contacting episode data"
    response = httpx.Response(503, request=request)
    status = httpx.HTTPStatusError("bad", request=request, response=response)
    assert describe_error(status, "episode data") == "episode data returned HTTP 503"
    assert describe_error(httpx.ConnectError("boom", request=request)) == "network error contacting wiki"


def test_a_job_can_run_a_different_runner():
    job = RefreshJob(lambda: {"mode": "full"})
    assert job.start(lambda: {"mode": "current"})
    wait_done(job)
    assert job.status()["summary"] == {"mode": "current"}


def test_the_daily_check_waits_a_little_then_runs_once_a_day():
    from survivor_tracker.refresh import run_daily

    class Stop:
        waits = []

        def wait(self, seconds):
            self.waits.append(seconds)
            return len(self.waits) > 3

    calls, stop = [], Stop()
    run_daily(lambda: calls.append(1), stop)
    assert len(calls) == 3 and stop.waits == [300, 86400, 86400, 86400]


def test_a_check_that_finds_the_app_busy_tries_again_in_an_hour():
    from survivor_tracker.refresh import run_daily

    class Stop:
        waits = []

        def wait(self, seconds):
            self.waits.append(seconds)
            return len(self.waits) > 3

    answers, stop = [False, True, True], Stop()
    run_daily(lambda: answers.pop(0), stop)
    assert stop.waits == [300, 3600, 86400, 86400]
