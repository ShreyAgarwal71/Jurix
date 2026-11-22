# Counts what the case-law corpus holds, for GET /admin/case-law-status (US-01-D, T-20).
#
# Two queries on law.case_law_chunks: one row per court (with the jurisdiction totals added up
# from those), and the newest opinions as samples. Every number is counted from the table when
# the page asks, never kept in a counter, so it always matches what's stored.
#
# Things to know:
# - Noah's statute status needs a third query for the jurisdiction totals; this one doesn't.
#   An opinion always belongs to exactly one court, and save_opinion rewrites all of an
#   opinion's chunks under the same run, so adding up the courts gives the exact totals.
# - "Last run" is the latest finish time among the runs that still own rows, the same rule as
#   app/services/statute_status.py. So a run that saved nothing (say --filed-after a future
#   date) never counts, and neither does law.corpus_runs.records_added.
# - The last successful refresh and the next scheduled one (T-132) come from
#   app/services/refresh_schedule.py, shared with the statute page.
# - The two queries are separate statements, so during an ingestion the totals and the samples
#   can be one opinion apart. That's fine for an admin page.

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Row, cast, distinct, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from app.ingestion.case_law.ingest import CORPUS_TYPE
from app.models import CaseLawChunk, CorpusRun
from app.retrieval.keyword import ENGLISH, best_matches, query_words, quoted
from app.retrieval.scope import SEARCH_JURISDICTIONS
from app.schemas.case_law_status import (
    CaseLawSearchHit,
    CaseLawSearchResponse,
    CaseLawStatusResponse,
    CourtStatus,
    JurisdictionStatus,
    RecentRun,
    SampleCase,
)
from app.services.refresh_schedule import last_successful_refresh, next_scheduled_refresh

# what acceptance criterion 4 asks for: "five sample case titles"
SAMPLE_COUNT = 5
# how many case-law runs the "Recent ingestion runs" table shows
RECENT_RUN_COUNT = 5
# how many opinions the test query lists, and how many matching chunks it reads to find them
SEARCH_HIT_COUNT = 5
SEARCH_POOL = 50
EXCERPT_CHARACTERS = 300


# Builds the response of GET /admin/case-law-status from the database as it is right now.
# Input: db (database session), now (the moment the next scheduled refresh is counted from;
#        the clock when not given, a fixed moment in a test)
# Output: the totals, one entry per jurisdiction with its courts, the newest opinions, and the
#         last successful and next scheduled refresh
# Used in: routers/case_law_status.py
def case_law_status(db: Session, now: datetime | None = None) -> CaseLawStatusResponse:
    now = now or datetime.now(UTC)
    courts = court_rows(db)

    # court_rows is sorted by jurisdiction, so the dict keeps the jurisdictions in that order
    courts_of: dict[str, list[CourtStatus]] = defaultdict(list)
    for row in courts:
        courts_of[row.jurisdiction].append(
            CourtStatus(
                court=row.court,
                court_name=row.court_name,
                opinion_count=row.opinion_count,
                chunk_count=row.chunk_count,
                last_run_at=row.last_run_at,
            )
        )
    jurisdictions = [
        JurisdictionStatus(
            jurisdiction=jurisdiction,
            opinion_count=sum(court.opinion_count for court in its_courts),
            chunk_count=sum(court.chunk_count for court in its_courts),
            courts=its_courts,
        )
        for jurisdiction, its_courts in courts_of.items()
    ]
    finished = [row.last_run_at for row in courts if row.last_run_at is not None]

    return CaseLawStatusResponse(
        opinion_count=sum(entry.opinion_count for entry in jurisdictions),
        chunk_count=sum(entry.chunk_count for entry in jurisdictions),
        last_run_at=max(finished, default=None),
        last_succeeded_at=last_successful_refresh(db, CORPUS_TYPE),
        next_scheduled_at=next_scheduled_refresh(now),
        jurisdictions=jurisdictions,
        samples=[
            SampleCase(
                source_id=str(row.id),
                jurisdiction=row.jurisdiction,
                title=row.title,
                citation=row.citation,
                court_name=row.court_name,
                decision_date=row.decision_date,
                source_url=row.source_url,
            )
            for row in sample_rows(db)
        ],
        recent_runs=[
            RecentRun(
                run_id=run.id,
                corpus_type=run.corpus_type,
                source_name=run.source_name,
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                records_added=run.records_added,
                records_skipped=run.records_skipped,
                sections_added=run.sections_added,
                sections_removed=run.sections_removed,
                current_through=run.current_through,
                error=run.error,
            )
            for run in recent_runs(db)
        ],
    )


