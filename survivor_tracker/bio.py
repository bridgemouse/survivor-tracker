"""Pure wikitext handling for castaway bio pages. No network, no spoiler policy."""
import html
import re

from . import parse

DROP_TITLES = {"references", "external links", "gallery", "see also", "navigation", "notes"}
MAX_CHARS = 500_000
MAX_TEMPLATE_PASSES = 200
BIRTHDATE = re.compile(
    r"\{\{\s*birth date(?: and age)?\s*\|(?:[A-Za-z]+=[^|}]*\|)*(\d{4})\|(\d{1,2})\|(\d{1,2})", re.I
)
FIELD_LINE = re.compile(
    r"^(hometown|occupation|age|marital status|tribe|current residence|birthplace|date of birth)\s*:", re.I
)
NAME_AGE_LINE = re.compile(r"^.{1,60}\(\d{2}\)$")
TRANSCLUSION = re.compile(r"\{\{:([^{}|]+?)\}\}")
CLOSING_TAGS = re.compile(r"</\s*(ref|tabber|gallery|references)\s*>", re.I)
SELF_CLOSING = re.compile(r"<(?:ref|references|tabber|gallery)\b[^<>]*/>", re.I)
COMMENT_OPEN = re.compile(r"<!--")
REF_OPEN = re.compile(r"<ref\b[^<>]*>", re.I)
BLOCK_RULES = [
    (re.compile(r"<tabber\b[^<>]*>", re.I), "</tabber>"),
    (re.compile(r"<gallery\b[^<>]*>", re.I), "</gallery>"),
    (re.compile(r"<references\b[^<>]*>", re.I), "</references>"),
    (re.compile(r"\{\|"), "|}"),
]


def parse_birthdate(wikitext):
    fields = parse.infobox_fields(wikitext, "Contestant")
    m = BIRTHDATE.search(fields.get("birthdate", ""))
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


def clean_title(raw):
    return re.sub(r"\s+", " ", re.sub(r"'{2,5}|\[\[|\]\]", "", raw)).strip()


def _strip_blocks(text, opener, close):
    """Remove opener...close blocks in linear time; an unclosed opener drops only the opener."""
    out, pos = [], 0
    while True:
        m = opener.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        end = text.find(close, m.end())
        if end == -1:
            # No closer anywhere after here, so no later opener can have one either.
            out.append(opener.sub("", text[m.end():]))
            break
        pos = end + len(close)
    return "".join(out)


def _strip_comments_and_refs(text):
    text = CLOSING_TAGS.sub(lambda m: f"</{m.group(1).lower()}>", text)
    text = _strip_blocks(text, COMMENT_OPEN, "-->")
    text = SELF_CLOSING.sub("", text)
    return _strip_blocks(text, REF_OPEN, "</ref>")


def _heading(line):
    """(level, title) if the stripped line starts and ends with 2+ '=', else None."""
    line = line.strip()
    lead = len(line) - len(line.lstrip("="))
    trail = len(line) - len(line.rstrip("="))
    if lead < 2 or trail < 2:
        return None
    return min(lead, trail), clean_title(line.strip("="))


def split_sections(wikitext):
    """Lead text plus level-2 and level-3 sections (deeper headings stay in their parent's body)."""
    wikitext = _strip_comments_and_refs(wikitext[:MAX_CHARS])
    block = parse.extract_template(wikitext, "Contestant")
    text = wikitext.replace(block, "", 1) if block else wikitext
    lead, sections, current, buf = [], [], None, []
    for line in text.split("\n"):
        h = _heading(line)
        if h and h[0] in (2, 3):
            if current is None:
                lead = buf
            else:
                current["body"] = "\n" + "\n".join(buf)
            current = {"level": h[0], "title": h[1], "body": ""}
            sections.append(current)
            buf = []
        else:
            buf.append(line)
    if current is None:
        lead = buf
    else:
        current["body"] = "\n" + "\n".join(buf)
    return {"lead": "\n".join(lead), "sections": sections}


def _normalise(title):
    title = re.sub(r"^survivor\s*(?:\d+)?\s*:\s*", "", title.casefold())
    return re.sub(r"[^a-z0-9]", "", title)


def match_season(title, seasons):
    """The season number whose title matches, or None if there is no match or more than one."""
    wanted = _normalise(title)
    if not wanted:
        return None
    found = {s["number"] for s in seasons if _normalise(s["title"]) == wanted}
    return found.pop() if len(found) == 1 else None


def split_tabs(body):
    """Parse a <tabber> block into [(label, content)], or None."""
    opener = re.search(r"<tabber\b[^<>]*>", body, re.I)
    if not opener:
        return None
    end = body.lower().find("</tabber>", opener.end())
    if end == -1:
        return None
    tabs = []
    for part in re.split(r"\n?\|-\|", body[opener.end():end]):
        label, sep, content = part.partition("=")
        if sep and label.strip(" |\n"):
            tabs.append((clean_title(label.strip(" |\n")), content))
    return tabs or None


