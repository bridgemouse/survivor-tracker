import pytest

from survivor_tracker import db

# The header the Claude tools send: it speaks for the first household.
OWNER = {"X-Household": "1"}


def season_text(number, year, names, winner=None):
    rows = ""
    for n in names:
        rows += (
            "|-\n"
            f"| {{{{tribebox2|x}}}}[[image:S{number} {n.lower()} t.png|70px|link={n}]]\n"
            f"| align=\"left\" |'''[[{n}]]'''<br /><small>30, Town, ST<br />Job</small>\n"
        )
    return (
        "{{Season\n"
        f"| season       = {number}\n"
        "| location     = Somewhere\n"
        f"| seasonrun    = January 1, {year} - May 1, {year}\n"
        + (f"| winner       = [[{winner}]]\n" if winner else "")
        + "}}\n"
        "==Castaways==\n"
        '{| class="wikitable"\n'
        + rows +
        "|}\n"
        "==Season Summary==\n"
    )


class FakeWiki:
    """Two seasons of three castaways each; 'Alice' wins season 1, 'Dan' wins season 2."""

    SEASONS = {
        1: ("Survivor: One", ["Alice", "Bob", "Cara"], {"Alice": "Winner", "Bob": "2/3", "Cara": "3/3"}),
        2: ("Survivor: Two", ["Dan", "Bob", "Eve"], {"Dan": "Winner", "Bob": "2/3", "Eve": "3/3"}),
    }

    def __init__(self):
        self.downloads = []
        self.declared = {}  # season number -> winner field text in the infobox

    def season_page_title(self, n):
        return self.SEASONS[n][0] if n in self.SEASONS else "Survivor (franchise)"

    def pages(self, titles):
        out = {}
        for t in titles:
            for n, (page, names, _places) in self.SEASONS.items():
                if t == page:
                    out[t] = (t, season_text(n, 2000 + n, names, self.declared.get(n)))
            if any(t in names for _, names, _ in self.SEASONS.values()):
                out[t] = (t, self._castaway(t))
        return out

    def _castaway(self, name):
        parts = []
        for n, (_, names, places) in self.SEASONS.items():
            if name in names:
                parts.append((n, places[name]))
        first_n, first_place = parts[0]
        text = (
            "{{Contestant\n"
            f"| image        = S{first_n} {name}.jpg\n"
            f"| season       = {{{{S2|{first_n}}}}}\n"
            f"| place        = {first_place}\n"
        )
        for idx, (n, place) in enumerate(parts[1:], start=2):
            text += f"| season{idx}      = {{{{S2|{n}}}}}\n| place{idx}       = {place}\n"
        return text + "}}\n"

    def file_urls(self, names):
        return {n: f"https://img.test/{n.replace(' ', '_')}/revision/latest?cb=1" for n in names}

    def download(self, url, dest):
        self.downloads.append(url)
        from pathlib import Path
        Path(dest).write_bytes(b"IMG")


META = {"returnee": {2}, "cast_reveals_winners": {2}}


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init(c)
    return c


@pytest.fixture
def seeded(conn, tmp_path):
    """Run the real scraper against FakeWiki; returns the connection."""
    from survivor_tracker import scrape
    scrape.run(conn, FakeWiki(), META, tmp_path / "images", min_cast=3)
    return conn


ALICE_PAGE = """{{Contestant
| image = S1 Alice.jpg
| birthdate = {{Birth date and age|1990|5|17}}
| hometown = Infobox Town
| occupation = Infobox Job
| season = {{S2|1}}
| place = Winner
}}
'''Alice''' is a contestant from {{S|1}}. LEAD-ALICE
==Profile==
''Retrieved from CBS.com''

Alice (30)<br />
Hometown: Town<br />
Occupation: Chef

PROFILE-ALICE loves [[hiking|trail walks]].<ref>x</ref>
==Survivor==
SURVIVOR-ALICE played hard. [[File:x.jpg|thumb|cap]]
==Post-Survivor==
* POST-ALICE opened a restaurant.
==Trivia==
* TRIVIA-ALICE likes tea.
==References==
<references />
"""

BOB_PAGE = """{{Contestant
| birthdate = {{Birth date|1985|1|2}}
| season = {{S2|1}}
| place = 2/3
| season2 = {{S2|2}}
| place2 = 2/3
}}
'''Bob''' LEAD-BOB
==Profile==
<tabber>
One=
PROFILE-BOB-ONE
|-|Two=
PROFILE-BOB-TWO
</tabber>
==Survivor==
===One===
SURVIVOR-BOB-ONE
===Two===
SURVIVOR-BOB-TWO
===Mystery===
SURVIVOR-BOB-MYSTERY
==Trivia==
* TRIVIA-BOB
"""

BIO_PAGES = {"Alice": ALICE_PAGE, "Bob": BOB_PAGE}


class BioWiki:
    """Stand-in wiki client for bio tests: serves BIO_PAGES, or raises when fail=True."""

    def __init__(self, fail=False):
        self.fail = fail

    def pages(self, titles):
        if self.fail:
            raise RuntimeError("boom")
        return {t: (t, BIO_PAGES[t]) for t in titles if t in BIO_PAGES}
