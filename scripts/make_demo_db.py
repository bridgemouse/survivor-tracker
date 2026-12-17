"""Seed a small synthetic dataset for the browser smoke test (no network)."""
import binascii
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from survivor_tracker import db  # noqa: E402

def _chunk(kind, body):
    crc = binascii.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def make_png():
    """A valid 1x1 RGBA PNG, built with the stdlib."""
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    idat = zlib.compress(b"\x00\x20\x60\xa0\xff")
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


PNG = make_png()


def main(out):
    out = Path(out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    conn = db.connect(out / "survivor.db")
    db.init(conn)
    seasons = [(1, "Borneo", 2000, []), (2, "Outback", 2001, []), (3, "Winners", 2002, ["returnee"])]
    for n, title, year, themes in seasons:
        conn.execute("INSERT OR REPLACE INTO seasons (number, title, year, location, themes, cast_reveals_winners) "
                     "VALUES (?, ?, ?, '', ?, ?)", (n, title, year, json.dumps(themes), 1 if n == 3 else 0))
        db.ensure_watch_status(conn, n)
    cast = {1: ["Ann Alpha", "Ben Beta", "Cy Gamma"], 2: ["Ben Beta", "Dee Delta", "Eli Eps"], 3: ["Ann Alpha", "Dee Delta", "Fay Zeta"]}
    for n, names in cast.items():
        for pos, name in enumerate(names, start=1):
            conn.execute("INSERT OR IGNORE INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
            pid = conn.execute("SELECT id FROM people WHERE name=?", (name,)).fetchone()["id"]
            conn.execute("INSERT INTO appearances (season_number, person_id, age, occupation, image_path) VALUES (?, ?, 30, 'Tester', NULL)", (n, pid))
            aid = conn.execute("SELECT id FROM appearances WHERE season_number=? AND person_id=?", (n, pid)).fetchone()["id"]
            rel = f"a{aid}.png"
            (out / "images" / rel).write_bytes(PNG)
            conn.execute("UPDATE appearances SET image_path=? WHERE id=?", (rel, aid))
            conn.execute("INSERT INTO placements (appearance_id, finish_position) VALUES (?, ?)", (aid, pos))
    conn.commit()
    add_in_progress_season(conn, out)


def add_in_progress_season(conn, out):
    """Season 4: invented, in progress, four tribes, five episodes: a swap in 3, the merge and a return in 4."""
    conn.execute("INSERT OR REPLACE INTO seasons (number, title, year, location, themes, cast_reveals_winners) "
                 "VALUES (4, 'Coral Reach', 2003, '', '[]', 0)")
    db.ensure_watch_status(conn, 4)
    for key, name, color in (("t", "Tala", "#e07b39"), ("m", "Moku", "#4ec0ce"), ("s", "Sina", "#e3cd4f"),
                             ("x", "Rakau", "#c77dff")):
        conn.execute("INSERT INTO tribes VALUES (4, ?, ?, ?, '#10242a')", (key, name, color))
    players = [("Gia Hart", "t"), ("Hal Iver", "t"), ("Ina Joss", "t"), ("Kit Lowe", "m"), ("Mae Nox", "m"),
               ("Ned Orr", "m"), ("Ola Pym", "s"), ("Pru Quill", "s"), ("Rex Sloan", "s")]
    ids = {}
    for name, tribe in players:
        conn.execute("INSERT OR IGNORE INTO people (name, wiki_title) VALUES (?, ?)", (name, name))
        pid = conn.execute("SELECT id FROM people WHERE name=?", (name,)).fetchone()["id"]
        aid = conn.execute("INSERT INTO appearances (season_number, person_id, age, occupation, image_path) "
                           "VALUES (4, ?, 30, 'Tester', NULL)", (pid,)).lastrowid
        rel = f"a{aid}.png"
        (out / "images" / rel).write_bytes(PNG)
        conn.execute("UPDATE appearances SET image_path=? WHERE id=?", (rel, aid))
        conn.execute("INSERT INTO starting_tribes VALUES (?, ?)", (aid, tribe))
        ids[name] = aid
    for episode in range(1, 6):
        conn.execute("INSERT INTO episodes VALUES (4, ?)", (episode,))
    for name, episode, how in (("Ina Joss", 1, "quit"), ("Mae Nox", 2, "medical"),
                               ("Ola Pym", 2, "voted"), ("Pru Quill", 3, "voted")):
        conn.execute("INSERT INTO roster_events (appearance_id, episode, kind, how) VALUES (?, ?, 'out', ?)",
                     (ids[name], episode, how))
    conn.execute("INSERT INTO roster_events (appearance_id, episode, kind) VALUES (?, 4, 'back')", (ids["Ola Pym"],))
    merge = tuple((name, 4, "x", 1) for name in ("Gia Hart", "Hal Iver", "Kit Lowe", "Ned Orr", "Ola Pym", "Rex Sloan"))
    for name, episode, key, merged in (("Gia Hart", 3, "m", 0), ("Kit Lowe", 3, "t", 0)) + merge:
        conn.execute("INSERT INTO tribe_events (appearance_id, episode, tribe_key, merged) VALUES (?, ?, ?, ?)",
                     (ids[name], episode, key, merged))
    for episode, prize, key in ((1, "reward", "m"), (1, "immunity", "m"), (2, "reward", "t"), (2, "immunity", "s"),
                                (3, "immunity", "t")):
        conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, tribe_key) VALUES (4, ?, ?, ?)",
                     (episode, prize, key))
    for episode, prize, name in ((4, "immunity", "Gia Hart"), (4, "reward", "Hal Iver"), (4, "reward", "Kit Lowe")):
        conn.execute("INSERT INTO challenge_wins (season_number, episode, prize, appearance_id) VALUES (4, ?, ?, ?)",
                     (episode, prize, ids[name]))
    # (episode, player, immunity, reward, votes against, right, counted)
    for episode, name, *counts in (
            (1, "Gia Hart", 0, 0, 0, 1, 1), (1, "Hal Iver", 0, 0, 0, 0, 1),
            (2, "Gia Hart", 0, 0, 0, 1, 1), (2, "Hal Iver", 0, 0, 0, 1, 1), (2, "Ola Pym", 0, 0, 2, 0, 0),
            (3, "Gia Hart", 0, 0, 0, 1, 1), (3, "Hal Iver", 0, 0, 0, 0, 1), (3, "Pru Quill", 0, 0, 2, 0, 0),
            (4, "Gia Hart", 1, 0, 0, 0, 0), (4, "Hal Iver", 0, 1, 0, 0, 0), (4, "Kit Lowe", 0, 1, 1, 0, 0)):
        conn.execute("INSERT INTO player_tallies VALUES (4, ?, ?, ?, ?, ?, ?, ?)", (episode, ids[name], *counts))
    conn.execute("INSERT INTO episode_data_status (season_number, state, tallied) VALUES (4, 'ready', 1)")
    db.set_status(conn, 4, "in_progress")
    conn.commit()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "e2e-data")
