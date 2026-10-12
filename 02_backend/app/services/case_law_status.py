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
# - The two queries are separate statements, so during an ingestion the totals and the samples
#   can be one opinion apart. That's fine for an admin page.

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import Row, distinct, func, select
from sqlalchemy.orm import Session

from app.models import CaseLawChunk, CorpusRun
from app.schemas.case_law_status import (
    CaseLawStatusResponse,
    CourtStatus,
    JurisdictionStatus,
    SampleCase,
)

# what acceptance criterion 4 asks for: "five sample case titles"
SAMPLE_COUNT = 5


# Builds the response of GET /admin/case-law-status from the database as it is right now.
# Input: db (database session)
# Output: the totals, one entry per jurisdiction with its courts, and the newest opinions
# Used in: routers/case_law_status.py
def case_law_status(db: Session) -> CaseLawStatusResponse:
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
        jurisdictions=jurisdictions,
        samples=[
            SampleCase(
                source_id=str(row.id),
                jurisdiction=row.jurisdiction,
                title=row.title,
                citation=row.citation,
                court_name=row.court_name,
                decision_date=row.decision_date,
            )
            for row in sample_rows(db)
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
# Output: rows of (id, jurisdiction, title, citation, court_name, decision_date)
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
        )
        .where(CaseLawChunk.chunk_index == 0)
        .order_by(CaseLawChunk.decision_date.desc(), CaseLawChunk.id.desc())
        .limit(SAMPLE_COUNT)
    )
    return db.execute(statement).all()
