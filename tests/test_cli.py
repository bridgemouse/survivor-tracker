from survivor_tracker import cli, db


def test_parse_numbers():
    assert cli.parse_numbers("7,10, 13") == [7, 10, 13]
    assert cli.parse_numbers("") == []


def test_set_status_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SURVIVOR_DATA_DIR", str(tmp_path))
    conn = db.connect(tmp_path / "survivor.db")
    db.init(conn)
    for n in (1, 2, 3):
        conn.execute("INSERT INTO seasons (number, title) VALUES (?, ?)", (n, f"S{n}"))
        db.ensure_watch_status(conn, n)
    conn.commit()
    conn.close()
    cli.main(["set-status", "--watched", "1,2", "--in-progress", "3"])
    conn = db.connect(tmp_path / "survivor.db")
    got = {r["season_number"]: r["status"] for r in conn.execute("SELECT * FROM watch_status")}
    assert got == {1: "watched", 2: "watched", 3: "in_progress"}
    assert "updated 3 seasons" in capsys.readouterr().out


def test_scrape_command_prints_sanitised_error(tmp_path, monkeypatch, capsys):
    import httpx
    import pytest
    monkeypatch.setenv("SURVIVOR_DATA_DIR", str(tmp_path))
    request = httpx.Request("GET", "https://wiki.test/api.php?titles=Alice%7CBob")

    def boom(*a, **k):
        raise httpx.HTTPStatusError(f"x {request.url}", request=request,
                                    response=httpx.Response(502, request=request))
    monkeypatch.setattr(cli.scrape, "run_default", boom)
    with pytest.raises(SystemExit) as e:
        cli.main(["scrape"])
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert "wiki returned HTTP 502" in err
    assert "Alice" not in err and "Bob" not in err and "Traceback" not in err


def _seed(tmp_path, monkeypatch, numbers=(1, 2, 3)):
    monkeypatch.setenv("SURVIVOR_DATA_DIR", str(tmp_path))
    conn = db.connect(tmp_path / "survivor.db")
    db.init(conn)
    for n in numbers:
        conn.execute("INSERT INTO seasons (number, title) VALUES (?, ?)", (n, f"S{n}"))
        db.ensure_watch_status(conn, n)
    conn.commit()
    conn.close()


def _statuses(tmp_path):
    conn = db.connect(tmp_path / "survivor.db")
    return {r["season_number"]: r["status"] for r in conn.execute("SELECT * FROM watch_status")}


def test_set_status_unknown_season_errors_without_partial_changes(tmp_path, monkeypatch, capsys):
    import pytest
    _seed(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        cli.main(["set-status", "--watched", "1,99"])
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert err.strip() == "unknown season 99" and "Traceback" not in err
    assert _statuses(tmp_path) == {1: "unwatched", 2: "unwatched", 3: "unwatched"}


def test_set_status_invalid_list_errors_without_partial_changes(tmp_path, monkeypatch, capsys):
    import pytest
    _seed(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        cli.main(["set-status", "--in-progress", "3", "--watched", "1,x"])
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert "invalid season list" in err and "Traceback" not in err
    assert _statuses(tmp_path) == {1: "unwatched", 2: "unwatched", 3: "unwatched"}


def test_serve_starts_the_daily_check(tmp_path, monkeypatch):
    import argparse
    import threading
    started = threading.Event()
    monkeypatch.setattr(cli, "settings", lambda: {"db_path": tmp_path / "t.db", "images_dir": tmp_path / "images",
                                                  "frontend_dir": None, "meta_path": "seasons_meta.yaml"})
    import uvicorn
    from survivor_tracker import faces
    monkeypatch.setattr(faces, "ensure_face_crops", lambda images: None)  # cmd_serve imports these when it runs
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.wait(2))
    monkeypatch.setattr(cli, "run_daily", lambda check, stop: started.set() if callable(check) else None)
    cli.cmd_serve(argparse.Namespace(host="127.0.0.1", port=0))
    assert started.is_set()


def test_set_status_can_name_another_household(tmp_path, monkeypatch):
    from survivor_tracker import viewers
    _seed(tmp_path, monkeypatch)
    conn = db.connect(tmp_path / "survivor.db")
    viewers.add(conn, "Ann", None)
    theirs = viewers.add(conn, "Robin", None)["household_id"]
    cli.main(["set-status", "--watched", "1", "--household", str(theirs)])
    got = {(r["household_id"], r["season_number"]): r["status"] for r in conn.execute("SELECT * FROM watch_status")}
    assert got[(theirs, 1)] == "watched" and got[(1, 1)] == "unwatched"


def test_set_status_refuses_a_household_that_is_not_there(tmp_path, monkeypatch, capsys):
    import pytest
    _seed(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        cli.main(["set-status", "--watched", "1", "--household", "9"])
    assert e.value.code == 1
    assert capsys.readouterr().err.strip() == "unknown household 9"
