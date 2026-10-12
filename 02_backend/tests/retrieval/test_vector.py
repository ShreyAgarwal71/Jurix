# Tests for app/retrieval/vector.py (US-04-D, T-22).
#
# Tests named test_db_* need the Docker database running and migrated; their rows are rolled
# back (see conftest.py and helpers.py). They search for a made-up sentence and store chunks
# whose text IS that sentence, so those chunks are the closest possible matches whatever else
# the database holds.
# That keeps the tests true on an empty database and on the full corpus alike.

import pytest

from app.retrieval import vector
from app.retrieval.vector import vector_search
from tests.retrieval.helpers import add_cases, add_statutes

QUERY = "A tenant's pet llama ate the landlord's prize-winning tulips during the lease."


# US-04-D acceptance criteria 1 and 2: an Indiana query gets Indiana and federal law, from both
# case law and statutes.
def test_db_an_indiana_search_finds_indiana_cases_and_federal_statutes(session):
    [case] = add_cases(session, [QUERY], jurisdiction="US-IN")
    [statute] = add_statutes(session, [QUERY], jurisdiction="US-FED")

    found = {candidate.chunk_id for candidate in vector_search(session, QUERY, "US-IN", limit=10)}

    assert case.id in found
    assert statute.id in found


def test_db_a_federal_search_never_returns_indiana_sources(session):
    [case] = add_cases(session, [QUERY], jurisdiction="US-IN")
    [statute] = add_statutes(session, [QUERY], jurisdiction="US-FED")

    candidates = vector_search(session, QUERY, "US-FED", limit=50)

    assert {candidate.row.jurisdiction for candidate in candidates} == {"US-FED"}
    assert statute.id in {candidate.chunk_id for candidate in candidates}
    assert case.id not in {candidate.chunk_id for candidate in candidates}


# Acceptance criterion 4: the same query on an unchanged corpus comes back in the same order.
def test_db_results_are_closest_first_and_the_same_every_time(session):
    add_cases(session, [QUERY, "An unrelated opinion about a tax assessment appeal."])

    first = vector_search(session, QUERY, "US-IN", limit=20)
    second = vector_search(session, QUERY, "US-IN", limit=20)

    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    similarities = [candidate.similarity for candidate in first]
    assert similarities == sorted(similarities, reverse=True)
    assert first[0].similarity > 0.99  # the chunk whose text is the query itself


# The HNSW index only hands over its first hnsw.ef_search rows (40 by default) and the
# jurisdiction filter runs on those. Here the 45 closest chunks are Indiana ones, so a federal
# search without vector.use_enough_of_the_index would get nothing back at all (measured on the
# dev corpus: 0 rows instead of 60).
def test_db_a_filtered_search_still_fills_its_limit_when_closer_rows_are_filtered_out(session):
    add_cases(session, [f"{QUERY} Variant {i}." for i in range(45)], jurisdiction="US-IN")
    add_statutes(
        session, [f"A federal statute about farm animals and gardens, part {i}." for i in range(5)]
    )

    candidates = vector_search(session, QUERY, "US-FED", limit=5)

    assert len(candidates) == 5
    assert {candidate.row.jurisdiction for candidate in candidates} == {"US-FED"}


# No database: the jurisdiction is checked before anything is embedded or queried.
def test_an_unsupported_jurisdiction_is_rejected_before_any_search(monkeypatch):
    def no_embedding(query):
        raise AssertionError("must not embed for an unsupported jurisdiction")

    monkeypatch.setattr(vector, "embed_query", no_embedding)

    with pytest.raises(ValueError, match="unsupported jurisdiction"):
        vector_search(None, QUERY, "US-CA")
