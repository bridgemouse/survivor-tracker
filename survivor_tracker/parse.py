import re

CAST_HEADERS = ("Castaways", "Contestants", "Cast")


def extract_template(text, name):
    start = text.find("{{" + name)
    if start < 0:
        return None
    depth = 0
    i = start
    while i < len(text) - 1:
        two = text[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
        elif two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return text[start:i]
        else:
            i += 1
    return None


def infobox_fields(text, name):
    block = extract_template(text, name)
    if block is None:
        return {}
    fields = {}
    current = None
    for line in block[2:-2].split("\n")[1:]:
        m = re.match(r"^\|\s*(\w+)\s*=\s*(.*)$", line)
        if m:
            current = m.group(1)
            fields[current] = m.group(2)
        elif current is not None:
            fields[current] += "\n" + line
    return {k: v.strip() for k, v in fields.items()}


def clean_wiki(value):
    value = re.sub(r"<!--.*?-->", "", value, flags=re.S)
    value = re.sub(r"<ref[^>]*/>", "", value)
    value = re.sub(r"<ref[^>]*>.*?</ref>", "", value, flags=re.S)
    value = re.sub(r"\{\{wp\|([^|}]+)(?:\|([^}]+))?\}\}", lambda m: m.group(2) or m.group(1), value)
    value = re.sub(r"\{\{[^}]*\}\}", "", value)
    value = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", value)
    value = re.sub(r";?\s*<br\s*/?>", "; ", value)
    value = re.sub(r"\s+", " ", value).strip(" ,;")
    return value


def season_page_title(expanded):
    m = re.search(r"\[\[([^\]|]+)", expanded)
    return m.group(1).strip() if m else None


def season_title_from_page(page_title, number):
    m = re.match(r"Survivor(?: \d+)?:\s*(.+)$", page_title)
    return m.group(1).strip() if m else f"Season {number}"


def first_image(value):
    """The first image file named in an infobox field (it may be a tabber of versions)."""
    m = IMAGE_RE.search(value)
    return m.group(1).strip() if m else None


def parse_season(text, page_title, number):
    f = infobox_fields(text, "Season")
    if not f:
        return None
    year = re.search(r"\b(?:19|20)\d{2}\b", f.get("seasonrun", ""))
    return {
        "number": number,
        "title": season_title_from_page(page_title, number),
        "year": int(year.group(0)) if year else None,
        "location": clean_wiki(f.get("location", "")),
        # Only whether the infobox names a winner; the name itself is never returned.
        "winner_declared": bool(clean_wiki(f.get("winner", ""))),
        "logo": first_image(f.get("image", "")),
    }


def parse_cast_rows(text):
    pattern = r"==\s*(?:%s)\s*==(.*?)(?=\n==[^=])" % "|".join(CAST_HEADERS)
    m = re.search(pattern, text, re.S)
    if not m:
        return []
    rows = []
    for chunk in m.group(1).split("\n|-"):
        link = re.search(r"'''\[\[([^\]|]+)(?:\|([^\]]+))?\]\]'''", chunk)
        if not link:
            continue
        title = link.group(1).strip()
        name = (link.group(2) or title).strip()
        age = hometown = occupation = None
        small = re.search(r"<small>(.*?)</small>", chunk, re.S)
        if small:
            parts = re.split(r"<br\s*/?>", small.group(1))
            am = re.match(r"(\d+)\s*,\s*(.*)$", parts[0].strip())
            if am:
                age, hometown = int(am.group(1)), am.group(2).strip()
            if len(parts) > 1:
                occupation = clean_wiki(parts[1])
        tribe = re.search(r"\{\{tribebox2?\|([^}|]+)", chunk)
        tribe = tribe.group(1).strip() if tribe else None
        thumb = re.search(r"\[\[(?:image|file):([^|\]]+)\|", chunk, re.I)
        rows.append({
            "wiki_title": title,
            "name": name,
            "age": age,
            "hometown": hometown,
            "occupation": occupation,
            "thumb": thumb.group(1).strip() if thumb else None,
            "tribe": None if tribe in (None, "out", "outrow") else tribe,
        })
    return rows


def parse_place(value):
    v = clean_wiki(value).lower()
    m = re.search(r"(\d+)\s*/\s*\d+", v)
    if m:
        return int(m.group(1))
    if re.search(r"\b(winner|sole survivor)\b", v):
        return 1
    if re.search(r"runner[- ]up", v):
        return 2
    m = re.match(r"(\d+)(?:st|nd|rd|th)\b", v)
    return int(m.group(1)) if m else None


IMAGE_RE = re.compile(r"([^\[\]|=:<>\n]+?\.(?:jpe?g|png|webp))", re.I)


def pick_image(value, season_number):
    candidates = [c.strip() for c in IMAGE_RE.findall(value)]
    prefix = f"s{season_number} ".lower()
    for c in candidates:
        if c.lower().startswith(prefix):
            return c
    return candidates[0] if len(candidates) == 1 else None


def parse_castaway(text, season_number):
    f = infobox_fields(text, "Contestant")
    if not f:
        return None
    suffix = None
    for key, value in f.items():
        m = re.fullmatch(r"season(\d*)", key)
        if not m:
            continue
        sm = re.fullmatch(r"\{\{S2\|(\d+)\}\}", value.strip())
        if sm and int(sm.group(1)) == season_number:
            suffix = m.group(1)
            break
    if suffix is None:
        return None
    return {
        "image": pick_image(f.get("image", ""), season_number),
        "place": parse_place(f.get("place" + suffix, "")),
        "hometown": clean_wiki(f.get("hometown", "")) or None,
        "occupation": clean_wiki(f.get("occupation", "")) or None,
    }
