"""Square face crops of headshots, so round avatars are centred on the face.

Crops are made for every headshot, so which files exist says nothing about results.
"""
import logging
from pathlib import Path

import cv2

log = logging.getLogger(__name__)
MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
SIZE = 192
FACE_TO_CROP = 1.75  # crop side as a multiple of the detected face height


def crop_box(width, height, face):
    """(left, top, side) around face (x, y, w, h), or an upper-middle square if face is None."""
    if face is None:
        side = int(min(width, height) * 0.7)
        return (width - side) // 2, int(height * 0.04), side
    x, y, w, h = face
    side = int(min(h * FACE_TO_CROP, width, height))
    left = int(round(x + w / 2 - side / 2))
    top = int(round(y + h / 2 - side / 2))
    return max(0, min(left, width - side)), max(0, min(top, height - side)), side


def detect_face(image, detector):
    """The most prominent face as (x, y, w, h), or None."""
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, found = detector.detect(image)
    if found is None:
        return None
    best = max(found, key=lambda f: f[-1] * f[2] * f[3])
    return tuple(float(v) for v in best[:4])


def make_detector():
    return cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), 0.6)


def write_face_crop(source, dest, detector):
    """Write the crop; returns "face", "fallback", or None if the source is unreadable."""
    image = cv2.imread(str(source))
    if image is None:
        return None
    face = detect_face(image, detector)
    left, top, side = crop_box(image.shape[1], image.shape[0], face)
    crop = cv2.resize(image[top:top + side, left:left + side], (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ok, data = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        return None
    partial = dest.with_suffix(".part")
    partial.write_bytes(data.tobytes())
    partial.replace(dest)
    return "face" if face else "fallback"


def face_path(images_dir, image_name):
    return Path(images_dir) / "faces" / f"{Path(image_name).stem}.jpg"


def ensure_face_crops(images_dir):
    """Create any missing crops. Returns counts by outcome."""
    images_dir = Path(images_dir)
    counts = {"face": 0, "fallback": 0, "unreadable": 0}
    if not images_dir.is_dir():
        return counts
    todo = [p for p in sorted(images_dir.iterdir())
            if p.is_file() and p.suffix != ".part" and not face_path(images_dir, p.name).exists()]
    if not todo:
        return counts
    detector = make_detector()
    for source in todo:
        try:
            result = write_face_crop(source, face_path(images_dir, source.name), detector)
        except Exception as exc:  # noqa: BLE001 - one bad image must not stop the rest
            log.warning("face crop failed: %s", type(exc).__name__)
            result = None
        counts[result or "unreadable"] += 1
    return counts
