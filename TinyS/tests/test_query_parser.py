from querier.query_parser import parse_query
from tokenizer import tokenize


def test_parse_query_tokenizes():
    assert parse_query("Searching Engines") == ["search", "engin"]


def test_parse_query_matches_the_shared_tokenizer_exactly():
    assert parse_query("hello world") == tokenize("hello world")
