"""Survivor Tracker MCP: a thin wrapper over the tracker REST API.

Redaction happens in the API, so this server cannot read winners or finish order
for seasons that are not marked watched.
"""
import os

import httpx
from fastmcp import FastMCP

# The tools have no cookie. This header speaks for the first household, the owner's.
client = httpx.Client(
    base_url=os.environ.get("SURVIVOR_API_URL", "http://localhost:8200"), timeout=30,
    headers={"X-Household": "1"},
)


def _call(method, path, **kwargs):
    try:
        response = client.request(method, path, **kwargs)
    except httpx.HTTPError:
        return {"error": "tracker unreachable"}
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        return {"error": str(detail)}
    return response.json()


def list_seasons(status=None, theme=None, from_season=None, to_season=None):
    """List seasons. status: unwatched|in_progress|watched. theme: 'returnee'."""
    params = {k: v for k, v in
              {"status": status, "theme": theme, "from": from_season, "to": to_season}.items()
              if v is not None}
    data = _call("GET", "/api/seasons", params=params)
    return data if isinstance(data, dict) else {"seasons": data}


def get_season(number):
    """Get one season with its cast. Winners/finish order appear only if the season is watched."""
    return _call("GET", f"/api/seasons/{int(number)}")


def set_season_status(number, status, confirm_user_finished=False):
    """Set a season to unwatched, in_progress, or watched.

    Marking a season watched reveals its winner and finish order. Only do this when
    the user has said in this conversation that they finished the season, then call again
    with confirm_user_finished=True. Without it, status 'watched' is refused.
    """
    if status == "watched" and not confirm_user_finished:
        return {"error": "Marking a season watched reveals its winner and finish order. "
                         "Only do this when the user has said in this conversation that they finished the season, "
                         "then call again with confirm_user_finished=True."}
    return _call("PUT", f"/api/seasons/{int(number)}/status", json={"status": status})


def search_person(query):
    """Find castaways by name. Appearance links are limited to watched seasons."""
    data = _call("GET", "/api/search", params={"q": query})
    return data if isinstance(data, dict) else {"people": data}


def refresh_data():
    """Re-run the scraper. Returns the job status (counts only)."""
    started = _call("POST", "/api/refresh", json={})
    if isinstance(started, dict) and started.get("error") not in (None, "refresh already running"):
        return started
    return {"status": _call("GET", "/api/refresh/status")}


mcp = FastMCP("survivor")
for _tool in (list_seasons, get_season, set_season_status, search_person, refresh_data):
    mcp.tool()(_tool)

if __name__ == "__main__":
    mcp.run()
