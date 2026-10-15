# Merges vector and keyword results into one ranking (US-04-D, T-24).
#
# Reciprocal rank fusion, as the API contract asks (section 4, "initial constant 60"): a chunk
# scores 1/(k + rank) for each search that found it, and the scores are added up. Only ranks
# count, not the raw scores, so the two searches don't need comparable numbers: cosine
# similarity and "query words matched" are on different scales.
#
# Things to know:
# - Both searches return Candidates (records.py), and ids are unique across both chunk tables,
#   so a chunk found by both searches is recognised by its id alone.
# - Ties go to the lower id, so the same query on the same data always gives the same order
#   (acceptance criterion 4).
# - one_per_source keeps each case or section once, by its best chunk: without it a long
#   section filled the top 5 with three chunks of itself (29 U.S.C. § 207 for an overtime
#   question) and pushed other relevant sources out.
# - The relevance gate is not here: services/retrieval.py applies it to each search's list
#   before they are fused ("a separate relevance gate before ranking").

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from app.retrieval.records import Candidate

# The contract's "initial constant 60"; T-27's benchmark may tune it.
RRF_K = 60
# The contract's "up to 10 passages".
MAX_HITS = 10

VECTOR, KEYWORD = "vector", "keyword"


# One fused result: the chunk, its fused score, and where each search ranked it.
# The ranks are what /research/results shows as "found by meaning #2 · words #1", so the merge
# can be seen, not only its outcome.
# Used in: services/retrieval.py
@dataclass(frozen=True)
class FusedHit:
    candidate: Candidate
    score: float
    vector_rank: int | None  # 1-based rank in the vector list, None if vector search missed it
    keyword_rank: int | None  # 1-based rank in the keyword list, None if keyword search missed it

    # Which searches found the chunk, vector first: ("vector",), ("keyword",) or both.
    @property
    def matched_by(self) -> tuple[str, ...]:
        found = []
        if self.vector_rank is not None:
            found.append(VECTOR)
        if self.keyword_rank is not None:
            found.append(KEYWORD)
        return tuple(found)


# Merges the two searches' results with reciprocal rank fusion.
# Input: vector, keyword (Candidates, best first, already through the relevance gate),
#        k (the RRF constant), limit (most hits to return)
# Output: up to `limit` FusedHits, highest score first; ties go to the lower id
# Used in: services/retrieval.py
def fuse(
    vector: Sequence[Candidate],
    keyword: Sequence[Candidate],
    k: int = RRF_K,
    limit: int = MAX_HITS,
) -> list[FusedHit]:
    scores: dict[int, float] = defaultdict(float)
    ranks: dict[int, dict[str, int]] = defaultdict(dict)
    candidates: dict[int, Candidate] = {}
    for name, ranked in ((VECTOR, vector), (KEYWORD, keyword)):
        for rank, candidate in enumerate(ranked, start=1):
            chunk_id = candidate.chunk_id
            if name in ranks[chunk_id]:
                continue  # a search lists each chunk once; ignore a repeat rather than count it twice
            scores[chunk_id] += 1 / (k + rank)
            ranks[chunk_id][name] = rank
            # the row is the same whichever search found it; keep the first one seen
            candidates.setdefault(chunk_id, candidate)

    order = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [
        FusedHit(
            candidate=candidates[chunk_id],
            score=scores[chunk_id],
            vector_rank=ranks[chunk_id].get(VECTOR),
            keyword_rank=ranks[chunk_id].get(KEYWORD),
        )
        for chunk_id in order[:limit]
    ]


# Keeps the best-scoring chunk of each source (an opinion or a statute section), in order.
# A source is its table (source_type), jurisdiction and external id: every chunk of an opinion
# or a section shares them.
# Input: hits (from fuse, best first), limit (most hits to return)
# Output: up to `limit` FusedHits, no two from the same source, best first
# Used in: services/retrieval.py
def one_per_source(hits: Sequence[FusedHit], limit: int = MAX_HITS) -> list[FusedHit]:
    kept: list[FusedHit] = []
    seen: set[tuple[str, str, str]] = set()
    for hit in hits:
        row = hit.candidate.row
        source = (row.source_type, row.jurisdiction, row.external_id)
        if source in seen:
            continue
        seen.add(source)
        kept.append(hit)
        if len(kept) == limit:
            break
    return kept
