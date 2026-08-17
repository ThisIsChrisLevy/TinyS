"""HTML rendering helpers for the search UI.

Snippets and titles come from crawled pages — arbitrary, untrusted HTML
from the open web. Jinja2 autoescapes `{{ }}` by default, which is enough
for plain fields like title/url, but the snippet needs its `**term**`
highlight markers turned into real <mark> tags, which requires building
HTML by hand. `render_snippet_html` does that carefully: escape first,
insert markup second, so a crawled page's <script> can never end up
rendered as an actual tag on the results page.
"""

from __future__ import annotations

import html
import re

from markupsafe import Markup

_MARK_RE = re.compile(r"\*\*(.+?)\*\*")


def render_snippet_html(snippet: str) -> Markup:
    pieces = []
    cursor = 0
    for m in _MARK_RE.finditer(snippet):
        pieces.append(html.escape(snippet[cursor : m.start()]))
        pieces.append(f"<mark>{html.escape(m.group(1))}</mark>")
        cursor = m.end()
    pieces.append(html.escape(snippet[cursor:]))
    return Markup("".join(pieces))
