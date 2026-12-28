import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "survivor_tracker"
TABLES = r"(?:roster_events|tribe_events|episode_position|episode_data_status|episodes|challenge_wins|player_tallies|jury_votes|season_stats|episode_ratings|confessionals|tribal_votes|advantages|advantage_events)"
TOUCHES = re.compile(rf"\b(?:FROM|JOIN|INTO|UPDATE)\s+{TABLES}\b", re.I)
SELECTS = re.compile(rf"(?<!DELETE )\bFROM\s+{TABLES}\b", re.I)
ALLOWED = {"spoiler.py", "db.py", "episodes.py"}


def test_only_the_allowed_modules_touch_the_episode_tables():
    offenders = [p.name for p in PACKAGE.glob("*.py") if p.name not in ALLOWED and TOUCHES.search(p.read_text())]
    assert offenders == []


def test_the_importer_only_writes_to_them():
    assert SELECTS.search((PACKAGE / "episodes.py").read_text()) is None
