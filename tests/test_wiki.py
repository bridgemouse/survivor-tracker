import pytest
import httpx

from survivor_tracker.wiki import WikiClient, scale_url


def make_client(handler):
    transport = httpx.MockTransport(handler)
    return WikiClient(client=httpx.Client(transport=transport), delay=0)


def test_scale_url_inserts_width():
    url = "https://static.wikia.nocookie.net/survivor/images/a/a3/X.jpg/revision/latest?cb=1"
    assert scale_url(url, 400) == "https://static.wikia.nocookie.net/survivor/images/a/a3/X.jpg/revision/latest/scale-to-width-down/400?cb=1"
    assert scale_url("https://x/y.jpg", 400) == "https://x/y.jpg"


def test_season_page_title():
    def handler(request):
        assert request.url.params["action"] == "expandtemplates"
        assert request.url.params["text"] == "{{S|18}}"
        return httpx.Response(200, json={"expandtemplates": {"wikitext": "''[[Survivor: Tocantins]]''"}})
    assert make_client(handler).season_page_title(18) == "Survivor: Tocantins"


def test_pages_resolves_normalization_and_redirects():
    def handler(request):
        return httpx.Response(200, json={"query": {
            "normalized": [{"from": "ab cole", "to": "Ab cole"}],
            "redirects": [{"from": "Ab cole", "to": "A.B. Cole"}],
            "pages": {"1": {"title": "A.B. Cole", "revisions": [{"slots": {"main": {"*": "BODY"}}}]}},
        }})
    result = make_client(handler).pages(["ab cole"])
    assert result == {"ab cole": ("A.B. Cole", "BODY")}


def test_pages_missing_page_is_omitted():
    def handler(request):
        return httpx.Response(200, json={"query": {"pages": {"-1": {"title": "Nope", "missing": ""}}}})
    assert make_client(handler).pages(["Nope"]) == {}


def test_file_urls():
    def handler(request):
        return httpx.Response(200, json={"query": {
            "normalized": [{"from": "File:S18_x.jpg", "to": "File:S18 x.jpg"}],
            "pages": {"5": {"title": "File:S18 x.jpg", "imageinfo": [{"url": "https://img/x.jpg"}]}},
        }})
    assert make_client(handler).file_urls(["S18_x.jpg"]) == {"S18_x.jpg": "https://img/x.jpg"}


def test_download_writes_file(tmp_path):
    client = make_client(lambda request: httpx.Response(200, content=b"IMG"))
    dest = tmp_path / "a.jpg"
    client.download("https://img/x.jpg", dest)
    assert dest.read_bytes() == b"IMG"


def make_retry_client(handler, **kw):
    sleeps = []
    client = WikiClient(client=httpx.Client(transport=httpx.MockTransport(handler)), delay=0,
                        retry_base=kw.pop("retry_base", 1.0), **kw)
    client.sleep = sleeps.append
    return client, sleeps


def sequence(*responses):
    calls = []

    def handler(request):
        calls.append(request)
        item = responses[min(len(calls), len(responses)) - 1]
        if isinstance(item, Exception):
            raise item
        return item
    handler.calls = calls
    return handler


def test_get_retries_429_then_succeeds_with_backoff():
    handler = sequence(httpx.Response(429), httpx.Response(200, json={"expandtemplates": {"wikitext": "[[Survivor: X]]"}}))
    client, sleeps = make_retry_client(handler)
    assert client.season_page_title(1) == "Survivor: X"
    assert len(handler.calls) == 2
    assert sleeps == [1.0]


def test_backoff_doubles_and_gives_up_after_three_attempts():
    handler = sequence(httpx.Response(503), httpx.Response(500), httpx.Response(502))
    client, sleeps = make_retry_client(handler, retry_base=2.0)
    with pytest.raises(httpx.HTTPStatusError) as e:
        client.season_page_title(1)
    assert e.value.response.status_code == 502
    assert len(handler.calls) == 3
    assert sleeps == [2.0, 4.0]


def test_retry_after_header_is_honoured_and_capped():
    handler = sequence(httpx.Response(429, headers={"Retry-After": "7"}),
                       httpx.Response(429, headers={"Retry-After": "999"}),
                       httpx.Response(200, json={"expandtemplates": {"wikitext": "[[Survivor: X]]"}}))
    client, sleeps = make_retry_client(handler)
    client.season_page_title(1)
    assert sleeps == [7.0, 30.0]


def test_non_retryable_status_is_not_retried():
    handler = sequence(httpx.Response(404))
    client, sleeps = make_retry_client(handler)
    with pytest.raises(httpx.HTTPStatusError):
        client.season_page_title(1)
    assert len(handler.calls) == 1 and sleeps == []


def test_transport_errors_are_retried():
    handler = sequence(httpx.ConnectError("boom"),
                       httpx.Response(200, json={"expandtemplates": {"wikitext": "[[Survivor: X]]"}}))
    client, sleeps = make_retry_client(handler)
    assert client.season_page_title(1) == "Survivor: X"
    assert len(handler.calls) == 2


def test_download_retries_too(tmp_path):
    handler = sequence(httpx.Response(429), httpx.Response(200, content=b"IMG"))
    client, sleeps = make_retry_client(handler)
    dest = tmp_path / "a.jpg"
    client.download("https://img/x.jpg", dest)
    assert dest.read_bytes() == b"IMG" and len(handler.calls) == 2