def classify(split, seasons):
    """Return kept sections in page order as {title, raw, season}; season None means general.

    seasons: [{"number", "title"}] for the US seasons the person appeared in.
    """
    out = []
    if split["lead"].strip():
        out.append({"title": None, "raw": split["lead"], "season": None})
    sections = split["sections"]
    parent = None
    for i, sec in enumerate(sections):
        if sec["level"] == 2:
            parent = sec["title"].casefold()
        if sec["title"].casefold() in DROP_TITLES or (sec["level"] == 3 and parent in DROP_TITLES):
            continue
        if sec["level"] == 2 and sec["title"].casefold() == "profile":
            tabs = split_tabs(sec["body"])
            if tabs:
                for label, content in tabs:
                    out.append({"title": f"Profile: {label}", "raw": content,
                                "season": match_season(label, seasons)})
                continue
        season = None
        if sec["level"] == 3 and parent == "survivor":
            season = match_season(sec["title"], seasons)
        elif sec["level"] == 2 and sec["title"].casefold() == "survivor":
            has_children = i + 1 < len(sections) and sections[i + 1]["level"] == 3
            if not has_children and len(seasons) == 1:
                season = seasons[0]["number"]
        out.append({"title": sec["title"], "raw": sec["body"], "season": season})
    return out


def _season_name(number, titles):
    title = titles.get(number)
    if title is None:
        return "another season"
    return f"Survivor {number}" if title.startswith("Season ") else f"Survivor: {title}"


def mask_season_names(text, mask_titles):
    """Replace "Survivor: <title>" for each masked title with "another season" (longest title first)."""
    for title in sorted((t for t in mask_titles if t), key=len, reverse=True):
        pattern = r"Survivor(?:\s+\d+)?\s*:\s*" + re.escape(title) + r"(?!\w)"
        text = re.sub(pattern, "another season", text, flags=re.I)
    return text


def _flatten(text, titles):
    text = re.sub(r"\{\{\s*S2?\s*\|\s*(\d+)\s*\}\}", lambda m: _season_name(int(m.group(1)), titles), text, flags=re.I)
    text = re.sub(r"\{\{\s*S2?\s*\|[^{}]*\}\}", "another season", text, flags=re.I)
    text = re.sub(r"\{\{\s*dab\s*\|([^|{}]*)[^{}]*\}\}", r"\1", text, flags=re.I)
    text = _strip_comments_and_refs(text)
    for opener, close in BLOCK_RULES:
        text = _strip_blocks(text, opener, close)
    for _ in range(MAX_TEMPLATE_PASSES):
        stripped = re.sub(r"\{\{[^{}]*\}\}", "", text)
        if stripped == text:
            break
        text = stripped
    text = re.sub(r"\[\[(?!(?:file|image|category):)(?:[^\]\[|]*\|)?([^\]\[]*)\]\]", r"\1", text, flags=re.I)
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\[\[(?:file|image|category):[^\[\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[https?://[^\s\]\[]+\s+([^\]\[]+)\]", r"\1", text)
    text = re.sub(r"\[https?://[^\]\[\s]*\]", "", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</?[A-Za-z][^<>]*>", "", text)
    text = re.sub(r"'{2,5}", "", text)
    return html.unescape(text).replace("\xa0", " ")


def clean_text(raw, season_titles=None, mask_titles=()):
    """Wikitext to {"paragraphs": [...], "items": [...]}.

    season_titles maps season number to title for {{S|n}} templates (unknown numbers render as
    "another season"). mask_titles are season titles whose "Survivor: <title>" mentions are hidden.
    """
    text = mask_season_names(_flatten(raw[:MAX_CHARS], season_titles or {}), mask_titles)
    paragraphs, items, block = [], [], []

    def flush():
        if block:
            paragraphs.append(re.sub(r"\s+", " ", " ".join(block)).strip())
            block.clear()

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            flush()
            continue
        if line[0] == "=" and line[-1] == "=":
            flush()
            title = line.strip("=").strip()
            if title:
                paragraphs.append(title)
            continue
        if line[0] in "*#":
            flush()
            item = re.sub(r"\s+", " ", line.lstrip("*# ").strip())
            if item:
                items.append(item)
            continue
        if re.match(r"retrieved from\b", line, re.I) or FIELD_LINE.match(line):
            continue
        if not paragraphs and not block and NAME_AGE_LINE.match(line):
            continue
        block.append(line.lstrip(":; "))
    flush()
    return {"paragraphs": [p for p in paragraphs if p], "items": items}


def transcluded_titles(wikitext):
    return sorted({m.group(1).strip() for m in TRANSCLUSION.finditer(wikitext)})


def subpage_body(text):
    """The 'Survivor' narrative of a season subpage, with inner headings demoted to level 5."""
    split = split_sections(text)
    parts = []
    inside = False
    for sec in split["sections"]:
        if sec["level"] == 2:
            inside = sec["title"].casefold() == "survivor"
            if inside:
                parts.append(sec["body"])
        elif inside:
            parts.append(f"\n====={sec['title']}=====\n" + sec["body"])
    return "\n".join(parts) if parts else ""


def expand_transclusions(wikitext, pages):
    """Replace {{:Title}} with that subpage's Survivor narrative; unknown pages vanish."""
    def body(m):
        text = pages.get(m.group(1).strip(), "")
        text = re.sub(r"<noinclude>.*?</noinclude>", "", text, flags=re.S | re.I)
        text = re.sub(r"</?includeonly>", "", text, flags=re.I)
        return subpage_body(text)
    return TRANSCLUSION.sub(body, wikitext)
