from storage.crawl_store import CrawlStore
from storage.index_store import IndexStore

# -- CrawlStore --------------------------------------------------------------


def test_add_frontier_url_dedups(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as store:
        assert store.add_frontier_url("https://example.com/", "example.com", 0) is True
        # Same normalized URL again -> not newly added. This IS the seen-set.
        assert store.add_frontier_url("https://example.com/", "example.com", 0) is False


def test_frontier_bfs_order(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as store:
        store.add_frontier_url("https://example.com/a", "example.com", 0)
        store.add_frontier_url("https://example.com/b", "example.com", 1)

        first = store.next_pending()
        assert first.url == "https://example.com/a"
        store.mark_done(first.id)

        second = store.next_pending()
        assert second.url == "https://example.com/b"


def test_resumability_resets_stale_in_progress(tmp_path):
    db_path = tmp_path / "crawl.db"
    with CrawlStore(db_path) as store:
        store.add_frontier_url("https://example.com/", "example.com", 0)
        entry = store.next_pending()
        store.mark_in_progress(entry.id)
        # Process "dies" here without marking done/failed.

    # New process reopens the same db and recovers.
    with CrawlStore(db_path) as store:
        reset_count = store.reset_stale_in_progress()
        assert reset_count == 1
        assert store.next_pending().url == "https://example.com/"


def test_save_and_iter_pages(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as store:
        store.add_frontier_url("https://example.com/", "example.com", 0)
        entry = store.next_pending()
        store.save_page(
            frontier_id=entry.id,
            url=entry.url,
            status_code=200,
            content_type="text/html",
            html="<html><body>hi</body></html>",
            error=None,
            redirected_to=None,
        )
        pages = list(store.iter_pages())
        assert pages == [("https://example.com/", "<html><body>hi</body></html>")]


def test_iter_pages_skips_failed_fetches(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as store:
        store.add_frontier_url("https://example.com/", "example.com", 0)
        entry = store.next_pending()
        store.save_page(
            frontier_id=entry.id,
            url=entry.url,
            status_code=404,
            content_type=None,
            html=None,
            error="Not Found",
            redirected_to=None,
        )
        assert list(store.iter_pages()) == []


def test_domain_robots_and_request_time(tmp_path):
    with CrawlStore(tmp_path / "crawl.db") as store:
        assert store.get_domain("example.com") is None

        store.set_robots("example.com", "User-agent: *\nDisallow: /admin", crawl_delay=2.0)
        store.set_last_request_at("example.com", 1000.0)

        state = store.get_domain("example.com")
        assert state.robots_txt == "User-agent: *\nDisallow: /admin"
        assert state.crawl_delay == 2.0
        assert state.last_request_at == 1000.0


# -- IndexStore ----------------------------------------------------------------


def test_add_document_and_get(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        doc_id = store.add_document(
            url="https://example.com/", title="Example", text="hello world", length=2
        )
        doc = store.get_document(doc_id)
        assert doc.url == "https://example.com/"
        assert doc.title == "Example"
        assert doc.length == 2


def test_postings_round_trip(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        doc_id = store.add_document(
            url="https://example.com/", title=None, text="cat dog", length=2
        )
        term_id = store.get_or_create_term("cat")
        store.increment_doc_frequency(term_id)
        store.add_posting(term_id, doc_id, term_frequency=1)

        postings = store.get_postings("cat")
        assert len(postings) == 1
        assert postings[0].doc_id == doc_id
        assert postings[0].term_frequency == 1
        assert store.get_doc_frequency("cat") == 1
        assert store.get_doc_frequency("nonexistent") == 0


def test_get_or_create_term_is_idempotent(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        first = store.get_or_create_term("search")
        second = store.get_or_create_term("search")
        assert first == second


def test_corpus_stats_round_trip(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        assert store.get_corpus_stats() is None
        store.set_corpus_stats(doc_count=10, total_length=500, avg_doc_length=50.0)
        stats = store.get_corpus_stats()
        assert stats.doc_count == 10
        assert stats.avg_doc_length == 50.0

        # Overwrites, doesn't accumulate rows.
        store.set_corpus_stats(doc_count=11, total_length=550, avg_doc_length=50.0)
        assert store.get_corpus_stats().doc_count == 11
