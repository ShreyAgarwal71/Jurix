# Vector search over case law and statutes (US-04-D, T-22).
#
# Embeds the query once, then asks each chunk table for its nearest chunks by cosine distance,
# keeping only the jurisdictions the query may search (scope.py). Both tables' results are
# merged into one list, closest first.
#
# Things to know:
# - Each table query orders by cosine distance and nothing else. That's the only ordering the
#   HNSW index (ix_*_embedding, built with vector_cosine_ops) can serve; adding a second sort
#   key would make Postgres read and sort every matching row instead. Ties are broken by id
#   afterwards, in Python.
# - An HNSW scan returns at most hnsw.ef_search rows (40 by default), and the jurisdiction
#   filter is applied to those rows afterwards, so without the two settings below a limit of 50
#   could quietly come back with 40 or fewer. ef_search is raised to cover the limit, and
#   iterative scan (pgvector 0.8+) keeps scanning until enough rows pass the filter. The
#   "relaxed" order it allows is why the results are re-sorted here.
# - SET LOCAL lasts until the end of the current transaction, so it doesn't leak into other
#   requests that reuse the database connection.

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_query
from app.retrieval.records import CHUNK_TABLES, Candidate
from app.retrieval.scope import jurisdictions_for

# How many candidates each search hands to fusion by default: a generous pool to fuse into the
# top 10. T-27's benchmark may tune it.
DEFAULT_LIMIT = 50


# Finds the chunks closest in meaning to the query, in the jurisdictions the query may search.
# Input: db, query (the text to search for), jurisdiction ("US-IN" or "US-FED"),
#        limit (most candidates to return, across both tables)
# Output: up to `limit` Candidates from both tables, closest first; ties go to the lower id
# Raises: ValueError for an unsupported jurisdiction, before anything is embedded or queried
# Used in: services/retrieval.py
def vector_search(
    db: Session, query: str, jurisdiction: str, limit: int = DEFAULT_LIMIT
) -> list[Candidate]:
    jurisdictions = jurisdictions_for(jurisdiction)
    vector = embed_query(query)

    use_enough_of_the_index(db, limit)
    candidates = []
    for table in CHUNK_TABLES:
        distance = table.embedding.cosine_distance(vector)
        statement = (
            select(table, distance.label("distance"))
            .where(table.jurisdiction.in_(jurisdictions))
            .order_by(distance)
            .limit(limit)
        )
        candidates += [
            Candidate(row=row, similarity=1 - distance)
            for row, distance in db.execute(statement).all()
        ]

    candidates.sort(key=lambda candidate: (-candidate.similarity, candidate.chunk_id))
    return candidates[:limit]


# Lets the HNSW index return at least `limit` rows that pass the jurisdiction filter.
# Input: db, limit
# Output: none (changes two settings until the end of the transaction)
# Used in: vector_search
def use_enough_of_the_index(db: Session, limit: int):
    # SET doesn't take bind parameters, so the number is made an int and written into the SQL.
    # pgvector allows 1 to 1000; iterative scan carries on past it if the filter needs more.
    # The floor is 100, not pgvector's default 40: at 40 the scan missed a chunk whose text was
    # the query itself when that text sat far from all legal text, as plain-language queries do
    # (measured 2026-10-12 on the full statute corpus; 100 found it, for about 0.7 ms more).
    ef_search = min(max(int(limit), 100), 1000)
    db.execute(text(f"SET LOCAL hnsw.ef_search = {ef_search}"))
    db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
