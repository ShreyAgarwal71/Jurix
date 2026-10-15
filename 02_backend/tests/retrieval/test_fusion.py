# Tests for app/retrieval/fusion.py (US-04-D, T-27): the reciprocal rank fusion math, the
# repeatable order, the ranks each hit carries, and one hit per source. No database: a
# Candidate only needs a row with an id (and, for one_per_source, the columns naming a source).

from types import SimpleNamespace

import pytest

from app.retrieval.fusion import KEYWORD, MAX_HITS, RRF_K, VECTOR, fuse, one_per_source
from app.retrieval.records import Candidate


# A candidate for a made-up chunk. external_id defaults to one source per chunk.
def candidate(chunk_id: int, external_id: str | None = None, similarity: float = 0.7) -> Candidate:
    row = SimpleNamespace(
        id=chunk_id,
        source_type="statute",
        jurisdiction="US-IN",
        external_id=external_id or f"section-{chunk_id}",
    )
    return Candidate(row=row, similarity=similarity)


def ids(hits) -> list[int]:
    return [hit.candidate.chunk_id for hit in hits]


def test_score_is_the_sum_of_one_over_k_plus_rank():
    hits = fuse([candidate(1), candidate(2)], [candidate(2), candidate(3)])

    scores = {hit.candidate.chunk_id: hit.score for hit in hits}
    assert scores[1] == pytest.approx(1 / (RRF_K + 1))
    assert scores[2] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert scores[3] == pytest.approx(1 / (RRF_K + 2))


def test_a_chunk_both_searches_found_outranks_one_found_by_a_single_search():
    hits = fuse([candidate(1), candidate(2)], [candidate(2), candidate(3)])

    assert ids(hits) == [2, 1, 3]


def test_ties_go_to_the_lower_id_whatever_order_the_lists_come_in():
    # 7 is first in vector, 4 first in keyword: equal scores
    first = fuse([candidate(7)], [candidate(4)])
    again = fuse([candidate(7)], [candidate(4)])

    assert ids(first) == ids(again) == [4, 7]


def test_each_hit_carries_its_rank_in_each_search():
    hits = {
        hit.candidate.chunk_id: hit for hit in fuse([candidate(1), candidate(2)], [candidate(2)])
    }

    assert (hits[1].vector_rank, hits[1].keyword_rank) == (1, None)
    assert (hits[2].vector_rank, hits[2].keyword_rank) == (2, 1)
    assert hits[1].matched_by == (VECTOR,)
    assert hits[2].matched_by == (VECTOR, KEYWORD)


def test_only_keyword_hits_say_so():
    (hit,) = fuse([], [candidate(5)])

    assert hit.matched_by == (KEYWORD,)
    assert hit.vector_rank is None


def test_at_most_limit_hits():
    hits = fuse([candidate(i) for i in range(1, 30)], [])

    assert len(hits) == MAX_HITS


def test_nothing_in_gives_nothing_out():
    assert fuse([], []) == []


def test_one_per_source_keeps_the_best_chunk_of_each_source_in_order():
    # chunks 1 and 3 are two chunks of the same section
    hits = fuse([candidate(1, "s"), candidate(2), candidate(3, "s"), candidate(4)], [])

    kept = one_per_source(hits)

    assert ids(kept) == [1, 2, 4]


def test_one_per_source_stops_at_the_limit():
    hits = fuse([candidate(i) for i in range(1, 30)], [], limit=29)

    assert len(one_per_source(hits, limit=3)) == 3
