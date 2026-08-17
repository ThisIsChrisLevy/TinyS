import httpx
import pytest

from crawler.robots import RobotsCache
from storage.crawl_store import CrawlStore


@pytest.fixture
def store(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as s:
        yield s


def _cache(store, handler, user_agent="TestBot/1.0"):
    return RobotsCache(store, user_agent, transport=httpx.MockTransport(handler))


def test_allows_and_disallows_by_path(store):
    def handler(request):
        return httpx.Response(200, text="User-agent: *\nDisallow: /admin\n")

    cache = _cache(store, handler)
    assert cache.is_allowed("https://example.com/") is True
    assert cache.is_allowed("https://example.com/admin/secret") is False


def test_missing_robots_txt_allows_everything(store):
    def handler(request):
        return httpx.Response(404)

    cache = _cache(store, handler)
    assert cache.is_allowed("https://example.com/anything") is True


def test_client_error_disallows_and_is_cached(store):
    def handler(request):
        return httpx.Response(403)

    cache = _cache(store, handler)
    assert cache.is_allowed("https://example.com/") is False

    cached = store.get_domain("example.com")
    assert cached.robots_txt == "User-agent: *\nDisallow: /"


def test_server_error_disallows_but_is_not_cached(store):
    def handler(request):
        return httpx.Response(500)

    cache = _cache(store, handler)
    assert cache.is_allowed("https://example.com/") is False
    assert store.get_domain("example.com") is None


def test_network_error_disallows_but_is_not_cached(store):
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    cache = _cache(store, handler)
    assert cache.is_allowed("https://example.com/") is False
    assert store.get_domain("example.com") is None


def test_crawl_delay_is_parsed(store):
    def handler(request):
        return httpx.Response(200, text="User-agent: *\nCrawl-delay: 5\n")

    cache = _cache(store, handler)
    assert cache.crawl_delay("https://example.com/") == 5.0


def test_robots_txt_fetched_once_per_domain(store):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, text="User-agent: *\n")

    cache = _cache(store, handler)
    cache.is_allowed("https://example.com/one")
    cache.is_allowed("https://example.com/two")
    assert calls["n"] == 1


def test_reuses_db_cache_across_process_restart(store, tmp_path):
    def handler(request):
        return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")

    first = _cache(store, handler)
    first.is_allowed("https://example.com/")  # populates the DB cache

    def fail_if_called(request):
        raise AssertionError("should not hit the network — robots.txt is DB-cached")

    second = RobotsCache(store, "TestBot/1.0", transport=httpx.MockTransport(fail_if_called))
    assert second.is_allowed("https://example.com/public") is True
    assert second.is_allowed("https://example.com/private") is False
