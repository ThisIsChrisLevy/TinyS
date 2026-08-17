"""URL helpers shared across the crawler. `normalize_url` is the
dedup-critical piece — the frontier's seen-set is only as good as this
function, so every case here is backed by a hand-computed test.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}


def extract_domain(url: str) -> str:
    """Lowercased hostname, no port. `urlsplit().hostname` already lowercases
    and strips the port for us.
    """
    return urlsplit(url).hostname or ""


def normalize_url(url: str, base: str | None = None) -> str:
    """Resolve `url` against `base` (if given) and normalize it so that two
    URLs referring to the same resource compare equal. This is what the
    frontier's UNIQUE constraint relies on for dedup.

    Applied:
      - relative -> absolute, via `base`
      - fragment stripped
      - scheme and host lowercased (path/query case is left alone — paths
        are frequently case-sensitive on real servers)
      - default port removed (http:80, https:443)
      - query parameters sorted by (key, value)
      - empty path normalized to "/" — the one safe trailing-slash case.
        "/foo" and "/foo/" are deliberately left distinct: many servers
        treat a trailing slash as a different (often directory-index)
        resource, so collapsing them risks merging two different pages.
      - userinfo (user:pass@host) dropped — normalized URLs get stored and
        logged, and credentials have no business ending up there.
    """
    resolved = urljoin(base, url) if base is not None else url
    parts = urlsplit(resolved)

    scheme = parts.scheme.lower()
    hostname = (parts.hostname or "").lower()
    port = parts.port
    is_default_port = port is None or port == _DEFAULT_PORTS.get(scheme)
    netloc = hostname if is_default_port else f"{hostname}:{port}"

    path = parts.path or "/"
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))

    return urlunsplit((scheme, netloc, path, query, ""))
