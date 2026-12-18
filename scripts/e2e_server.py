"""Serve the demo database with a fake wiki injected, for the browser smoke test (no network)."""
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import make_demo_db  # noqa: E402
from survivor_tracker import db, viewers  # noqa: E402
from survivor_tracker.api import create_app  # noqa: E402

PAGE = """{{Contestant
| birthdate = {{Birth date and age|1990|5|17}}
| hometown = Demo Town
| occupation = Demo Job
| season = {{S2|1}}
}}
'''{name}''' is a demo contestant. LEAD-{name}
==Profile==
{name} PROFILE text.
==Survivor==
{name} SURVIVOR text.
==Trivia==
* {name} TRIVIA text.
"""


class DemoWiki:
    def file_urls(self, names):
        return {}

    def pages(self, titles):
        return {t: (t, PAGE.replace("{name}", t)) for t in titles}


def main(out, port):
    make_demo_db.main(out)
    conn = db.connect(Path(out) / "survivor.db")
    viewers.add(conn, "Tester", None)  # the browser tests start out signed in as this person
    conn.close()
    app = create_app(Path(out) / "survivor.db", Path(out) / "images", ROOT / "frontend" / "dist", wiki=DemoWiki())
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
