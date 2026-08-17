"""Extracts crawlable links from a fetched page's HTML."""

from __future__ import annotations

from urllib.parse import urlsplit

from selectolax.parser import HTMLParser

from crawler.url_utils import normalize_url

_CRAWLABLE_SCHEMES = {"http", "https"}


def extract_links(html: str, base_url: str) -> list[str]:
    """Return every `<a href>` in `html`, resolved against `base_url` and
    normalized. Non-http(s) links (mailto:, javascript:, tel:, ...) are
    filtered out here, since deciding what counts as a "link" is exactly
    this module's job.
    """
    tree = HTMLParser(html)
    links = []
    for node in tree.css("a[href]"):
        href = node.attributes.get("href")
        if not href:
            continue
        normalized = normalize_url(href, base=base_url)
        if urlsplit(normalized).scheme in _CRAWLABLE_SCHEMES:
            links.append(normalized)
    return list(dict.fromkeys(links))  # de-dup within this page, preserve order
