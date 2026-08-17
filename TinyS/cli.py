"""Command-line entrypoint: crawl / index / query / serve.

    python cli.py crawl https://example.com/ --max-depth 2
    python cli.py index
    python cli.py query "search engine"
    python cli.py serve
"""

from __future__ import annotations

import argparse
import logging
import sys

from config import Config
from crawler.crawl import crawl as run_crawl
from crawler.fetcher import Fetcher
from crawler.robots import RobotsCache
from indexer.build_index import build_index
from querier.bm25 import search
from storage.crawl_store import CrawlStore
from storage.index_store import IndexStore

DEFAULT_CRAWL_DB = "crawl.db"
DEFAULT_INDEX_DB = "index.db"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return args.handler(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tinys", description="A small search engine.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    defaults = Config()

    crawl_parser = subparsers.add_parser("crawl", help="Crawl a site starting from a seed URL")
    crawl_parser.add_argument("seed_url")
    crawl_parser.add_argument("--max-depth", type=int, default=defaults.max_depth)
    crawl_parser.add_argument("--delay", type=float, default=defaults.default_crawl_delay)
    crawl_parser.add_argument("--db", default=DEFAULT_CRAWL_DB, help="crawl.db path")
    crawl_parser.set_defaults(handler=_cmd_crawl)

    index_parser = subparsers.add_parser("index", help="Build the inverted index from crawl.db")
    index_parser.add_argument("--crawl-db", default=DEFAULT_CRAWL_DB)
    index_parser.add_argument("--index-db", default=DEFAULT_INDEX_DB)
    index_parser.set_defaults(handler=_cmd_index)

    query_parser = subparsers.add_parser("query", help="Run a search query")
    query_parser.add_argument("query_text")
    query_parser.add_argument("--index-db", default=DEFAULT_INDEX_DB)
    query_parser.add_argument("--top-k", type=int, default=10)
    query_parser.set_defaults(handler=_cmd_query)

    serve_parser = subparsers.add_parser("serve", help="Run the web UI")
    serve_parser.add_argument("--index-db", default=DEFAULT_INDEX_DB)
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.set_defaults(handler=_cmd_serve)

    return parser


def _cmd_crawl(args: argparse.Namespace) -> int:
    config = Config(default_crawl_delay=args.delay, max_depth=args.max_depth)
    with CrawlStore(args.db) as store:
        robots = RobotsCache(store, config.user_agent, timeout=config.request_timeout)
        fetcher = Fetcher(
            config.user_agent, config.request_timeout, config.default_crawl_delay, robots
        )
        try:
            run_crawl(args.seed_url, args.max_depth, store, fetcher)
        finally:
            fetcher.close()
            robots.close()
    return 0


def _cmd_index(args: argparse.Namespace) -> int:
    build_index(args.crawl_db, args.index_db)
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    with IndexStore(args.index_db) as store:
        results = search(args.query_text, store, top_k=args.top_k)

    if not results:
        print("No results.")
        return 0

    for i, r in enumerate(results, start=1):
        print(f"{i}. {r.title or r.url}  (score: {r.score:.3f})")
        print(f"   {r.url}")
        print(f"   {r.snippet}")
        print()
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from ui.app import create_app

    uvicorn.run(create_app(args.index_db), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
