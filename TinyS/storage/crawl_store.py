"""Data access layer for crawl.db: the frontier (dedup + BFS queue), fetched
pages, and per-domain robots/rate-limit state.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from storage.schema import init_crawl_db


@dataclass(frozen=True)
class FrontierEntry:
    id: int
    url: str
    domain: str
    depth: int
    status: str


@dataclass(frozen=True)
class DomainState:
    domain: str
    robots_txt: str | None
    robots_fetched_at: float | None
    crawl_delay: float | None
    last_request_at: float | None


class CrawlStore:
    def __init__(self, path: str | Path):
        self._conn = init_crawl_db(path)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> CrawlStore:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- frontier --------------------------------------------------------

    def add_frontier_url(self, url: str, domain: str, depth: int) -> bool:
        """Insert a normalized URL into the frontier if it hasn't been seen
        before. Returns True if it was newly added, False if it was already
        present (frontier.url uniqueness IS the seen-set).
        """
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO frontier (url, domain, depth, discovered_at) "
            "VALUES (?, ?, ?, ?)",
            (url, domain, depth, time.time()),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def next_pending(self) -> FrontierEntry | None:
        row = self._conn.execute(
            "SELECT id, url, domain, depth, status FROM frontier "
            "WHERE status = 'pending' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        return FrontierEntry(*row) if row else None

    def get_status(self, url: str) -> str | None:
        row = self._conn.execute(
            "SELECT status FROM frontier WHERE url = ?", (url,)
        ).fetchone()
        return row[0] if row else None

    def mark_in_progress(self, frontier_id: int) -> None:
        self._set_status(frontier_id, "in_progress")

    def mark_done(self, frontier_id: int) -> None:
        self._set_status(frontier_id, "done")

    def mark_failed(self, frontier_id: int) -> None:
        self._set_status(frontier_id, "failed")

    def _set_status(self, frontier_id: int, status: str) -> None:
        self._conn.execute(
            "UPDATE frontier SET status = ? WHERE id = ?", (status, frontier_id)
        )
        self._conn.commit()

    def reset_stale_in_progress(self) -> int:
        """Flip any 'in_progress' rows back to 'pending'. Called on startup
        to recover from a crawler that was killed mid-fetch.
        """
        cur = self._conn.execute(
            "UPDATE frontier SET status = 'pending' WHERE status = 'in_progress'"
        )
        self._conn.commit()
        return cur.rowcount

    # -- pages -------------------------------------------------------------

    def save_page(
        self,
        frontier_id: int,
        url: str,
        status_code: int | None,
        content_type: str | None,
        html: str | None,
        error: str | None,
        redirected_to: str | None,
    ) -> int:
        cur = self._conn.execute(
            "INSERT INTO pages "
            "(frontier_id, url, fetched_at, status_code, content_type, html, error, redirected_to) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (frontier_id, url, time.time(), status_code, content_type, html, error, redirected_to),
        )
        self._conn.commit()
        return cur.lastrowid

    def iter_pages(self):
        """Yield every successfully fetched page (status_code 2xx, html present)."""
        cur = self._conn.execute(
            "SELECT url, html FROM pages "
            "WHERE html IS NOT NULL AND status_code BETWEEN 200 AND 299"
        )
        yield from cur

    # -- domains -------------------------------------------------------------

    def get_domain(self, domain: str) -> DomainState | None:
        row = self._conn.execute(
            "SELECT domain, robots_txt, robots_fetched_at, crawl_delay, last_request_at "
            "FROM domains WHERE domain = ?",
            (domain,),
        ).fetchone()
        return DomainState(*row) if row else None

    def set_robots(self, domain: str, robots_txt: str, crawl_delay: float | None) -> None:
        self._conn.execute(
            "INSERT INTO domains (domain, robots_txt, robots_fetched_at, crawl_delay) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(domain) DO UPDATE SET "
            "robots_txt = excluded.robots_txt, "
            "robots_fetched_at = excluded.robots_fetched_at, "
            "crawl_delay = excluded.crawl_delay",
            (domain, robots_txt, time.time(), crawl_delay),
        )
        self._conn.commit()

    def set_last_request_at(self, domain: str, ts: float) -> None:
        self._conn.execute(
            "INSERT INTO domains (domain, last_request_at) VALUES (?, ?) "
            "ON CONFLICT(domain) DO UPDATE SET last_request_at = excluded.last_request_at",
            (domain, ts),
        )
        self._conn.commit()
