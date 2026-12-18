import binascii
import importlib.util
import struct
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "make_demo_db.py"


def load_script():
    spec = importlib.util.spec_from_file_location("make_demo_db", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_png_is_a_valid_1x1_png(tmp_path):
    mod = load_script()
    mod.main(tmp_path)
    data = next((tmp_path / "images").iterdir()).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, {}
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == binascii.crc32(kind + body) & 0xFFFFFFFF, f"bad CRC in {kind!r}"
        chunks[kind] = body
        pos += 12 + length
    assert struct.unpack(">II", chunks[b"IHDR"][:8]) == (1, 1)
    assert len(zlib.decompress(chunks[b"IDAT"])) == 5  # filter byte + RGBA pixel
    assert b"IEND" in chunks


def test_demo_has_an_in_progress_season_with_episode_events(tmp_path):
    from survivor_tracker import db, spoiler
    mod = load_script()
    mod.main(tmp_path)
    conn = db.connect(tmp_path / "survivor.db")
    assert spoiler.season_summary(conn, 1, 4)["status"] == "in_progress"
    first = spoiler.whos_who(conn, 1, 4)
    assert first["episode"] == 1 and first["out"] == []
    assert [t["name"] for t in first["tribes"]] == ["Moku", "Sina", "Tala"]
    conn.execute("UPDATE episode_position SET episode = 4 WHERE season_number = 4")
    conn.commit()
    later = spoiler.whos_who(conn, 1, 4)
    assert [m["name"] for m in later["out"]] == ["Ina Joss", "Mae Nox", "Ola Pym", "Pru Quill"]


def test_demo_story_has_every_kind_of_item(tmp_path):
    from survivor_tracker import db, spoiler
    mod = load_script()
    mod.main(tmp_path)
    conn = db.connect(tmp_path / "survivor.db")
    conn.execute("UPDATE episode_position SET episode = 5 WHERE season_number = 4")
    conn.commit()
    found = {e["episode"]: e["items"] for e in spoiler.story(conn, 1, 4)["entries"]}
    assert sorted(found) == [1, 2, 3, 4]
    assert [i["kind"] for i in found[4]] == ["merge", "challenge", "challenge", "return"]
    assert found[4][0]["tribe"]["name"] == "Rakau" and found[4][0]["count"] == 6
    assert [i["kind"] for i in found[3]] == ["swap", "challenge", "exit"]
    assert [(i["person"]["name"], i["how"]) for i in found[2] if i["kind"] == "exit"] == [("Mae Nox", "medical"), ("Ola Pym", "voted")]
    assert [(i["person"]["name"], i["how"]) for i in found[1] if i["kind"] == "exit"] == [("Ina Joss", "quit")]
    assert [i["prize"] for i in found[1] if i["kind"] == "challenge"] == ["both"]


def test_demo_board_changes_with_the_episode(tmp_path):
    from survivor_tracker import db, spoiler
    mod = load_script()
    mod.main(tmp_path)
    conn = db.connect(tmp_path / "survivor.db")

    def board(episode):
        conn.execute("UPDATE episode_position SET episode = ? WHERE season_number = 4", (episode,))
        conn.commit()
        return {p["name"]: p for p in spoiler.scores(conn, 1, 4)["players"]}

    later, earlier = board(5), board(4)
    gia = ("immunity", "reward", "votes_against", "right", "counted")
    assert tuple(later["Gia Hart"][k] for k in gia) == (1, 0, 0, 3, 3)
    assert tuple(earlier["Gia Hart"][k] for k in gia) == (0, 0, 0, 3, 3)
    assert later["Pru Quill"]["left_episode"] == 3 and later["Pru Quill"]["votes_against"] == 2
