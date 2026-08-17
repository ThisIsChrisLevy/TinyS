"""The breadth-first crawl loop: pulls pending URLs off the frontier, fetches
them, and enqueues newly discovered same-domain links up to max_depth.
"""

from __future__ import annotations

import logging

from crawler.fetcher import Fetcher
from crawler.link_extractor import extract_links
from crawler.url_utils import extract_domain, normalize_url
from storage.crawl_store import CrawlStore

logger = logging.getLogger(__name__)


def crawl(seed_url: str, max_depth: int, store: CrawlStore, fetcher: Fetcher) -> None:
    """Crawl breadth-first within `extract_domain(seed_url)`, down to
    `max_depth` hops from the seed. Resumable: the frontier already
    recorded in `store` from a previous, interrupted run is the source of
    truth for what's left to do — the seed is only (re-)added if it isn't
    already there.
    """
    seed_url = normalize_url(seed_url)
    seed_domain = extract_domain(seed_url)

    reset = store.reset_stale_in_progress()
    if reset:
        logger.info("resuming: reset %d stale in-progress URL(s)", reset)

    store.add_frontier_url(seed_url, seed_domain, depth=0)

    while (entry := store.next_pending()) is not None:
        store.mark_in_progress(entry.id)
        result = fetcher.fetch(entry.url)
        store.save_page(
            frontier_id=entry.id,
            url=entry.url,
            status_code=result.status_code,
            content_type=result.content_type,
            html=result.html,
            error=result.error,
            redirected_to=result.final_url,
        )

        if result.error is not None:
            store.mark_failed(entry.id)
            logger.info("failed: %s (%s)", entry.url, result.error)
            continue

        store.mark_done(entry.id)

        if result.final_url is not None:
            # A redirect isn't "one link deeper" — it's the same logical
            # request landing somewhere else, so it keeps the current depth.
            _enqueue(store, result.final_url, entry.url, entry.depth, seed_domain, max_depth)
            continue

        if entry.depth >= max_depth or not _is_html(result.content_type):
            continue

        for link in extract_links(result.html or "", entry.url):
            _enqueue(store, link, entry.url, entry.depth + 1, seed_domain, max_depth)


def _enqueue(
    store: CrawlStore, url: str, base: str, depth: int, seed_domain: str, max_depth: int
) -> None:
    if depth > max_depth:
        return
    normalized = normalize_url(url, base=base)
    if extract_domain(normalized) != seed_domain:
        return
    store.add_frontier_url(normalized, seed_domain, depth)


def _is_html(content_type: str | None) -> bool:
    return content_type is not None and content_type.split(";")[0].strip().lower() == "text/html"
