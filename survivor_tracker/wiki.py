import re
import time
from pathlib import Path

import httpx

from . import parse

API = "https://survivor.fandom.com/api.php"
USER_AGENT = "survivor-tracker/0.1 (+https://github.com/bridgemouse/survivor-tracker)"
BATCH = 20
ATTEMPTS = 3
MAX_RETRY_AFTER = 30.0


def scale_url(url, width):
    marker = "/revision/latest"
    if marker not in url:
        return url
    return url.replace(marker, f"{marker}/scale-to-width-down/{width}", 1)


TRIBE_LINE = re.compile(r"\[\[[^|\]]+\|<font style=\"([^\"]*)\">([^<]+)</font>\]\]")
CSS_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}|[a-zA-Z]+")


def parse_tribe_line(line):
    """{name, color, text_color} from an expanded tribeicon template, or None.

    Only plain colour values are accepted, since they are used as CSS in the browser.
    """
    m = TRIBE_LINE.search(line)
    if not m:
        return None
    pairs = (part.split(":", 1) for part in m.group(1).split(";") if ":" in part)
    style = {k.strip(): v.strip() for k, v in pairs}
    color, text = style.get("background", ""), style.get("color", "white")
    if not (CSS_COLOR.fullmatch(color) and CSS_COLOR.fullmatch(text)):
        return None
    return {"name": m.group(2).strip(), "color": color, "text_color": text}


class WikiClient:
    def __init__(self, client=None, delay=0.25, retry_base=1.0):
        self._client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True
        )
        self._delay = delay
        self._retry_base = retry_base
        self.sleep = time.sleep  # tests stub this

    def _retry_wait(self, response, attempt):
        header = response.headers.get("Retry-After") if response is not None else None
        try:
            if header is not None:
                return min(max(float(header), 0.0), MAX_RETRY_AFTER)
        except ValueError:
            pass
        return self._retry_base * 2 ** attempt

    def _request(self, url, params=None):
        """GET with pacing and up to ATTEMPTS tries on 429/5xx/transport errors."""
        for attempt in range(ATTEMPTS):
            if self._delay:
                self.sleep(self._delay)
            last = attempt == ATTEMPTS - 1
            try:
                r = self._client.get(url, params=params)
            except httpx.TransportError:
                if last:
                    raise
                self.sleep(self._retry_wait(None, attempt))
                continue
            if (r.status_code == 429 or r.status_code >= 500) and not last:
                self.sleep(self._retry_wait(r, attempt))
                continue
            r.raise_for_status()
            return r

    def _get(self, **params):
        params["format"] = "json"
        return self._request(API, params).json()

    def season_page_title(self, number):
        data = self._get(action="expandtemplates", text="{{S|%d}}" % number, prop="wikitext")
        return parse.season_page_title(data["expandtemplates"]["wikitext"])

    def tribe_styles(self, keys):
        """{key: {name, color, text_color}} for the tribe keys used in cast tables."""
        if not keys:
            return {}
        text = "\n".join("%d@@{{tribeicon|%s}}" % (i, k) for i, k in enumerate(keys))
        data = self._get(action="expandtemplates", text=text, prop="wikitext")
        out = {}
        for line in data["expandtemplates"]["wikitext"].split("\n"):
            index, sep, rest = line.partition("@@")
            style = parse_tribe_line(rest) if sep and index.isdigit() else None
            if style:
                out[keys[int(index)]] = style
        return out

    def pages(self, titles):
        """Return {requested_title: (final_title, wikitext)}; missing pages are omitted."""
        out = {}
        for i in range(0, len(titles), BATCH):
            batch = titles[i:i + BATCH]
            data = self._get(
                action="query", titles="|".join(batch), prop="revisions",
                rvprop="content", rvslots="main", redirects=1,
            )["query"]
            normalized = {n["from"]: n["to"] for n in data.get("normalized", [])}
            redirects = {r["from"]: r["to"] for r in data.get("redirects", [])}
            by_title = {}
            for page in data.get("pages", {}).values():
                if "revisions" in page:
                    by_title[page["title"]] = page["revisions"][0]["slots"]["main"]["*"]
            for requested in batch:
                title = normalized.get(requested, requested)
                title = redirects.get(title, title)
                if title in by_title:
                    out[requested] = (title, by_title[title])
        return out

    def file_urls(self, names):
        out = {}
        for i in range(0, len(names), 40):
            batch = names[i:i + 40]
            data = self._get(
                action="query", titles="|".join("File:" + n for n in batch),
                prop="imageinfo", iiprop="url",
            )["query"]
            normalized = {n["from"]: n["to"] for n in data.get("normalized", [])}
            by_title = {p["title"]: p for p in data.get("pages", {}).values()}
            for name in batch:
                title = normalized.get("File:" + name, "File:" + name)
                info = by_title.get(title, {}).get("imageinfo")
                if info:
                    out[name] = info[0]["url"]
        return out

    def download(self, url, dest):
        r = self._request(url)
        Path(dest).write_bytes(r.content)
