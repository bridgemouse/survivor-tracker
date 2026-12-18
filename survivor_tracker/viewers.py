"""Who uses the app. A household watches together: it owns a watched list and episode positions.

Picking a name is identification, not security. The app is only reachable on a private network.
"""
from . import db

NAME_LIMIT = 24


class ViewerError(Exception):
    """A refused change. `code` is bad_name, name_taken, no_such_household or owner."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def get(conn, viewer_id):
    row = conn.execute("SELECT id, name, household_id FROM viewers WHERE id = ?", (viewer_id,)).fetchone()
    return dict(row) if row else None


def _owner_id(conn):
    """The first person to arrive: the lowest number in the first household, since they cannot be removed."""
    return conn.execute("SELECT MIN(id) AS id FROM viewers WHERE household_id = ?",
                        (db.FIRST_HOUSEHOLD,)).fetchone()["id"]


def households(conn):
    """Households that have someone in them, with their people, oldest first."""
    owner = _owner_id(conn)
    found = {}
    for row in conn.execute("SELECT id, name, household_id FROM viewers ORDER BY household_id, id"):
        person = {"id": row["id"], "name": row["name"]}
        if row["id"] == owner:
            person["owner"] = True
        found.setdefault(row["household_id"], []).append(person)
    return [{"id": household, "viewers": people} for household, people in found.items()]


def add(conn, name, join):
    """A new person, in the household `join`, or in one of their own when it is None."""
    name = name.strip()
    if not 1 <= len(name) <= NAME_LIMIT:
        raise ViewerError("bad_name")
    conn.execute("BEGIN IMMEDIATE")  # two people arriving at once must not both be the first
    try:
        if any(r["name"].casefold() == name.casefold() for r in conn.execute("SELECT name FROM viewers")):
            raise ViewerError("name_taken")
        if not conn.execute("SELECT 1 FROM viewers LIMIT 1").fetchone():
            household = db.FIRST_HOUSEHOLD  # whoever arrives first takes the existing list
        elif join is None:
            household = conn.execute("INSERT INTO households (created_at) VALUES (?)", (db.now_iso(),)).lastrowid
        elif conn.execute("SELECT 1 FROM viewers WHERE household_id = ?", (join,)).fetchone():
            household = join
        else:
            raise ViewerError("no_such_household")
        viewer_id = conn.execute("INSERT INTO viewers (household_id, name, created_at) VALUES (?, ?, ?)",
                                 (household, name, db.now_iso())).lastrowid
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return {"id": viewer_id, "name": name, "household_id": household}


def remove(conn, viewer_id):
    """Take a person out. A household left empty goes too, with its list.

    The owner stays, so the first household always has someone to look after the data.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        viewer = get(conn, viewer_id)
        if viewer is not None:
            if viewer_id == _owner_id(conn):
                raise ViewerError("owner")
            conn.execute("DELETE FROM viewers WHERE id = ?", (viewer_id,))
            conn.execute("DELETE FROM households WHERE id = ? AND id != ? AND NOT EXISTS "
                         "(SELECT 1 FROM viewers WHERE household_id = households.id)",
                         (viewer["household_id"], db.FIRST_HOUSEHOLD))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return viewer is not None
