# Tests for app/retrieval/keyword.py (US-04-D, T-23).
#
# Tests named test_db_* need the Docker database running and migrated; their rows are rolled
# back (see conftest.py and helpers.py). They search for made-up words ("zorblax", "quindle",
# "frumious") that no real statute or opinion contains, so only the rows a test adds can match,
# whatever else the database holds.

import pytest

from app.retrieval import keyword
from app.retrieval.keyword import keyword_search, quoted
from tests.retrieval.helpers import add_cases, add_statutes


def ids(candidates) -> list[int]:
    return [candidate.chunk_id for candidate in candidates]


# The bug requiring every word would cause: a real description has words no chunk contains.
def test_db_a_chunk_needs_only_some_of_the_query_words(session):
    [statute] = add_statutes(session, ["The zorblax shall be returned to the tenant."])

    found = keyword_search(
        session, "My zorblax was never returned and nobody explained anything at all", "US-FED"
    )

    assert statute.id in ids(found)


# Measured on the real corpus: ts_rank_cd alone put securities law (one word, "secur", repeated)
# above the deposit statute. Distinct words matched must come first.
def test_db_more_different_words_beat_one_word_repeated(session):
    repeated, varied = add_statutes(
        session,
        [
            "Zorblax zorblax zorblax zorblax zorblax zorblax zorblax zorblax.",
            "A quindle and a frumious zorblax.",
        ],
    )

    found = keyword_search(session, "frumious quindle zorblax", "US-FED")

    assert ids(found)[:2] == [varied.id, repeated.id]
    assert [candidate.keyword_rank for candidate in found[:2]] == [3, 1]


# US-04-D acceptance criteria 1 and 2: both tables are searched, within the query's scope.
def test_db_an_indiana_search_finds_indiana_cases_and_federal_statutes(session):
    [case] = add_cases(session, ["The quindle doctrine applies here."], jurisdiction="US-IN")
    [statute] = add_statutes(session, ["Each quindle must be registered."], jurisdiction="US-FED")

    found = ids(keyword_search(session, "quindle", "US-IN"))

    assert case.id in found
    assert statute.id in found


def test_db_a_federal_search_never_returns_indiana_sources(session):
    [case] = add_cases(session, ["The quindle doctrine applies here."], jurisdiction="US-IN")
    [statute] = add_statutes(session, ["Each quindle must be registered."], jurisdiction="US-FED")

    found = keyword_search(session, "quindle", "US-FED")

    assert {candidate.row.jurisdiction for candidate in found} == {"US-FED"}
    assert statute.id in ids(found)
    assert case.id not in ids(found)


# Acceptance criterion 4: the same query on an unchanged corpus comes back in the same order.
# Three rows tie on every score, so only the id tie-break decides their order.
def test_db_ties_come_back_in_the_same_order_every_time(session):
    rows = add_statutes(session, ["The frumious rule.", "The frumious rule.", "The frumious rule."])

    first = ids(keyword_search(session, "frumious", "US-FED"))
    second = ids(keyword_search(session, "frumious", "US-FED"))

    assert first == second
    assert [i for i in first if i in {row.id for row in rows}] == sorted(row.id for row in rows)


# The relevance gate needs a real similarity on every keyword hit too.
def test_db_keyword_hits_carry_a_real_similarity(session):
    add_statutes(session, ["A quindle and a frumious zorblax."])

    [candidate, *_] = keyword_search(session, "frumious quindle zorblax", "US-FED")

    assert -1.0 <= candidate.similarity <= 1.0
    assert candidate.similarity > 0.5  # the chunk is almost the query itself


def test_db_a_query_of_only_stop_words_finds_nothing(session):
    assert keyword_search(session, "the and of it was", "US-IN") == []


# Characters that mean something in tsquery syntax must be treated as plain text.
def test_db_operator_characters_in_the_query_are_harmless(session):
    [statute] = add_statutes(session, ["A quindle and a frumious zorblax."])

    found = keyword_search(session, 'zorblax\'s "quindle" & | ! : * (50%) <-> frumious', "US-FED")

    assert ids(found)[0] == statute.id


# ---- No database -------------------------------------------------------------------------


def test_words_are_quoted_so_they_cannot_act_as_operators():
    assert quoted("landlord") == "'landlord'"
    assert quoted("o'brien") == "'o''brien'"


def test_an_unsupported_jurisdiction_is_rejected_before_any_search(monkeypatch):
    def no_words(db, query):
        raise AssertionError("must not query for an unsupported jurisdiction")

    monkeypatch.setattr(keyword, "query_words", no_words)

    with pytest.raises(ValueError, match="unsupported jurisdiction"):
        keyword_search(None, "quindle", "US-CA")
