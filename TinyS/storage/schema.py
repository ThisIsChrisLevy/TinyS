"""DDL for the two SQLite databases: crawl.db (frontier + fetched pages)
and index.db (inverted index). Kept separate so the crawler and indexer
can be run, tested, and wiped independently of each other.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

CRAWL_SCHEMA = """
CREATE TABLE IF NOT EXISTS domains (
    domain            TEXT PRIMARY KEY,
    robots_txt        TEXT,
    robots_fetched_at REAL,
    crawl_delay       REAL,
    last_request_at   REAL
);

CREATE TABLE IF NOT EXISTS frontier (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT NOT NULL UNIQUE,
    domain        TEXT NOT NULL,
    depth         INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    discovered_at REAL NOT NULL,
    CHECK (status IN ('pending', 'in_progress', 'done', 'failed'))
);
CREATE INDEX IF NOT EXISTS idx_frontier_status ON frontier(status);
CREATE INDEX IF NOT EXISTS idx_frontier_domain ON frontier(domain);

CREATE TABLE IF NOT EXISTS pages (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    frontier_id   INTEGER NOT NULL REFERENCES frontier(id),
    url           TEXT NOT NULL UNIQUE,
    fetched_at    REAL NOT NULL,
    status_code   INTEGER,
    content_type  TEXT,
    html          TEXT,
    error         TEXT,
    redirected_to TEXT
);
"""

INDEX_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    url        TEXT NOT NULL UNIQUE,
    title      TEXT,
    text       TEXT NOT NULL,
    length     INTEGER NOT NULL,
    indexed_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS terms (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    term          TEXT NOT NULL UNIQUE,
    doc_frequency INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS postings (
    term_id        INTEGER NOT NULL REFERENCES terms(id),
    doc_id         INTEGER NOT NULL REFERENCES documents(id),
    term_frequency INTEGER NOT NULL,
    PRIMARY KEY (term_id, doc_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_postings_doc ON postings(doc_id);

CREATE TABLE IF NOT EXISTS corpus_stats (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    doc_count      INTEGER NOT NULL,
    total_length   INTEGER NOT NULL,
    avg_doc_length REAL NOT NULL
);
"""


def _connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL lets a reader (e.g. the querier serving a request) proceed without
    # blocking on a concurrent writer (e.g. the crawler or indexer), and is
    # more resilient to a hard kill mid-write than the default rollback journal.
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_crawl_db(path: str | Path) -> sqlite3.Connection:
    conn = _connect(path)
    conn.executescript(CRAWL_SCHEMA)
    conn.commit()
    return conn


def init_index_db(path: str | Path) -> sqlite3.Connection:
    conn = _connect(path)
    conn.executescript(INDEX_SCHEMA)
    conn.commit()
    return conn
