"""Single URL in, HTML out. Politeness (robots + rate limiting) lives here,
not bolted on around the crawl loop, so nothing can call the network without
going through it.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

from crawler.rate_limiter import RateLimiter
from crawler.robots import RobotsCache
from crawler.url_utils import extract_domain


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int | None
    final_url: str | None  # set only on a 3xx response (Location, resolved)
    content_type: str | None
    html: str | None
    error: str | None


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        timeout: float,
        default_delay: float,
        robots: RobotsCache,
        rate_limiter: RateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self._robots = robots
        self._rate_limiter = rate_limiter or RateLimiter(default_delay)
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Fetcher:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def fetch(self, url: str) -> FetchResult:
        if not self._robots.is_allowed(url):
            return FetchResult(url, None, None, None, None, "disallowed by robots.txt")

        domain = extract_domain(url)
        self._rate_limiter.wait(domain, self._robots.crawl_delay(url))

        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            return FetchResult(url, None, None, None, None, f"{type(exc).__name__}: {exc}")

        content_type = response.headers.get("content-type")

        if response.is_redirect:
            location = response.headers.get("location")
            final_url = urljoin(url, location) if location else None
            return FetchResult(url, response.status_code, final_url, content_type, None, None)

        if response.is_success:
            return FetchResult(url, response.status_code, None, content_type, response.text, None)

        return FetchResult(
            url, response.status_code, None, content_type, None, f"HTTP {response.status_code}"
        )
