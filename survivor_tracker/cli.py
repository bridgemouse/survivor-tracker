import argparse
import os
import sys
import threading
from pathlib import Path

from . import db, scrape
from .refresh import describe_error, run_daily


def settings():
    data_dir = Path(os.environ.get("SURVIVOR_DATA_DIR", "data"))
    return {
        "db_path": data_dir / "survivor.db",
        "images_dir": data_dir / "images",
        "meta_path": os.environ.get("SURVIVOR_META", "seasons_meta.yaml"),
        "frontend_dir": os.environ.get("SURVIVOR_FRONTEND", "frontend/dist"),
    }


def parse_numbers(value):
    return [int(p) for p in value.split(",") if p.strip()]


def cmd_serve(args):
    import uvicorn
    from .api import create_app
    from .faces import ensure_face_crops
    s = settings()
    app = create_app(s["db_path"], s["images_dir"], s["frontend_dir"], meta_path=s["meta_path"])
    # Backfill face crops in the background so startup and the health check are not delayed.
    s["images_dir"].mkdir(parents=True, exist_ok=True)
    threading.Thread(target=ensure_face_crops, args=(s["images_dir"],), daemon=True).start()
    threading.Thread(target=run_daily, args=(app.state.check_current, threading.Event()), daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port)


def cmd_scrape(_args):
    s = settings()
    try:
        counts = scrape.run_default(s["db_path"], s["images_dir"], s["meta_path"])
    except Exception as exc:  # noqa: BLE001 - never print a traceback (URLs list cast in finish order)
        print(f"scrape failed: {describe_error(exc)}", file=sys.stderr)
        sys.exit(1)
    print(f"scrape done: {counts}")


def cmd_set_status(args):
    s = settings()
    plan = []
    try:
        for numbers, status in ((args.watched, "watched"), (args.in_progress, "in_progress"),
                                (args.unwatched, "unwatched")):
            plan.extend((n, status) for n in parse_numbers(numbers))
    except ValueError:
        print("invalid season list", file=sys.stderr)
        sys.exit(1)
    conn = db.connect(s["db_path"])
    db.init(conn)
    known = {r["number"] for r in conn.execute("SELECT number FROM seasons")}
    for n, _status in plan:
        if n not in known:
            print(f"unknown season {n}", file=sys.stderr)
            sys.exit(1)
    if not conn.execute("SELECT 1 FROM households WHERE id = ?", (args.household,)).fetchone():
        print(f"unknown household {args.household}", file=sys.stderr)
        sys.exit(1)
    for n, status in plan:
        db.set_status(conn, n, status, household=args.household)
    print(f"updated {len(plan)} seasons")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="survivor-tracker")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8200)
    serve.set_defaults(func=cmd_serve)
    sub.add_parser("scrape").set_defaults(func=cmd_scrape)
    status = sub.add_parser("set-status")
    status.add_argument("--watched", default="")
    status.add_argument("--in-progress", default="")
    status.add_argument("--unwatched", default="")
    status.add_argument("--household", type=int, default=db.FIRST_HOUSEHOLD)
    status.set_defaults(func=cmd_set_status)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
