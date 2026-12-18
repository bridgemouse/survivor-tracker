import numpy as np
import cv2
from fastapi.testclient import TestClient

from survivor_tracker import api, db, faces, scrape
from conftest import OWNER, FakeWiki, META


def test_crop_box_centres_the_face_and_stays_inside_the_image():
    left, top, side = faces.crop_box(400, 600, (150, 100, 80, 100))
    assert side == 175 and abs((left + side / 2) - 190) <= 1 and abs((top + side / 2) - 150) <= 1
    assert faces.crop_box(400, 600, (0, 0, 60, 80))[:2] == (0, 0)
    left, top, side = faces.crop_box(400, 600, (330, 530, 60, 80))
    assert left + side <= 400 and top + side <= 600
    assert faces.crop_box(400, 600, (50, 50, 300, 400))[2] == 400


def test_crop_box_without_a_face_takes_the_upper_middle():
    left, top, side = faces.crop_box(400, 600, None)
    assert side == 280 and left == 60 and top == 24


def test_ensure_face_crops_creates_once_and_skips_bad_files(tmp_path):
    cv2.imwrite(str(tmp_path / "aa.jpg"), np.full((600, 400, 3), 90, np.uint8))
    (tmp_path / "bad.jpg").write_bytes(b"IMG")
    (tmp_path / "full").mkdir()
    first = faces.ensure_face_crops(tmp_path)
    assert first == {"face": 0, "fallback": 1, "unreadable": 1}
    assert cv2.imread(str(tmp_path / "faces" / "aa.jpg")).shape == (192, 192, 3)
    assert faces.ensure_face_crops(tmp_path)["fallback"] == 0


def test_winner_image_uses_the_face_crop_when_there_is_one(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(db_path)
    db.init(conn)
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    db.set_status(conn, 1, "watched")
    client = TestClient(api.create_app(db_path, tmp_path / "images", runner=lambda: {}), headers=OWNER)
    plain = client.get("/api/seasons").json()[0]["winner_image"]
    assert plain.startswith("/img/") and "faces" not in plain
    crop = faces.face_path(tmp_path / "images", plain.rsplit("/", 1)[1])
    crop.parent.mkdir()
    crop.write_bytes(b"JPG")
    assert client.get("/api/seasons").json()[0]["winner_image"] == f"/img/faces/{crop.name}"
