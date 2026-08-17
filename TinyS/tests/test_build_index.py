from indexer.build_index import build_index
from storage.crawl_store import CrawlStore
from storage.index_store import IndexStore


def _seed_page(crawl_store: CrawlStore, url: str, html: str, status_code: int = 200) -> None:
    crawl_store.add_frontier_url(url, domain="example.com", depth=0)
    entry = crawl_store.next_pending()
    crawl_store.mark_in_progress(entry.id)
    crawl_store.save_page(
        frontier_id=entry.id,
        url=url,
        status_code=status_code,
        content_type="text/html" if status_code == 200 else None,
        html=html if status_code == 200 else None,
        error=None if status_code == 200 else f"HTTP {status_code}",
        redirected_to=None,
    )
    if status_code == 200:
        crawl_store.mark_done(entry.id)
    else:
        crawl_store.mark_failed(entry.id)


def test_indexes_a_single_page(tmp_path):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        _seed_page(
            store, "https://example.com/", "<html><body><p>Hello search world</p></body></html>"
        )

    build_index(crawl_db, index_db)

    with IndexStore(index_db) as store:
        stats = store.get_corpus_stats()
        assert stats.doc_count == 1
        assert stats.total_length == 3  # hello, search, world (no stopwords here)
        assert stats.avg_doc_length == 3.0

        postings = store.get_postings("search")
        assert len(postings) == 1
        doc = store.get_document(postings[0].doc_id)
        assert doc.url == "https://example.com/"
        assert doc.text == "Hello search world"


def test_term_frequency_counts_repeats_within_a_doc(tmp_path):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        html = "<html><body><p>search search search engine</p></body></html>"
        _seed_page(store, "https://example.com/", html)

    build_index(crawl_db, index_db)

    with IndexStore(index_db) as store:
        postings = store.get_postings("search")
        assert postings[0].term_frequency == 3


def test_document_frequency_counted_across_docs(tmp_path):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        _seed_page(store, "https://example.com/a", "<html><body>python search engine</body></html>")
        _seed_page(
            store, "https://example.com/b", "<html><body>python programming language</body></html>"
        )
        _seed_page(store, "https://example.com/c", "<html><body>cooking recipes</body></html>")

    build_index(crawl_db, index_db)

    with IndexStore(index_db) as store:
        assert store.get_doc_frequency("python") == 2
        assert store.get_doc_frequency("cook") == 1
        assert store.get_doc_frequency("nonexistent") == 0

        stats = store.get_corpus_stats()
        assert stats.doc_count == 3


def test_failed_fetches_are_not_indexed(tmp_path):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        _seed_page(store, "https://example.com/", "<html><body>real content</body></html>")
        _seed_page(store, "https://example.com/missing", "", status_code=404)

    build_index(crawl_db, index_db)

    with IndexStore(index_db) as store:
        assert store.get_corpus_stats().doc_count == 1


def test_pages_with_no_indexable_text_are_skipped(tmp_path):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        # Only stopwords survive tokenization -> nothing left to index.
        _seed_page(store, "https://example.com/empty", "<html><body>the a an of</body></html>")
        _seed_page(
            store, "https://example.com/real", "<html><body>substantive content here</body></html>"
        )

    build_index(crawl_db, index_db)

    with IndexStore(index_db) as store:
        stats = store.get_corpus_stats()
        assert stats.doc_count == 1
        assert len(store.get_postings("substant")) == 1
