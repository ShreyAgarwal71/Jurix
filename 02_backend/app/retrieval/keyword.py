# Keyword (full-text) search over case law and statutes (US-04-D, T-23).
#
# Finds chunks that share words with the query, as a counterweight to vector search, which finds
# chunks that mean the same thing: exact terms like "security deposit" or "overtime" can get
# blurred in an embedding.
#
# Things to know (each measured on the dev corpus, 13k chunks, before writing this):
# - A chunk needs only SOME of the query's words. Requiring all of them (plainto_tsquery) found
#   0 chunks for an ordinary 15-word description of a deposit dispute.
# - Chunks are ranked by how many DIFFERENT query words they contain, then by ts_rank_cd.
#   ts_rank_cd alone rewards repeating one word: the stemmer turns "security" into "secur", so
#   securities law came first for that deposit description. Counting distinct words put the
#   deposit statute, Ind. Code § 32-31-3-12, first.
# - Each word is its own indexed lookup, and only the best POOL_SIZE chunks get ts_rank_cd,
#   which has to re-read the chunk's text. That took 11 ms where ranking every matching chunk
#   took 840 ms.
# - The document expression is to_tsvector('english', text) with 'english' written into the SQL,
#   exactly the expression ix_case_law_chunks_text_search and ix_statute_chunks_text_search
#   index. With 'english' as a bound parameter instead, Postgres can stop using those indexes.
# - User text never becomes tsquery syntax: the words come out of to_tsvector, and each one is
#   quoted before it's turned into a query.

from sqlalchemy import Text, cast, func, select, text
from sqlalchemy.dialects.postgresql import TSQUERY, array
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_query
from app.retrieval.records import CHUNK_TABLES, Candidate
from app.retrieval.scope import jurisdictions_for
from app.retrieval.vector import DEFAULT_LIMIT

# How many of the best-matching chunks per table get the finer ts_rank_cd ranking.
POOL_SIZE = 500

ENGLISH = text("'english'")


# Finds the chunks that contain the most of the query's words, in the jurisdictions the query
# may search.
# Input: db, query (the text to search for), jurisdiction ("US-IN" or "US-FED"),
#        limit (most candidates to return, across both tables)
# Output: up to `limit` Candidates from both tables, the most query words matched first, then
#         the higher ts_rank_cd, then the lower id. [] when the query has no searchable words.
# Raises: ValueError for an unsupported jurisdiction, before anything is queried
# Used in: services/retrieval.py
def keyword_search(
    db: Session, query: str, jurisdiction: str, limit: int = DEFAULT_LIMIT
) -> list[Candidate]:
    jurisdictions = jurisdictions_for(jurisdiction)
    words = query_words(db, query)
    if not words:
        return []
    any_word = cast(" | ".join(quoted(word) for word in words), TSQUERY)
    vector = embed_query(query)  # only for each hit's similarity, which the relevance gate uses

    found = []  # (sort key, Candidate)
    for table in CHUNK_TABLES:
        document = func.to_tsvector(ENGLISH, table.text)
        pool = best_matches(table, words, jurisdictions)
        rank = func.ts_rank_cd(document, any_word)
        statement = (
            select(
                table,
                pool.c.words_matched,
                rank.label("rank"),
                table.embedding.cosine_distance(vector).label("distance"),
            )
            .join(pool, pool.c.id == table.id)
            # ranked in the database, so only `limit` rows per table are loaded, not the pool
            .order_by(pool.c.words_matched.desc(), rank.desc(), table.id)
            .limit(limit)
        )
        for row, words_matched, rank_value, distance in db.execute(statement).all():
            candidate = Candidate(row=row, similarity=1 - distance, keyword_rank=words_matched)
            found.append(((-words_matched, -rank_value, row.id), candidate))

    found.sort(key=lambda pair: pair[0])
    return [candidate for _, candidate in found[:limit]]


# The query's search words: stemmed, lower-cased, de-duplicated, stop words and punctuation
# removed (e.g. "My landlord kept my deposit" -> ["deposit", "kept", "landlord"]).
# Input: db, query
# Output: the words, in a fixed order (tsvector order), possibly empty
# Used in: keyword_search
def query_words(db: Session, query: str) -> list[str]:
    statement = select(func.unnest(func.tsvector_to_array(func.to_tsvector(ENGLISH, query))))
    return list(db.scalars(statement))


# Quotes one word for tsquery syntax, so characters like ' : & | ! can't act as operators.
# Input: word (from query_words)
# Output: e.g. landlord -> 'landlord', o'brien -> 'o''brien'
# Used in: keyword_search, best_matches
def quoted(word: str) -> str:
    return "'" + word.replace("'", "''") + "'"


# The POOL_SIZE chunks of one table that contain the most query words, as a subquery of
# (id, words_matched). Each word is matched on its own, so every match is an index lookup.
# Input: table (CaseLawChunk or StatuteChunk), words (from query_words), jurisdictions
# Output: subquery with columns id and words_matched
# Used in: keyword_search
def best_matches(table, words: list[str], jurisdictions: tuple[str, ...]):
    word = (
        select(func.unnest(array([quoted(word) for word in words], type_=Text)).label("word"))
    ).subquery()
    document = func.to_tsvector(ENGLISH, table.text)
    words_matched = func.count().label("words_matched")
    return (
        select(table.id, words_matched)
        .join(word, document.op("@@")(cast(word.c.word, TSQUERY)))
        .where(table.jurisdiction.in_(jurisdictions))
        .group_by(table.id)
        .order_by(words_matched.desc(), table.id)
        .limit(POOL_SIZE)
        .subquery()
    )
