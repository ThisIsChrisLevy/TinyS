"""Tokenization shared by the indexer and querier. Both call `tokenize()`
directly — never duplicate this logic — because BM25 scoring only makes
sense if a query term and the index term it's compared against went
through exactly the same pipeline.
"""

from __future__ import annotations

import re

import snowballstemmer

# Public (not "_"-prefixed): the querier's snippet generator reuses this
# exact word-boundary definition to find, in a document's original-case
# text, the same words tokenize() would have produced from it — using a
# different regex there would risk snippets disagreeing with what actually
# matched. Case-insensitive by character class rather than re.IGNORECASE
# so matched groups keep whatever casing the source text had.
WORD_RE = re.compile(r"[A-Za-z0-9]+")
_stemmer = snowballstemmer.stemmer("english")

# A small, pragmatic list of common English function words — not the full
# SMART/NLTK stopword list (~500+ words), just enough to keep postings
# lists from being dominated by words that carry no ranking signal.
STOPWORDS = frozenset(
    """
    a an and are as at be been but by for from
    has have he her his i if in into is it its
    of on or our she that the their there these
    they this to was we were what when where
    which who will with would you your
    """.split()
)


def tokenize(text: str) -> list[str]:
    """lowercase -> extract word/number tokens -> drop stopwords -> stem."""
    words = WORD_RE.findall(text.lower())
    words = [w for w in words if w not in STOPWORDS]
    return _stemmer.stemWords(words)


def stem_word(word: str) -> str:
    """Stem a single already-extracted word. Used by the snippet generator,
    which needs to test individual words found in raw text rather than
    running the full tokenize() pipeline (which would also drop stopwords —
    not what you want when scanning text for match positions).
    """
    return _stemmer.stemWord(word.lower())
