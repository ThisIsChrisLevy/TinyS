from fastapi.testclient import TestClient

from storage.index_store import IndexStore
from ui.app import create_app


def _seed(store, url, title, text, term_frequencies):
    length = sum(term_frequencies.values())
    doc_id = store.add_document(url=url, title=title, text=text, length=length)
    for term, tf in term_frequencies.items():
        term_id = store.get_or_create_term(term)
        store.increment_doc_frequency(term_id)
        store.add_posting(term_id, doc_id, tf)
    return doc_id


def test_empty_query_shows_form_and_no_results_message(tmp_path):
    index_db = tmp_path / "index.db"
    IndexStore(index_db).close()  # just create the (empty) schema

    client = TestClient(create_app(str(index_db)))
    response = client.get("/")

    assert response.status_code == 200
    assert "TinyS Search" in response.text
    assert "No results found." not in response.text


def test_whitespace_only_query_behaves_like_empty(tmp_path):
    index_db = tmp_path / "index.db"
    IndexStore(index_db).close()

    client = TestClient(create_app(str(index_db)))
    response = client.get("/", params={"q": "   "})

    assert "No results found." not in response.text


def test_query_with_results_renders_title_url_and_highlighted_snippet(tmp_path):
    index_db = tmp_path / "index.db"
    with IndexStore(index_db) as store:
        _seed(
            store,
            "https://example.com/",
            "Example Page",
            "search engine content",
            {"search": 1, "engin": 1, "content": 1},
        )
        store.set_corpus_stats(doc_count=1, total_length=3, avg_doc_length=3.0)

    client = TestClient(create_app(str(index_db)))
    response = client.get("/", params={"q": "search"})

    assert response.status_code == 200
    assert "Example Page" in response.text
    assert "https://example.com/" in response.text
    assert "<mark>search</mark>" in response.text  # ** markers rendered as real HTML


def test_query_with_no_matches_shows_no_results_message(tmp_path):
    index_db = tmp_path / "index.db"
    with IndexStore(index_db) as store:
        _seed(store, "https://example.com/", "A", "cooking recipes", {"cook": 1, "recip": 1})
        store.set_corpus_stats(doc_count=1, total_length=2, avg_doc_length=2.0)

    client = TestClient(create_app(str(index_db)))
    response = client.get("/", params={"q": "nonexistent"})

    assert "No results found." in response.text


def test_title_and_snippet_content_is_html_escaped(tmp_path):
    # Defense in depth: text_extract.py already strips <script> from
    # crawled pages, but the UI must never trust that anyway — anything
    # that ends up in index.db could in principle contain markup.
    index_db = tmp_path / "index.db"
    with IndexStore(index_db) as store:
        _seed(
            store,
            "https://example.com/",
            "<script>bad()</script>",
            "search <script>bad()</script> content",
            {"search": 1, "content": 1},
        )
        store.set_corpus_stats(doc_count=1, total_length=2, avg_doc_length=2.0)

    client = TestClient(create_app(str(index_db)))
    response = client.get("/", params={"q": "search"})

    assert "<script>bad()</script>" not in response.text
    assert "&lt;script&gt;" in response.text
