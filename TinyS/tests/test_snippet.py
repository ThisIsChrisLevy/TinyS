from querier.snippet import make_snippet


def test_highlights_matching_word():
    text = "The quick brown fox jumps over the lazy dog"
    assert "**quick**" in make_snippet(text, ["quick"])


def test_highlights_stemmed_matches_in_unstemmed_text():
    # Query term is the stem "search"; the raw text has the inflected form
    # "searching" — the snippet must find and highlight it as-is.
    text = "We are searching for a better algorithm"
    snippet = make_snippet(text, ["search"])
    assert "**searching**" in snippet


def test_no_match_returns_truncated_text_with_ellipsis():
    text = "a" * 500
    snippet = make_snippet(text, ["nonexistent"])
    assert snippet.endswith("...")
    assert len(snippet) < len(text)


def test_empty_query_terms_returns_text_unchanged_if_short():
    text = "some content here"
    assert make_snippet(text, []) == text


def test_ellipsis_added_on_both_sides_when_window_is_truncated():
    text = "start " + ("filler " * 50) + "target " + ("filler " * 50) + "end"
    snippet = make_snippet(text, ["target"], context_chars=20)
    assert snippet.startswith("...")
    assert snippet.endswith("...")
    assert "**target**" in snippet


def test_short_text_needs_no_ellipsis():
    text = "short target text"
    assert make_snippet(text, ["target"], context_chars=100) == "short **target** text"


def test_empty_text_returns_empty():
    assert make_snippet("", ["anything"]) == ""
