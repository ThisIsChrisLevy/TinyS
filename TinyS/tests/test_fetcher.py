import httpx
import pytest

from crawler.fetcher import Fetcher
from crawler.robots import RobotsCache
from storage.crawl_store import CrawlStore


@pytest.fixture
def store(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as s:
        yield s


def _allow_all_robots(store):
    def handler(request):
        return httpx.Response(200, text="")  # empty robots.txt => allow everything

    return RobotsCache(store, "TestBot/1.0", transport=httpx.MockTransport(handler))


def _fetcher(store, page_handler, robots=None, rate_limiter=None):
    return Fetcher(
        user_agent="TestBot/1.0",
        timeout=5.0,
        default_delay=0.0,
        robots=robots or _allow_all_robots(store),
        rate_limiter=rate_limiter,
        transport=httpx.MockTransport(page_handler),
    )


class RecordingRateLimiter:
    def __init__(self):
        self.calls = []

    def wait(self, domain, delay_override=None):
        self.calls.append((domain, delay_override))


def test_fetch_success(store):
    def handler(request):
        return httpx.Response(200, text="<html>hi</html>", headers={"content-type": "text/html"})

    result = _fetcher(store, handler).fetch("https://example.com/")
    assert result.status_code == 200
    assert result.html == "<html>hi</html>"
    assert result.content_type == "text/html"
    assert result.error is None
    assert result.final_url is None


def test_fetch_404(store):
    def handler(request):
        return httpx.Response(404)

    result = _fetcher(store, handler).fetch("https://example.com/missing")
    assert result.status_code == 404
    assert result.html is None
    assert result.error == "HTTP 404"


def test_fetch_server_error(store):
    def handler(request):
        return httpx.Response(500)

    result = _fetcher(store, handler).fetch("https://example.com/")
    assert result.status_code == 500
    assert result.error == "HTTP 500"


def test_fetch_redirect_is_not_followed_automatically(store):
    def handler(request):
        return httpx.Response(301, headers={"location": "/new-page"})

    result = _fetcher(store, handler).fetch("https://example.com/old-page")
    assert result.status_code == 301
    assert result.final_url == "https://example.com/new-page"
    assert result.html is None
    assert result.error is None


def test_fetch_network_error(store):
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    result = _fetcher(store, handler).fetch("https://example.com/")
    assert result.status_code is None
    assert "ConnectError" in result.error


def test_fetch_respects_robots_disallow_and_makes_no_request(store):
    # Pre-seed the DB cache with a full disallow so RobotsCache never hits
    # the network either — this proves both the robots check AND the page
    # fetch are skipped entirely, not just that the result looks disallowed.
    store.set_robots("example.com", "User-agent: *\nDisallow: /", crawl_delay=None)

    def fail_if_called(request):
        raise AssertionError("should not be called — robots.txt disallows this URL")

    robots = RobotsCache(store, "TestBot/1.0", transport=httpx.MockTransport(fail_if_called))
    result = _fetcher(store, fail_if_called, robots=robots).fetch("https://example.com/private")
    assert result.error == "disallowed by robots.txt"
    assert result.status_code is None


def test_fetch_passes_crawl_delay_to_rate_limiter(store):
    store.set_robots("example.com", "User-agent: *\nCrawl-delay: 5\n", crawl_delay=5.0)
    robots_transport = httpx.MockTransport(lambda r: httpx.Response(200))
    robots = RobotsCache(store, "TestBot/1.0", transport=robots_transport)
    spy = RecordingRateLimiter()

    def handler(request):
        return httpx.Response(200, text="ok")

    _fetcher(store, handler, robots=robots, rate_limiter=spy).fetch("https://example.com/")
    assert spy.calls == [("example.com", 5.0)]