# One row per court that has opinions stored, sorted by jurisdiction then court name.
# Each chunk points at the run that last wrote it, so joining the runs and taking the latest
# finish time gives when this court was last refreshed. max() skips runs still in progress,
# so last_run_at is None only while none of the court's runs has finished.
# Input: db
# Output: rows of (jurisdiction, court, court_name, opinion_count, chunk_count, last_run_at)
# Used in: case_law_status
def court_rows(db: Session) -> Sequence[Row]:
    statement = (
        select(
            CaseLawChunk.jurisdiction,
            CaseLawChunk.court,
            CaseLawChunk.court_name,
            func.count(distinct(CaseLawChunk.external_id)).label("opinion_count"),
            func.count().label("chunk_count"),
            func.max(CorpusRun.finished_at).label("last_run_at"),
        )
        .join(CorpusRun, CorpusRun.id == CaseLawChunk.corpus_run_id)
        .group_by(CaseLawChunk.jurisdiction, CaseLawChunk.court, CaseLawChunk.court_name)
        .order_by(CaseLawChunk.jurisdiction, CaseLawChunk.court_name)
    )
    return db.execute(statement).all()


# The first chunk of the SAMPLE_COUNT most recently decided opinions (chunk 0 = one row per
# opinion). Ties on the date go to the newer id, so the list is the same on every load.
# Input: db
# Output: rows of (id, jurisdiction, title, citation, court_name, decision_date, source_url)
# Used in: case_law_status
def sample_rows(db: Session) -> Sequence[Row]:
    statement = (
        select(
            CaseLawChunk.id,
            CaseLawChunk.jurisdiction,
            CaseLawChunk.title,
            CaseLawChunk.citation,
            CaseLawChunk.court_name,
            CaseLawChunk.decision_date,
            CaseLawChunk.source_url,
        )
        .where(CaseLawChunk.chunk_index == 0)
        .order_by(CaseLawChunk.decision_date.desc(), CaseLawChunk.id.desc())
        .limit(SAMPLE_COUNT)
    )
    return db.execute(statement).all()


# The latest case-law runs from law.corpus_runs, every status included, so a re-run that saved
# opinions already stored shows up next to an unchanged opinion count (criteria 3 and 6).
# Input: db
# Output: up to RECENT_RUN_COUNT CorpusRun rows, newest first
# Used in: case_law_status
def recent_runs(db: Session) -> Sequence[CorpusRun]:
    statement = (
        select(CorpusRun)
        .where(CorpusRun.corpus_type == CORPUS_TYPE)
        .order_by(CorpusRun.started_at.desc(), CorpusRun.id.desc())
        .limit(RECENT_RUN_COUNT)
    )
    return db.scalars(statement).all()


# The test query of the status page (acceptance criterion 5): a keyword search run directly on
# law.case_law_chunks, nothing else, listing each opinion once with its citation.
# It reuses keyword.py's pieces (query_words, best_matches, quoted), so it finds chunks the way
# retrieval's keyword search does, only limited to case law.
# Input: db, query (the text typed in the box)
# Output: up to SEARCH_HIT_COUNT opinions, best match first; none when the query has no
#         searchable words
# Used in: routers/case_law_status.py
def search_case_law(db: Session, query: str) -> CaseLawSearchResponse:
    words = query_words(db, query)
    if not words:
        return CaseLawSearchResponse(query=query, hits=[])

    jurisdictions = tuple(
        sorted({code for codes in SEARCH_JURISDICTIONS.values() for code in codes})
    )
    pool = best_matches(CaseLawChunk, words, jurisdictions)
    any_word = cast(" | ".join(quoted(word) for word in words), TSQUERY)
    rank = func.ts_rank_cd(func.to_tsvector(ENGLISH, CaseLawChunk.text), any_word)
    statement = (
        select(CaseLawChunk, pool.c.words_matched)
        .join(pool, pool.c.id == CaseLawChunk.id)
        .order_by(pool.c.words_matched.desc(), rank.desc(), CaseLawChunk.id)
        .limit(SEARCH_POOL)
    )

    hits: list[CaseLawSearchHit] = []
    seen: set[tuple[str, str]] = set()  # (jurisdiction, external_id): one hit per opinion
    for row, words_matched in db.execute(statement).all():
        opinion = (row.jurisdiction, row.external_id)
        if opinion in seen:
            continue
        seen.add(opinion)
        hits.append(
            CaseLawSearchHit(
                source_id=str(row.id),
                title=row.title,
                citation=row.citation,
                court_name=row.court_name,
                decision_date=row.decision_date,
                source_url=row.source_url,
                words_matched=words_matched,
                excerpt=row.text[:EXCERPT_CHARACTERS],
            )
        )
        if len(hits) == SEARCH_HIT_COUNT:
            break
    return CaseLawSearchResponse(query=query, hits=hits)
