# TinyS

A small, real search engine: a polite breadth-first crawler, a BM25 inverted-index
querier, and a thin FastAPI UI on top. Built to be read, not just run — every ranking
and dedup decision is implemented directly rather than pulled from a library.

```
seed URL --> [crawler] --> crawl.db --> [indexer] --> index.db --> [querier] --> results
                                                                         ^
                                                                    [web UI] (FastAPI)
```

Three components, each independently runnable and testable:

- **Crawler** (`crawler/`) — fetches pages breadth-first within one domain, obeying
  `robots.txt` and rate limits, storing raw HTML + fetch metadata in `crawl.db`.
- **Indexer** (`indexer/`) — extracts and tokenizes text from crawled pages, builds an
  inverted index (term → postings of doc IDs + term frequencies) in `index.db`.
- **Querier** (`querier/`) — tokenizes a query, scores documents with BM25, returns
  ranked results with highlighted snippets.

`storage/` holds the SQLite schema and data access layer both `crawl.db` and `index.db`
go through. `tokenizer.py` sits at the top level and is imported directly by both the
indexer and the querier — there is exactly one tokenization pipeline in this codebase.

## Quickstart

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # Windows; use .venv/bin/pip on macOS/Linux

python cli.py crawl https://example.com/ --max-depth 2
python cli.py index
python cli.py query "some search terms"
python cli.py serve                         # http://127.0.0.1:8000
```

Each subcommand has its own `--help`. Defaults: `crawl.db` and `index.db` in the current
directory, 1 request/second per domain, max depth 3.

**Before crawling anything you don't own**, edit the `user_agent` in [config.py](config.py) —
it ships with a placeholder contact URL. Site operators reading their logs should be able
to find out who's hitting them and why.

## Running tests

```bash
.venv/Scripts/python.exe -m pytest -q      # 119 tests
.venv/Scripts/python.exe -m ruff check .
```

Tests are written alongside each component, not after. Three kinds worth knowing about:

- **Hand-computed values.** URL normalization, BM25 scoring, and tokenization are all
  tested against numbers worked out by hand in the test file's comments, not just
  "does it run" checks — see [tests/test_url_utils.py](tests/test_url_utils.py) and
  [tests/test_bm25.py](tests/test_bm25.py).
- **No real network calls.** The fetcher and robots cache are tested with
  `httpx.MockTransport`; the crawl loop is tested against a `FakeFetcher` serving a
  known site graph. The whole pipeline is also smoke-tested by hand against
  `https://example.com/` during development, but that's not part of the automated suite.
- **Crash recovery is tested, not assumed.** [tests/test_crawl.py](tests/test_crawl.py)
  has a test that raises an exception mid-fetch to simulate a killed process, then
  reopens the same `crawl.db` and confirms the crawl resumes without re-fetching
  completed pages.

## Design decisions

### Why SQLite over flat files

The frontier and the inverted index both need the same three things: durability across
a crash, atomic updates from concurrent-ish access patterns (crawl loop reading and
writing the frontier every iteration), and query-by-key lookups (postings by term,
frontier rows by status) that would otherwise mean scanning and parsing flat files by
hand. SQLite gives all of that from the standard library, in one file, with real
transactions — which is exactly what makes the crawler resumable: `INSERT OR IGNORE`
on `frontier.url` is the dedup check, and a row's `status` column surviving a kill `-9`
is what makes "pick up where it left off" trivial to implement.

Two separate files, `crawl.db` and `index.db`, rather than one: the crawler and indexer
are meant to run and be tested independently, and sharing one file would couple their
schemas and locking together. You can rebuild the index without re-crawling, or inspect
crawl history without touching the index, just by pointing at a different file.

### Why BM25 over TF-IDF

Raw TF-IDF has two well-known failure modes BM25 fixes directly:

