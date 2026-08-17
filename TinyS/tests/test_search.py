from querier.bm25 import search
from storage.index_store import IndexStore


def _seed(store, url, title, text, term_frequencies):
    length = sum(term_frequencies.values())
    doc_id = store.add_document(url=url, title=title, text=text, length=length)
    for term, tf in term_frequencies.items():
        term_id = store.get_or_create_term(term)
        store.increment_doc_frequency(term_id)
        store.add_posting(term_id, doc_id, tf)
    return doc_id


def test_ranks_higher_term_frequency_first(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        _seed(store, "https://a", "A", "search search search engine", {"search": 3, "engin": 1})
        _seed(
            store,
            "https://b",
            "B",
            "search engine basics",
            {"search": 1, "engin": 1, "basic": 1},
        )
        store.set_corpus_stats(doc_count=2, total_length=7, avg_doc_length=3.5)

        results = search("search", store)

    assert [r.url for r in results] == ["https://a", "https://b"]
    assert results[0].score > results[1].score


def test_only_matching_documents_are_returned(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        _seed(store, "https://a", "A", "python programming", {"python": 1, "program": 1})
        _seed(store, "https://b", "B", "cooking recipes", {"cook": 1, "recip": 1})
        store.set_corpus_stats(doc_count=2, total_length=4, avg_doc_length=2.0)

        results = search("python", store)

    assert [r.url for r in results] == ["https://a"]


def test_top_k_limits_results(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        for i in range(5):
            _seed(store, f"https://{i}", None, "search term", {"search": 1, "term": 1})
        store.set_corpus_stats(doc_count=5, total_length=10, avg_doc_length=2.0)

        results = search("search", store, top_k=2)

    assert len(results) == 2


def test_empty_query_returns_no_results(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        _seed(store, "https://a", "A", "content", {"content": 1})
        store.set_corpus_stats(doc_count=1, total_length=1, avg_doc_length=1.0)
        assert search("the a an", store) == []  # tokenizes to nothing


def test_empty_index_returns_no_results(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        assert search("anything", store) == []


def test_result_includes_highlighted_snippet(tmp_path):
    with IndexStore(tmp_path / "index.db") as store:
        text = "the quick search engine works well"
        _seed(store, "https://a", "A", text, {"search": 1, "engin": 1})
        store.set_corpus_stats(doc_count=1, total_length=2, avg_doc_length=2.0)

        results = search("search", store)

    assert "**search**" in results[0].snippet
