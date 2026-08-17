"""robots.txt fetching, caching, and rule evaluation.

Cache layering: an in-memory dict of parsed rules for this process, backed
by CrawlStore for cross-run persistence (so a resumed crawl doesn't re-fetch
robots.txt for every domain it already visited).
"""

from __future__ import annotations

from urllib.robotparser import RobotFileParser

import httpx

from crawler.url_utils import extract_domain
from storage.crawl_store import CrawlStore


def _disallow_all() -> RobotFileParser:
    parser = RobotFileParser()
    parser.parse(["User-agent: *", "Disallow: /"])
    return parser


def _allow_all() -> RobotFileParser:
    parser = RobotFileParser()
    parser.parse([])
    return parser


class RobotsCache:
    def __init__(
        self,
        store: CrawlStore,
        user_agent: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self._store = store
        self._user_agent = user_agent
        self._client = httpx.Client(
            headers={"User-Agent": user_agent}, timeout=timeout, transport=transport
        )
        self._parsers: dict[str, RobotFileParser] = {}

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> RobotsCache:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def is_allowed(self, url: str) -> bool:
        return self._parser_for(url).can_fetch(self._user_agent, url)

    def crawl_delay(self, url: str) -> float | None:
        return self._parser_for(url).crawl_delay(self._user_agent)

    def _parser_for(self, url: str) -> RobotFileParser:
        domain = extract_domain(url)
        if domain in self._parsers:
            return self._parsers[domain]

        cached = self._store.get_domain(domain)
        if cached is not None and cached.robots_txt is not None:
            parser = RobotFileParser()
            parser.parse(cached.robots_txt.splitlines())
            self._parsers[domain] = parser
            return parser

        parser = self._fetch_and_cache(url, domain)
        self._parsers[domain] = parser
        return parser

    def _fetch_and_cache(self, url: str, domain: str) -> RobotFileParser:
        robots_url = str(httpx.URL(url).copy_with(path="/robots.txt", query=None, fragment=None))
        try:
            response = self._client.get(robots_url)
        except httpx.HTTPError:
            # Transient failure — stay conservative for this run, but don't
            # persist it: a resumed crawl should retry once the outage clears.
            return _disallow_all()

        if response.status_code == 404:
            text = ""
        elif response.is_server_error:
            return _disallow_all()  # same reasoning as the network-error case above
        elif response.is_client_error:
            text = "User-agent: *\nDisallow: /"  # e.g. 401/403 — be conservative, this is cacheable
        else:
            text = response.text

        parser = RobotFileParser()
        parser.parse(text.splitlines())
        self._store.set_robots(domain, text, parser.crawl_delay(self._user_agent))
        return parser
