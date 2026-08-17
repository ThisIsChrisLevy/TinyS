from crawler.crawl import crawl
from crawler.fetcher import FetchResult
from storage.crawl_store import CrawlStore


class FakeFetcher:
    """Stands in for the real Fetcher so these tests exercise crawl.py's
    frontier/dedup/depth logic against a known site graph, without any
    network or robots/rate-limit plumbing.
    """

    def __init__(self, pages: dict[str, FetchResult]):
        self._pages = pages
        self.fetched_urls: list[str] = []

    def fetch(self, url: str) -> FetchResult:
        self.fetched_urls.append(url)
        return self._pages[url]


def _html(url: str, links: list[str]) -> FetchResult:
    body = "".join(f'<a href="{link}">x</a>' for link in links)
    return FetchResult(url, 200, None, "text/html", f"<html><body>{body}</body></html>", None)


def _error(url: str, status_code: int, error: str) -> FetchResult:
    return FetchResult(url, status_code, None, None, None, error)


def _redirect(url: str, final_url: str) -> FetchResult:
    return FetchResult(url, 301, final_url, None, None, None)


def test_crawls_breadth_first_within_domain_and_depth_limit(tmp_path):
    pages = {
        "https://example.com/": _html(
            "https://example.com/", ["/a", "/b", "https://other.com/x"]
        ),
        "https://example.com/a": _html("https://example.com/a", ["/c"]),
        "https://example.com/b": _html("https://example.com/b", ["/a", "/d"]),  # /a repeated
        "https://example.com/c": _html("https://example.com/c", ["/e"]),  # /e would be depth 3
        "https://example.com/d": _html("https://example.com/d", []),
    }
    fetcher = FakeFetcher(pages)

    with CrawlStore(tmp_path / "crawl.db") as store:
        crawl("https://example.com/", max_depth=2, store=store, fetcher=fetcher)
        done_urls = {url for url, _ in store.iter_pages()}

    assert done_urls == set(pages.keys())
    assert "https://other.com/x" not in fetcher.fetched_urls  # off-domain, never fetched
    assert "https://example.com/e" not in fetcher.fetched_urls  # beyond max_depth
    assert fetcher.fetched_urls.count("https://example.com/a") == 1  # deduped


def test_redirect_target_enqueued_at_same_depth(tmp_path):
    pages = {
        "https://example.com/": _redirect("https://example.com/", "https://example.com/new"),
        "https://example.com/new": _html("https://example.com/new", ["/deep"]),
        "https://example.com/deep": _html("https://example.com/deep", []),
    }
    fetcher = FakeFetcher(pages)

    with CrawlStore(tmp_path / "crawl.db") as store:
        # max_depth=1: if the redirect consumed depth, /deep (a link found on
        # a depth-0-equivalent page) would be excluded. It shouldn't be.
        crawl("https://example.com/", max_depth=1, store=store, fetcher=fetcher)
        done_urls = {url for url, _ in store.iter_pages()}

    assert done_urls == {"https://example.com/new", "https://example.com/deep"}


def test_failed_fetch_is_marked_failed_not_retried_as_pending(tmp_path):
    pages = {"https://example.com/": _error("https://example.com/", 404, "HTTP 404")}
    fetcher = FakeFetcher(pages)

    with CrawlStore(tmp_path / "crawl.db") as store:
        crawl("https://example.com/", max_depth=2, store=store, fetcher=fetcher)
        assert store.get_status("https://example.com/") == "failed"
        assert list(store.iter_pages()) == []  # failed fetches aren't "pages"


def test_resumes_after_simulated_crash(tmp_path):
    db_path = tmp_path / "crawl.db"
    pages = {
        "https://example.com/": _html("https://example.com/", ["/a", "/b"]),
        "https://example.com/a": _html("https://example.com/a", []),
        "https://example.com/b": _html("https://example.com/b", []),
    }

    class CrashingFetcher(FakeFetcher):
        def fetch(self, url):
            if url == "https://example.com/b":
                raise RuntimeError("simulated crash")
            return super().fetch(url)

    crashing_fetcher = CrashingFetcher(pages)
    with CrawlStore(db_path) as store:
        try:
            crawl("https://example.com/", max_depth=1, store=store, fetcher=crashing_fetcher)
        except RuntimeError:
            pass  # process "died" mid-fetch, same as a kill -9
        assert store.get_status("https://example.com/b") == "in_progress"

    # A fresh process reopens the same db with a working fetcher.
    fetcher2 = FakeFetcher(pages)
    with CrawlStore(db_path) as store:
        crawl("https://example.com/", max_depth=1, store=store, fetcher=fetcher2)
        done_urls = {url for url, _ in store.iter_pages()}

    assert done_urls == set(pages.keys())
    # Already-completed pages must not be re-fetched on resume.
    assert "https://example.com/" not in fetcher2.fetched_urls
    assert "https://example.com/a" not in fetcher2.fetched_urls
    assert "https://example.com/b" in fetcher2.fetched_urls


def test_non_html_content_type_is_not_scanned_for_links(tmp_path):
    pages = {
        "https://example.com/": FetchResult(
            "https://example.com/",
            200,
            None,
            "application/pdf",
            '<a href="/should-not-be-followed">x</a>',
            None,
        ),
    }
    fetcher = FakeFetcher(pages)

    with CrawlStore(tmp_path / "crawl.db") as store:
        crawl("https://example.com/", max_depth=2, store=store, fetcher=fetcher)

    assert "https://example.com/should-not-be-followed" not in fetcher.fetched_urls
