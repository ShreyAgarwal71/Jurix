"""Count what the statute corpus holds, for GET /admin/statute-status (US-02-D, T-33).

statute_status runs three queries on law.statute_chunks, joined to law.corpus_runs for the
sources, and builds the response from their rows: the totals, the counts and sources of each
jurisdiction, and a few sample sections.

What a reader must know:
- Every number is counted from law.statute_chunks when the page asks, never kept in a counter,
  so it always matches the rows that are stored.
- The last run of a source is the latest finish time among the runs whose chunks are still
  stored. So a run that wrote nothing never appears, a failed run that wrote some batches does,
  and a run in progress counts once it finishes. law.corpus_runs.records_added is not used: a
  later run that rewrites the same sections moves their rows to itself, so an earlier run's
  count no longer says what is stored.
- Ingestion never deletes rows: a section that was repealed keeps its older run's id, so that
  run's source stays listed.
- The three queries are separate statements, not one snapshot, so during an ingestion a
  response can disagree with itself by one batch; that is harmless for an admin page.
- The first two queries read every row of law.statute_chunks; on the full corpus they take
  under 100 ms (measured on 2026-10-07).
"""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import Row, distinct, func, select
from sqlalchemy.orm import Session

from app.models import CorpusRun, StatuteChunk
from app.schemas.statute_status import (
    JurisdictionStatus,
    SampleSection,
    SourceStatus,
    StatuteStatusResponse,
)

# Enough to see that real law is stored, few enough to read.
SAMPLE_COUNT = 5


def statute_status(db: Session) -> StatuteStatusResponse:
    """The response of GET /admin/statute-status, counted from the database now."""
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
