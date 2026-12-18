import httpx

import server


def use(handler):
    server.client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://tracker")


def test_list_seasons_builds_query():
    seen = {}
    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[{"number": 1}])
    use(handler)
    out = server.list_seasons(status="watched", theme="returnee", from_season=5, to_season=20)
    assert out == {"seasons": [{"number": 1}]}
    assert "status=watched" in seen["url"] and "theme=returnee" in seen["url"]
    assert "from=5" in seen["url"] and "to=20" in seen["url"]


def test_get_season():
    use(lambda r: httpx.Response(200, json={"number": 19, "cast": []}))
    assert server.get_season(19) == {"number": 19, "cast": []}


def test_set_season_status():
    seen = {}
    def handler(request):
        seen["method"], seen["body"] = request.method, request.content
        return httpx.Response(200, json={"number": 19, "status": "watched"})
    use(handler)
    assert server.set_season_status(19, "watched", confirm_user_finished=True)["status"] == "watched"
    assert seen["method"] == "PUT" and b"watched" in seen["body"]


def test_set_season_watched_requires_confirmation_and_skips_the_api():
    calls = []
    use(lambda r: calls.append(r) or httpx.Response(200, json={"status": "watched"}))
    out = server.set_season_status(19, "watched")
    assert out == {"error": "Marking a season watched reveals its winner and finish order. "
                            "Only do this when the user has said in this conversation that they finished the season, "
                            "then call again with confirm_user_finished=True."}
    assert calls == []
    assert server.set_season_status(19, "watched", confirm_user_finished=False) == out
    assert calls == []


def test_set_season_other_statuses_need_no_confirmation():
    use(lambda r: httpx.Response(200, json={"number": 19, "status": "in_progress"}))
    assert server.set_season_status(19, "in_progress")["status"] == "in_progress"
    assert server.set_season_status(19, "unwatched")["status"] == "in_progress"


def test_set_season_status_docstring_states_the_guard():
    assert "confirm_user_finished" in server.set_season_status.__doc__
    assert "finished the season" in server.set_season_status.__doc__


def test_search_person():
    use(lambda r: httpx.Response(200, json=[{"name": "Bob"}]))
    assert server.search_person("bob") == {"people": [{"name": "Bob"}]}


def test_refresh_data_starts_then_reports_status():
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            return httpx.Response(202, json={"started": True})
        return httpx.Response(200, json={"state": "running"})
    use(handler)
    out = server.refresh_data()
    assert out["status"]["state"] == "running"
    assert calls[0] == ("POST", "/api/refresh")


def test_refresh_data_already_running_is_not_an_error():
    def handler(request):
        if request.method == "POST":
            return httpx.Response(409, json={"detail": "refresh already running"})
        return httpx.Response(200, json={"state": "running"})
    use(handler)
    assert server.refresh_data()["status"]["state"] == "running"


def test_unreachable_returns_plain_error():
    def handler(request):
        raise httpx.ConnectError("boom")
    use(handler)
    assert server.get_season(1) == {"error": "tracker unreachable"}


def test_http_error_returns_message():
    use(lambda r: httpx.Response(404, json={"detail": "season not found"}))
    assert server.get_season(99) == {"error": "season not found"}


def test_the_tools_speak_for_the_first_household():
    import importlib
    assert importlib.reload(server).client.headers["X-Household"] == "1"  # other tests swap the client