1. **Unbounded term frequency.** Under TF-IDF, a document that repeats a query term 100
   times scores roughly 10x a document that repeats it 10 times — term frequency
   contributes almost linearly. BM25's `k1` parameter makes term frequency *saturate*:
   past a point, repeating a word more doesn't meaningfully increase the score. This is
   both more realistic (a page isn't 10x "about" a topic for repeating a word 10x more)
   and more resistant to keyword stuffing.
2. **No document-length normalization.** TF-IDF has no principled way to compare a
   200-word page against a 2000-word page — the long page accumulates more raw term
   frequency just by having more words. BM25's `b` parameter explicitly penalizes
   documents longer than the corpus average, scaled by how much longer.

BM25 is also barely more code than TF-IDF to implement directly — see
[querier/bm25.py](querier/bm25.py) — so there's no real cost to using the better-founded
model. One implementation detail worth knowing: this codebase uses the
Lucene/Elasticsearch IDF variant, `log(1 + (N-n+0.5)/(n+0.5))`, instead of the original
Robertson/Sparck-Jones `log((N-n+0.5)/(n+0.5))`. The original goes *negative* for a term
appearing in more than half the corpus, which then subtracts from a document's score for
containing an ordinary word — a surprising effect to debug. The `+1` keeps IDF ≥ 0 always.

### How politeness is enforced

Robots and rate limiting live inside `Fetcher.fetch()` (`crawler/fetcher.py`) itself,
not layered around the crawl loop — nothing in this codebase can reach the network
without going through both checks, because there's no other path to httpx.

- **robots.txt** is parsed with `urllib.robotparser`, fetched once per domain and cached
  both in-memory and in `crawl.db` (`RobotsCache`, `crawler/robots.py`). Failure modes
  follow RFC 9309: a 404 means no restrictions; a 4xx (401/403) means disallow-all,
  and that result *is* cached; a 5xx or network error also means disallow-all, but
  deliberately is *not* persisted — a resumed crawl retries robots.txt fresh rather than
  staying locked out by an outage that already passed.
- **Rate limiting** is per-domain (`RateLimiter`, `crawler/rate_limiter.py`), defaulting
  to 1 request/second, overridden by a site's `Crawl-delay` when present.
- **User-Agent** is descriptive and configurable (`config.py`), including a contact URL.
- **Timeouts** are set on every request (`Config.request_timeout`, default 10s).
- **Redirects are never auto-followed.** `Fetcher` sets `follow_redirects=False`; each
  redirect hop comes back as its own result and the crawl loop enqueues the target as a
  fresh frontier entry — robots-checked and rate-limited independently, at the same
  depth as the page that redirected (a redirect isn't "one link deeper", it's the same
  logical request landing elsewhere). Letting `httpx` silently follow redirects would
  mean a single `fetch()` call could hop domains or bypass robots.txt on the second hop
  without the crawler ever seeing it happen.

### One shared tokenizer

`tokenizer.py` is imported directly by `indexer/build_index.py` and
`querier/query_parser.py` — there is no second implementation anywhere. This matters
because BM25 scoring only makes sense if a query term and the index term it's compared
against went through identical normalization; a query-side tokenizer that stems
differently than the index-side one would silently return zero matches for real words.

## Known simplifications (and where they'd need to change)

These are deliberate v1 scope cuts, not oversights:

| Area | v1 behavior | To extend |
|---|---|---|
| JS rendering | None — raw HTML only | Swap `httpx` fetch for a headless browser in `crawler/fetcher.py` |
| Crawl scope | Single domain, single process | `crawler/crawl.py`'s domain check would need to become a domain *allowlist*; true distribution needs a shared frontier (e.g. the SQLite frontier behind a lock server, or swapped for a queue) |
| Ranking signals | BM25 only | PageRank would need a link graph, which isn't currently stored (only the frontier's parent-child depth relation is) — `crawler/crawl.py` would need a `links` table |
| Query language | Single bag-of-words query | `querier/query_parser.py` is the seam — phrase queries need positional postings (postings currently store only term frequency, not positions); operators need real parsing instead of `tokenize()` |
| Spelling | None | A separate edit-distance index over `terms.term` in `index.db`, consulted in `querier/query_parser.py` when a term has zero postings |
| Contractions | `it's` → `it` (dropped stopword) + `s` (kept) | `tokenizer.py`'s regex would need contraction-aware splitting |
| Trailing slashes | `/foo` and `/foo/` are treated as different URLs (deliberate — see `crawler/url_utils.py`); only the empty-path case (`example.com` vs `example.com/`) is normalized | N/A — this is considered correct, not a gap |
| Re-indexing | `build_index()` assumes a fresh `index.db`; re-running against one that already has a URL raises on the `UNIQUE` constraint | `IndexStore` would need upsert logic and postings/doc_frequency deltas instead of pure inserts |

## Project layout

```
config.py            shared settings (user agent, timeout, rate limit, max depth)
tokenizer.py          shared tokenization — the ONE place index/query terms are produced
cli.py                 entrypoint: crawl / index / query / serve subcommands

storage/
  schema.py            DDL for crawl.db and index.db
  crawl_store.py        CrawlStore: frontier, pages, domain/robots state
  index_store.py         IndexStore: documents, terms, postings, corpus stats

crawler/
  url_utils.py         normalize_url, extract_domain
  robots.py             RobotsCache
  rate_limiter.py        RateLimiter
  fetcher.py               Fetcher — single URL in, HTML out, politeness enforced inside
  link_extractor.py    extract_links
  crawl.py               the BFS loop

indexer/
  text_extract.py       HTML -> (title, text)
  build_index.py          reads crawl.db, writes index.db

querier/
  query_parser.py       query string -> terms (via tokenizer.py)
  bm25.py                 BM25Params, idf, score_term, search
  snippet.py                highlighted snippet generation

ui/
  app.py                  FastAPI app (one route)
  rendering.py           snippet markers -> safe <mark> HTML
  templates/results.html

tests/                  one test file per module above
```
