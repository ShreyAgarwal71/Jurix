"""Count what the statute corpus holds, for GET /admin/statute-status (US-02-D, T-33).

statute_status runs three queries on law.statute_chunks, joined to law.corpus_runs for the
sources, and one on law.corpus_runs, and builds the response from their rows: the totals, the
counts and sources of each jurisdiction, a few sample sections, and the newest runs with what
each added, removed and is current through (T-131). It also gives the last successful refresh
and the next scheduled one (T-132, app/services/refresh_schedule.py).

What a reader must know:
- Every number is counted from law.statute_chunks when the page asks, never kept in a counter,
  so it always matches the rows that are stored.
- The last run of a source is the latest finish time among the runs whose chunks are still
  stored. So a run that wrote nothing never appears, a failed run that wrote some batches does,
  and a run in progress counts once it finishes. law.corpus_runs.records_added is not used: a
  later run that rewrites the same sections moves their rows to itself, so an earlier run's
  count no longer says what is stored.
- The ingestion command never deletes rows: a section that was repealed keeps its older run's
  id, so that run's source stays listed until a refresh (app/ingestion/refresh.py) removes it.
- The queries are separate statements, not one snapshot, so during an ingestion a
  response can disagree with itself by one batch; that is harmless for an admin page.
- The first two queries read every row of law.statute_chunks; on the full corpus they take
  under 100 ms (measured on 2026-10-07).
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Row, distinct, func, select
from sqlalchemy.orm import Session

from app.models import CorpusRun, StatuteChunk
from app.models.corpus_run import STATUTE_CORPUS
from app.schemas.statute_status import (
    JurisdictionStatus,
    RefreshRun,
    SampleSection,
    SourceStatus,
    StatuteStatusResponse,
)
from app.services.refresh_schedule import last_successful_refresh, next_scheduled_refresh

# Enough to see that real law is stored, few enough to read.
SAMPLE_COUNT = 5
# How many statute runs the "Refresh runs" table shows.
RECENT_RUN_COUNT = 5


def statute_status(db: Session, now: datetime | None = None) -> StatuteStatusResponse:
    """The response of GET /admin/statute-status, counted from the database now.

    `now` is the moment the next scheduled refresh is counted from; a test passes its own.
    """
    now = now or datetime.now(UTC)
    jurisdictions = jurisdiction_rows(db)
    sources = source_rows(db)
    samples = sample_rows(db)

    sources_of: dict[str, list[SourceStatus]] = defaultdict(list)
    for row in sources:
        sources_of[row.jurisdiction].append(
            SourceStatus(
                source_name=row.source_name,
                chunk_count=row.chunk_count,
                last_run_at=row.last_run_at,
            )
        )
    finished = [row.last_run_at for row in sources if row.last_run_at is not None]

    return StatuteStatusResponse(
        section_count=sum(row.section_count for row in jurisdictions),
        chunk_count=sum(row.chunk_count for row in jurisdictions),
        last_run_at=max(finished, default=None),
        last_succeeded_at=last_successful_refresh(db, STATUTE_CORPUS),
        next_scheduled_at=next_scheduled_refresh(now),
        jurisdictions=[
            JurisdictionStatus(
                jurisdiction=row.jurisdiction,
                section_count=row.section_count,
                chunk_count=row.chunk_count,
                sources=sources_of[row.jurisdiction],
            )
            for row in jurisdictions
        ],
        samples=[
            SampleSection(
                source_id=str(row.id),
                jurisdiction=row.jurisdiction,
                citation=row.citation,
                title=row.title,
            )
            for row in samples
        ],
        recent_runs=[
            RefreshRun(
                run_id=run.id,
                source_name=run.source_name,
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                sections_added=run.sections_added,
                sections_removed=run.sections_removed,
                current_through=run.current_through,
                error=run.error,
            )
            for run in recent_runs(db)
        ],
    )


# --- The queries ---------------------------------------------------------------------------------


def jurisdiction_rows(db: Session) -> Sequence[Row]:
    """One row per jurisdiction, in order: jurisdiction, section_count, chunk_count.

    A section is identified by its external_id within its jurisdiction, so distinct ids are
    distinct sections.
    """
    statement = (
        select(
            StatuteChunk.jurisdiction,
            func.count(distinct(StatuteChunk.external_id)).label("section_count"),
            func.count().label("chunk_count"),
        )
        .group_by(StatuteChunk.jurisdiction)
        .order_by(StatuteChunk.jurisdiction)
    )
    return db.execute(statement).all()


def source_rows(db: Session) -> Sequence[Row]:
    """One row per jurisdiction and source name, in order: jurisdiction, source_name,
    chunk_count, last_run_at.

    Each chunk row points at the run that last wrote it, and the run names its source.
    last_run_at is the latest finish time among those runs, or None while none has finished.
    """
    statement = (
        select(
            StatuteChunk.jurisdiction,
            CorpusRun.source_name,
            func.count().label("chunk_count"),
            func.max(CorpusRun.finished_at).label("last_run_at"),
        )
        .join(CorpusRun, CorpusRun.id == StatuteChunk.corpus_run_id)
        .group_by(StatuteChunk.jurisdiction, CorpusRun.source_name)
        .order_by(StatuteChunk.jurisdiction, CorpusRun.source_name)
    )
    return db.execute(statement).all()


def sample_rows(db: Session) -> Sequence[Row]:
    """The first chunk of each of the SAMPLE_COUNT sections added to the table most recently:
    id, jurisdiction, citation, title.

    Ids come from a sequence, and an upsert keeps a row's id, so a section rewritten by a
    later run keeps its place: these are the sections first stored last, not the last run's.
    """
    statement = (
        select(
            StatuteChunk.id, StatuteChunk.jurisdiction, StatuteChunk.citation, StatuteChunk.title
        )
        .where(StatuteChunk.chunk_index == 0)
        .order_by(StatuteChunk.id.desc())
        .limit(SAMPLE_COUNT)
    )
    return db.execute(statement).all()


def recent_runs(db: Session) -> Sequence[CorpusRun]:
    """The RECENT_RUN_COUNT newest statute runs, every status included, newest first.

    Unlike the sources above, these are read from law.corpus_runs alone, so a run that wrote
    nothing or failed before writing is listed too: a refresh that found nothing new, or one
    whose download failed, must still show on the page.
    """
    statement = (
        select(CorpusRun)
        .where(CorpusRun.corpus_type == STATUTE_CORPUS)
        .order_by(CorpusRun.started_at.desc(), CorpusRun.id.desc())
        .limit(RECENT_RUN_COUNT)
    )
    return db.scalars(statement).all()
