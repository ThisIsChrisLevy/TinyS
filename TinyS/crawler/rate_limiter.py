"""Per-domain rate limiting. In-memory only — it doesn't need to survive a
restart, since a freshly started process has no recent-request history for
any domain and will naturally wait before its first request anyway.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class RateLimiter:
    def __init__(
        self,
        default_delay: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._default_delay = default_delay
        self._clock = clock
        self._sleep = sleep
        self._last_request_at: dict[str, float] = {}

    def wait(self, domain: str, delay_override: float | None = None) -> None:
        """Block until `delay` seconds have passed since the last request to
        `domain`. `delay_override` (e.g. from a site's robots.txt Crawl-delay)
        takes precedence over the configured default when present.
        """
        delay = self._default_delay if delay_override is None else delay_override
        last = self._last_request_at.get(domain)
        now = self._clock()
        if last is not None:
            remaining = delay - (now - last)
            if remaining > 0:
                self._sleep(remaining)
                now = self._clock()
        self._last_request_at[domain] = now
