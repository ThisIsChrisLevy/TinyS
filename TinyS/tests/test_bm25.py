import math

import pytest

from querier.bm25 import BM25Params, idf, score_term

# -- idf ----------------------------------------------------------------


def test_idf_hand_computed():
    # idf(5, 10) = ln(1 + (10-5+0.5)/(5+0.5)) = ln(1 + 5.5/5.5) = ln(2)
    assert idf(5, 10) == pytest.approx(math.log(2))


def test_idf_never_negative_even_for_ubiquitous_term():
    assert idf(10, 10) > 0  # term present in every document


def test_idf_decreases_as_document_frequency_increases():
    assert idf(1, 10) > idf(5, 10) > idf(10, 10)


# -- score_term -------------------------------------------------------------


def test_score_term_hand_computed_at_average_length():
    # tf=1, doc_length == avg_doc_length -> length-normalization factor is 1:
    #   denominator = tf + k1*(1 - b + b*1) = 1 + 1.5*1 = 2.5
    #   numerator   = tf*(k1+1) = 1*2.5 = 2.5
    #   score       = idf(5,10) * 2.5/2.5 = idf(5,10) = ln(2)
    score = score_term(
        term_frequency=1, doc_length=100, avg_doc_length=100.0, doc_frequency=5, doc_count=10
    )
    assert score == pytest.approx(math.log(2))


def test_score_term_zero_when_term_frequency_zero():
    assert score_term(0, 100, 100.0, 5, 10) == 0.0


def test_score_term_saturates_with_term_frequency():
    once = score_term(1, 100, 100.0, 5, 10)
    twice = score_term(2, 100, 100.0, 5, 10)
    ten_times = score_term(10, 100, 100.0, 5, 10)
    assert once < twice < ten_times
    assert twice < 2 * once  # sublinear: doubling tf doesn't double the score


def test_score_term_penalizes_longer_than_average_documents():
    short = score_term(1, 100, 100.0, 5, 10)
    long_doc = score_term(1, 300, 100.0, 5, 10)
    assert long_doc < short


def test_b_zero_disables_length_normalization():
    params = BM25Params(b=0.0)
    short = score_term(1, 100, 100.0, 5, 10, params=params)
    long_doc = score_term(1, 300, 100.0, 5, 10, params=params)
    assert short == pytest.approx(long_doc)
