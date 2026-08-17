from tokenizer import tokenize


def test_lowercases_and_stems():
    assert tokenize("Running Flies Easily") == ["run", "fli", "easili"]


def test_removes_stopwords():
    # "the", "and", "of" are dropped; "quick", "brown", "fox" survive.
    assert tokenize("the quick and brown fox of forest") == [
        "quick",
        "brown",
        "fox",
        "forest",
    ]


def test_index_time_and_query_time_produce_identical_tokens():
    doc_text = "Searching for connected searches"
    query_text = "search connection"
    doc_tokens = tokenize(doc_text)
    query_tokens = tokenize(query_text)
    assert doc_tokens == ["search", "connect", "search"]
    assert query_tokens == ["search", "connect"]
    # The whole point: every query token must be able to appear in doc_tokens.
    assert set(query_tokens) <= set(doc_tokens)


def test_strips_punctuation():
    assert tokenize("hello, world!") == ["hello", "world"]


def test_apostrophes_split_contractions_into_separate_tokens():
    # Known simplification: "it's" -> "it" (dropped, stopword) + "s" (kept).
    # A smarter contraction-aware tokenizer is future work, not v1 scope.
    assert tokenize("it's great") == ["s", "great"]


def test_splits_numbers_as_tokens():
    assert tokenize("Python 3 released") == ["python", "3", "releas"]


def test_empty_and_whitespace_only_text():
    assert tokenize("") == []
    assert tokenize("   \n\t  ") == []


def test_all_stopwords_yields_empty_list():
    assert tokenize("the a an of and") == []
