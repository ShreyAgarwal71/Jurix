# What the two searches hand to fusion and the relevance gate (US-04-D).
#
# Both searches (vector.py, keyword.py) return Candidates, so fusion.py can merge them without
# caring which search found a chunk. A Candidate keeps the whole stored row: the case-law and
# statute tables differ after their shared columns, and mapping a row to the API response then
# happens in one place (services/retrieval.py).

from dataclasses import dataclass

from app.models import CaseLawChunk, StatuteChunk

# A stored chunk from either table. Ids come from one sequence shared by both tables
# (law.source_id_seq), so an id never belongs to a case chunk and a statute chunk at once,
# which is what makes merging the two searches by id safe.
ChunkRow = CaseLawChunk | StatuteChunk

# The tables every search looks in. Their columns from id to updated_at match name for name,
# so one query works on either.
CHUNK_TABLES: tuple[type[CaseLawChunk] | type[StatuteChunk], ...] = (CaseLawChunk, StatuteChunk)


# One chunk a search found, with its scores.
# frozen: fusion sorts and merges candidates but must never change one.
# Used in: vector.py and keyword.py (built), fusion.py (merged and gated)
@dataclass(frozen=True)
class Candidate:
    row: ChunkRow
    # Cosine similarity to the query (1 - cosine distance): higher means closer. Every
    # candidate has one, keyword hits included, so the relevance gate needs only one rule.
    similarity: float
    # From keyword search: how many different query words the chunk contains (keyword.py ranks
    # by this first). None for a chunk only vector search found.
    keyword_rank: float | None = None

    # The numeric id, for tie-breaks: as numbers, 9 sorts before 10.
    @property
    def chunk_id(self) -> int:
        return self.row.id

    # The id as the API contract writes it.
    @property
    def source_id(self) -> str:
        return str(self.row.id)
