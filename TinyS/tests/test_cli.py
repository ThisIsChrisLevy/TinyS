import pytest

from cli import _cmd_index, _cmd_query, build_parser, main
from storage.crawl_store import CrawlStore
from storage.index_store import IndexStore


def test_crawl_subcommand_parses_defaults_and_overrides():
    parser = build_parser()
    args = parser.parse_args(["crawl", "https://example.com/"])
    assert args.seed_url == "https://example.com/"
    assert args.db == "crawl.db"
    assert args.max_depth == 3  # Config() default
    assert args.handler is not None

    args = parser.parse_args(
        ["crawl", "https://example.com/", "--max-depth", "1", "--delay", "2.5", "--db", "c.db"]
    )
    assert args.max_depth == 1
    assert args.delay == 2.5
    assert args.db == "c.db"


def test_index_subcommand_parses_defaults():
    args = build_parser().parse_args(["index"])
    assert args.crawl_db == "crawl.db"
    assert args.index_db == "index.db"


def test_query_subcommand_parses_defaults_and_top_k_override():
    args = build_parser().parse_args(["query", "hello world"])
    assert args.query_text == "hello world"
    assert args.top_k == 10

    args = build_parser().parse_args(["query", "hello", "--top-k", "3"])
    assert args.top_k == 3


def test_serve_subcommand_parses_defaults_and_overrides():
    args = build_parser().parse_args(["serve"])
    assert args.host == "127.0.0.1"
    assert args.port == 8000

    args = build_parser().parse_args(["serve", "--host", "0.0.0.0", "--port", "9000"])
    assert args.host == "0.0.0.0"
    assert args.port == 9000


def test_missing_subcommand_exits_with_error():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_cmd_index_builds_index_from_crawl_db(tmp_path, capsys):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    with CrawlStore(crawl_db) as store:
        store.add_frontier_url("https://example.com/", "example.com", depth=0)
        entry = store.next_pending()
        store.mark_in_progress(entry.id)
        store.save_page(
            frontier_id=entry.id,
            url=entry.url,
            status_code=200,
            content_type="text/html",
            html="<html><body>search engine content</body></html>",
            error=None,
            redirected_to=None,
        )
        store.mark_done(entry.id)

    args = build_parser().parse_args(
        ["index", "--crawl-db", str(crawl_db), "--index-db", str(index_db)]
    )
    assert _cmd_index(args) == 0

    with IndexStore(index_db) as store:
        assert store.get_corpus_stats().doc_count == 1


def test_cmd_query_prints_no_results_for_empty_index(tmp_path, capsys):
    index_db = tmp_path / "index.db"
    IndexStore(index_db).close()

    args = build_parser().parse_args(["query", "anything", "--index-db", str(index_db)])
    assert _cmd_query(args) == 0
    assert "No results." in capsys.readouterr().out


def test_cmd_query_prints_ranked_results(tmp_path, capsys):
    index_db = tmp_path / "index.db"
    with IndexStore(index_db) as store:
        doc_id = store.add_document(
            url="https://example.com/", title="Example", text="search engine content", length=3
        )
        term_id = store.get_or_create_term("search")
        store.increment_doc_frequency(term_id)
        store.add_posting(term_id, doc_id, term_frequency=1)
        store.set_corpus_stats(doc_count=1, total_length=3, avg_doc_length=3.0)

    args = build_parser().parse_args(["query", "search", "--index-db", str(index_db)])
    assert _cmd_query(args) == 0
    out = capsys.readouterr().out
    assert "Example" in out
    assert "https://example.com/" in out


def test_main_dispatches_to_index_handler(tmp_path, capsys):
    crawl_db, index_db = tmp_path / "crawl.db", tmp_path / "index.db"
    CrawlStore(crawl_db).close()

    exit_code = main(["index", "--crawl-db", str(crawl_db), "--index-db", str(index_db)])
    assert exit_code == 0
