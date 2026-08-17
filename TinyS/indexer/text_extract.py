"""Pulls indexable (title, text) out of raw HTML. Kept separate from
tokenization: this module's job is "what text represents this page",
tokenizer.py's job is "how do we turn text into terms" — different
concerns, and text_extract's output (title/text) is also what the
querier shows in results and snippets, unstemmed.
"""

from __future__ import annotations

from selectolax.parser import HTMLParser

# Content that's present in the DOM but isn't part of what a reader would
# consider "the page" — script/style bodies aren't prose, and nav/header/
# footer/aside are boilerplate repeated on every page of a site, which
# would otherwise dilute every document's term frequencies toward whatever
# words happen to be in the site chrome.
_NOISE_SELECTOR = "script, style, noscript, nav, header, footer, aside"


def extract_text(html: str) -> tuple[str | None, str]:
    """Return (title, body_text). title is None if the page has no <title>."""
    tree = HTMLParser(html)

    for node in tree.css(_NOISE_SELECTOR):
        node.decompose()

    title_node = tree.css_first("title")
    title = _collapse_whitespace(title_node.text(strip=True)) if title_node else None

    body = tree.body
    text = _collapse_whitespace(body.text(separator=" ", strip=True)) if body else ""

    return title or None, text


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.split())
