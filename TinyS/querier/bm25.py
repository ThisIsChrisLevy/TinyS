"""BM25 ranking, implemented directly (no search library) so the scoring
logic is readable and testable in isolation.

score(D, Q) = sum over query terms t of:
    IDF(t) * (f(t,D) * (k1 + 1)) / (f(t,D) + k1 * (1 - b + b * |D| / avgdl))

f(t,D)   term frequency of t in document D
|D|      length of D in tokens
avgdl    average document length across the corpus
k1, b    tuning constants (defaults: 1.5, 0.75 — the standard Okapi BM25
         defaults; k1 controls term-frequency saturation, b controls how
         much document length is penalized)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from querier.query_parser import parse_query
from querier.snippet import make_snippet
from storage.index_store import DocumentRecord, IndexStore


@dataclass(frozen=True)
class BM25Params:
    k1: float = 1.5
    b: float = 0.75


_DEFAULT_PARAMS = BM25Params()


@dataclass(frozen=True)
class SearchResult:
    doc_id: int
    url: str
    title: str | None
    score: float
    snippet: str


def idf(doc_frequency: int, doc_count: int) -> float:
    """log(1 + (N - n + 0.5) / (n + 0.5)).

    This is the Lucene/Elasticsearch variant of BM25's IDF term, not the
    original Robertson/Sparck-Jones log((N-n+0.5)/(n+0.5)). The original
    can go negative when a term appears in more than half the corpus,
    which then *subtracts* from a document's score for containing a
    common-but-not-stopword term — a surprising, hard-to-explain effect.
    Adding 1 inside the log keeps IDF >= 0 always: a term in every
    document contributes nothing, never a penalty.
    """
    return math.log(1 + (doc_count - doc_frequency + 0.5) / (doc_frequency + 0.5))


def score_term(
    term_frequency: int,
    doc_length: int,
    avg_doc_length: float,
    doc_frequency: int,
    doc_count: int,
    params: BM25Params = _DEFAULT_PARAMS,
) -> float:
    """A single query term's contribution to a single document's score."""
    if term_frequency == 0:
        return 0.0
    numerator = term_frequency * (params.k1 + 1)
    denominator = term_frequency + params.k1 * (
        1 - params.b + params.b * doc_length / avg_doc_length
    )
    return idf(doc_frequency, doc_count) * numerator / denominator


def search(
    query: str, store: IndexStore, top_k: int = 10, params: BM25Params = _DEFAULT_PARAMS
) -> list[SearchResult]:
    terms = parse_query(query)
    stats = store.get_corpus_stats()
    if not terms or stats is None:
        return []

    scores: dict[int, float] = {}
    doc_cache: dict[int, DocumentRecord] = {}

    for term in set(terms):  # unique terms — standard BM25 doesn't weight by query-term repeats
        doc_frequency = store.get_doc_frequency(term)
        if doc_frequency == 0:
            continue
        for posting in store.get_postings(term):
            if posting.doc_id not in doc_cache:
                doc_cache[posting.doc_id] = store.get_document(posting.doc_id)
            doc = doc_cache[posting.doc_id]
            contribution = score_term(
                term_frequency=posting.term_frequency,
                doc_length=doc.length,
                avg_doc_length=stats.avg_doc_length,
                doc_frequency=doc_frequency,
                doc_count=stats.doc_count,
                params=params,
            )
            scores[posting.doc_id] = scores.get(posting.doc_id, 0.0) + contribution

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    results = []
    for doc_id, total_score in ranked:
        doc = doc_cache[doc_id]
        results.append(
            SearchResult(
                doc_id=doc_id,
                url=doc.url,
                title=doc.title,
                score=total_score,
                snippet=make_snippet(doc.text, terms),
            )
        )
    return results
