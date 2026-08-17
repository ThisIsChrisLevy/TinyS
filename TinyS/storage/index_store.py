"""Data access layer for index.db: documents, vocabulary, postings, and
corpus-wide stats needed by BM25 (avg doc length, doc count) without a
full table scan at query time.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from storage.schema import init_index_db


@dataclass(frozen=True)
class DocumentRecord:
    id: int
    url: str
    title: str | None
    text: str
    length: int


@dataclass(frozen=True)
class Posting:
    doc_id: int
    term_frequency: int


@dataclass(frozen=True)
class CorpusStats:
    doc_count: int
    total_length: int
    avg_doc_length: float


class IndexStore:
    def __init__(self, path: str | Path):
        self._conn = init_index_db(path)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> IndexStore:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- documents ---------------------------------------------------------

    def add_document(self, url: str, title: str | None, text: str, length: int) -> int:
        cur = self._conn.execute(
            "INSERT INTO documents (url, title, text, length, indexed_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (url, title, text, length, time.time()),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_document(self, doc_id: int) -> DocumentRecord | None:
        row = self._conn.execute(
            "SELECT id, url, title, text, length FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        return DocumentRecord(*row) if row else None

    # -- vocabulary / postings ----------------------------------------------

    def get_or_create_term(self, term: str) -> int:
        row = self._conn.execute("SELECT id FROM terms WHERE term = ?", (term,)).fetchone()
        if row is not None:
            return row[0]
        cur = self._conn.execute(
            "INSERT INTO terms (term, doc_frequency) VALUES (?, 0)", (term,)
        )
        self._conn.commit()
        return cur.lastrowid

    def increment_doc_frequency(self, term_id: int, delta: int = 1) -> None:
        self._conn.execute(
            "UPDATE terms SET doc_frequency = doc_frequency + ? WHERE id = ?",
            (delta, term_id),
        )
        self._conn.commit()

    def get_doc_frequency(self, term: str) -> int:
        row = self._conn.execute(
            "SELECT doc_frequency FROM terms WHERE term = ?", (term,)
        ).fetchone()
        return row[0] if row else 0

    def add_posting(self, term_id: int, doc_id: int, term_frequency: int) -> None:
        self._conn.execute(
            "INSERT INTO postings (term_id, doc_id, term_frequency) VALUES (?, ?, ?)",
            (term_id, doc_id, term_frequency),
        )
        self._conn.commit()

    def get_postings(self, term: str) -> list[Posting]:
        rows = self._conn.execute(
            "SELECT p.doc_id, p.term_frequency FROM postings p "
            "JOIN terms t ON t.id = p.term_id WHERE t.term = ?",
            (term,),
        ).fetchall()
        return [Posting(*row) for row in rows]

    # -- corpus stats --------------------------------------------------------

    def set_corpus_stats(self, doc_count: int, total_length: int, avg_doc_length: float) -> None:
        self._conn.execute(
            "INSERT INTO corpus_stats (id, doc_count, total_length, avg_doc_length) "
            "VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "doc_count = excluded.doc_count, "
            "total_length = excluded.total_length, "
            "avg_doc_length = excluded.avg_doc_length",
            (doc_count, total_length, avg_doc_length),
        )
        self._conn.commit()

    def get_corpus_stats(self) -> CorpusStats | None:
        row = self._conn.execute(
            "SELECT doc_count, total_length, avg_doc_length FROM corpus_stats WHERE id = 1"
        ).fetchone()
        return CorpusStats(*row) if row else None
