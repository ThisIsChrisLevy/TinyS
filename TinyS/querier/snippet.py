"""Builds a highlighted snippet from a document's stored (unstemmed) text.

Query terms are stemmed (they came out of tokenize()), but the document
text is not — it's the original extracted prose, kept that way specifically
so snippets read naturally. So matching means: re-split the text with the
same word-boundary regex tokenize() uses, stem each word individually, and
compare that to the (already-stemmed) query terms. That's the only way to
find "searching" in raw text when the query term is the stem "search".
"""

from __future__ import annotations

from tokenizer import WORD_RE, stem_word

_ELLIPSIS = "..."
_HIGHLIGHT = "**{}**"


def make_snippet(text: str, query_terms: list[str], context_chars: int = 100) -> str:
    query_stems = set(query_terms)
    if not text or not query_stems:
        return _truncate(text, context_chars * 2)

    first_match = next(
        (m for m in WORD_RE.finditer(text) if stem_word(m.group()) in query_stems), None
    )
    if first_match is None:
        return _truncate(text, context_chars * 2)

    center = first_match.start()
    start = max(0, center - context_chars)
    end = min(len(text), center + context_chars)

    prefix = _ELLIPSIS if start > 0 else ""
    suffix = _ELLIPSIS if end < len(text) else ""
    return prefix + _highlight(text[start:end], query_stems) + suffix


def _highlight(window: str, query_stems: set[str]) -> str:
    pieces = []
    cursor = 0
    for m in WORD_RE.finditer(window):
        if stem_word(m.group()) in query_stems:
            pieces.append(window[cursor : m.start()])
            pieces.append(_HIGHLIGHT.format(m.group()))
            cursor = m.end()
    pieces.append(window[cursor:])
    return "".join(pieces)


def _truncate(text: str, length: int) -> str:
    if len(text) <= length:
        return text
    return text[:length].rsplit(" ", 1)[0] + _ELLIPSIS
