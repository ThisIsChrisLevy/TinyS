"""Shared settings for the crawler/indexer/querier. A dataclass rather than
module-level constants so tests and the CLI can construct alternate configs
(e.g. a short timeout for tests) without monkeypatching globals.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    user_agent: str = "TinySearchBot/0.1 (+https://github.com/JustLevy/TinyS)"
    request_timeout: float = 10.0
    default_crawl_delay: float = 1.0
    max_depth: int = 3
