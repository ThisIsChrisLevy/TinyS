"""Reads successfully-fetched pages from crawl.db, extracts + tokenizes
their text, and writes the inverted index to index.db.

Assumes a fresh index.db: re-running against a db that already has a
document for a given URL will raise (documents.url is UNIQUE). Rebuilding
an index means indexing into a new file — incremental re-indexing is a
natural extension point, not v1 scope.
"""

from __future__ import annotations

from collections import Counter

from indexer.text_extract import extract_text
from storage.crawl_store import CrawlStore
from storage.index_store import IndexStore
from tokenizer import tokenize


def build_index(crawl_db_path: str, index_db_path: str) -> None:
    with CrawlStore(crawl_db_path) as crawl_store, IndexStore(index_db_path) as index_store:
        doc_count = 0
        total_length = 0

        for url, html in crawl_store.iter_pages():
            title, text = extract_text(html)
            tokens = tokenize(text)
            if not tokens:
                continue  # nothing to search on — e.g. an all-boilerplate page

            doc_id = index_store.add_document(url=url, title=title, text=text, length=len(tokens))

            for term, term_frequency in Counter(tokens).items():
                term_id = index_store.get_or_create_term(term)
                index_store.increment_doc_frequency(term_id)
                index_store.add_posting(term_id, doc_id, term_frequency)

            doc_count += 1
            total_length += len(tokens)

        if doc_count > 0:
            index_store.set_corpus_stats(
                doc_count=doc_count,
                total_length=total_length,
                avg_doc_length=total_length / doc_count,
            )
