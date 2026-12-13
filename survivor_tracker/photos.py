"""Fetch a castaway's full-size season photo on demand and cache it on disk."""
import logging

from . import parse
from .scrape import _extension
from .wiki import scale_url

log = logging.getLogger(__name__)
FULL_WIDTH = 1600


def full_photo(images_dir, wiki, appearance_key, season_number, load_wikitext):
    """Path of the cached full-size photo, or None if it cannot be had."""
    folder = images_dir / "full"
    for path in folder.glob(f"{appearance_key}.*"):
        if path.suffix != ".part":
            return path
    try:
        text = load_wikitext()
        info = parse.parse_castaway(text, season_number) if text else None
        name = info and info["image"]
        url = wiki.file_urls([name]).get(name) if name else None
        if not url:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        partial = folder / f"{appearance_key}.part"
        wiki.download(scale_url(url, FULL_WIDTH), partial)
        return partial.replace(folder / f"{appearance_key}{_extension(url)}")
    except Exception as exc:  # noqa: BLE001 - the thumbnail stays on screen instead
        log.warning("full photo fetch failed: %s", type(exc).__name__)
        return None
