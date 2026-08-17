"""Turns a raw query string into the terms to score against. For v1 (no
phrase queries, no operators) this is just the shared tokenizer — but it's
kept as its own function/module so a future query language (phrases,
AND/OR, field filters) has a clear seam to grow into without bm25.py
needing to change.
"""

from __future__ import annotations

from tokenizer import tokenize


def parse_query(query: str) -> list[str]:
    return tokenize(query)
