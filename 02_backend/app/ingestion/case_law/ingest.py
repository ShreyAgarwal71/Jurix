# Command that pulls Indiana court opinions from CourtListener, splits them into chunks, embeds
# them, and saves them in law.case_law_chunks. Each run gets a row in law.corpus_runs.
#
# Run from 02_backend:
#   uv run python -m app.ingestion.case_law.ingest --limit 20 --dry-run
#   uv run python -m app.ingestion.case_law.ingest --limit 50
#   uv run python -m app.ingestion.case_law.ingest --courts ind --filed-after 2024-01-01
#
# A dry run fetches, parses, and chunks, then prints counts. It doesn't embed anything or touch
# the database, but it does fill the download cache, so the real run after it is fast.
# Re-running is safe: chunks that are already stored get updated in place, not duplicated.
# CourtListener allows about 5 requests a minute, so each new opinion takes ~12 s to fetch.

import argparse
import logging
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai.embeddings import count_tokens, embed_passages
from app.core.db import SessionLocal
from app.ingestion.case_law.chunker import chunk_opinion, embedding_text
from app.ingestion.case_law.courtlistener import iter_opinions
from app.ingestion.case_law.records import COURTS, MALFORMED, CaseLawChunk, Opinion
from app.ingestion.runs import case_law_label, describe_error
from app.models import CorpusRun

# the database model has the same name as the chunker's CaseLawChunk, so it gets a new one here
from app.models.case_law_chunk import SOURCE_CHUNK_CONSTRAINT, SOURCE_TYPE
from app.models.case_law_chunk import CaseLawChunk as CaseLawChunkRow

log = logging.getLogger(__name__)

CORPUS_TYPE = "case_law"
SOURCE_NAME = "courtlistener"
RUNNING, SUCCEEDED, FAILED = "running", "succeeded", "failed"

# columns an upsert never overwrites: the ones that identify a chunk, and source_type
KEY_COLUMNS = {"jurisdiction", "external_id", "chunk_index", "source_type"}


# Reads the command line, then does a dry run or a real run and prints a summary.
# Input: argv (command-line arguments; None means the real ones)
# Output: none (prints a summary)
# Used in: running this file with python -m
def main(argv: list[str] | None = None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)

    skipped = Counter()
    opinions = iter_opinions(args.courts, skipped, args.limit, args.filed_after)
    chunked = chunk_opinions(opinions, skipped)

    if args.dry_run:
        dry_run(chunked, skipped)
        return
    with SessionLocal() as session:
        run = run_ingestion(session, chunked, skipped)
        print_summary(run, skipped)


# Defines the command-line options.
# Input: none
# Output: the argument parser
# Used in: main
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.case_law.ingest",
        description="Fetch, chunk, embed, and store court opinions in law.case_law_chunks.",
    )
    parser.add_argument(
        "--courts",
        nargs="+",
        choices=list(COURTS),
        default=list(COURTS),
        help="CourtListener court ids (default: all of %(default)s)",
    )
    parser.add_argument(
        "--limit", type=positive_int, help="max cases per court (default: no limit)"
    )
    parser.add_argument(
        "--filed-after",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="only opinions filed after this date",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="fetch, parse, and chunk only; no embedding and no database",
    )
    return parser


# Reads a --limit value: a whole number, at least 1.
# 0 or less is refused because the run would fetch nothing but still be recorded as succeeded.
# This only blocks a typo: a run can still end up empty (say --filed-after a future date), so
# anything showing a "last refreshed" date must count only runs that still have rows stored.
# Input: text (what was typed after --limit)
# Output: the number
# Used in: build_parser
def positive_int(text: str) -> int:
    number = int(text)  # argparse turns a ValueError into "invalid positive_int value: 'abc'"
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {number}")
    return number


# Chunks each opinion, skipping (and counting as malformed) any the chunker can't handle.
# Input: opinions (from iter_opinions), skipped (Counter of skip reasons)
# Output: yields one (opinion, its chunks) pair per opinion
# Used in: main
def chunk_opinions(
    opinions: Iterable[Opinion], skipped: Counter
) -> Iterator[tuple[Opinion, list[CaseLawChunk]]]:
    for opinion in opinions:
        try:
            chunks = chunk_opinion(opinion)
        except ValueError as e:
            skipped[MALFORMED] += 1
            log.warning("Skipping %s: %s", opinion.source_url, e)
            continue
        yield opinion, chunks


# Counts what a real run would save, without embedding or touching the database.
# Input: chunked (from chunk_opinions), skipped
# Output: none (prints the counts)
# Used in: main
def dry_run(chunked: Iterable[tuple[Opinion, list[CaseLawChunk]]], skipped: Counter):
    started = time.monotonic()
    opinions = chunks = biggest = 0
    for _, opinion_chunks in chunked:
        opinions += 1
        chunks += len(opinion_chunks)
        for chunk in opinion_chunks:
            biggest = max(biggest, count_tokens(embedding_text(chunk)))

    print(f"Opinions: {opinions}")
    print(f"Chunks: {chunks}")
    print(f"Most tokens in one chunk: {biggest}")
    print(f"Skipped: {skipped_text(skipped)}")
    print(f"Took {time.monotonic() - started:.0f} s")


# Embeds and saves every opinion's chunks, logging the run in law.corpus_runs.
# Each opinion is committed as soon as it's saved, so if the run fails partway through,
# everything saved before that is kept and the run is marked "failed".
# Input: session (database session), chunked (from chunk_opinions), skipped (the Counter that
#        iter_opinions and chunk_opinions fill while `chunked` is read; None counts nothing)
# Output: the CorpusRun row. records_added is the number of opinions saved, records_skipped
#         the number skipped (shown on /admin/case-law-status, acceptance criterion 2).
#         A succeeded run also stores what it is current through (newest_opinion_label).
# Used in: main
def run_ingestion(
    session: Session,
    chunked: Iterable[tuple[Opinion, list[CaseLawChunk]]],
    skipped: Counter | None = None,
) -> CorpusRun:
    run = CorpusRun(
        corpus_type=CORPUS_TYPE, source_name=SOURCE_NAME, status=RUNNING, records_added=0
    )
    session.add(run)
    session.commit()
    log.info("Started corpus run %d", run.id)

    saved = 0
    # BaseException so that stopping with Ctrl-C still marks the run as failed
    try:
        for opinion, chunks in chunked:
            save_opinion(session, opinion, chunks, run.id)
            saved += 1
            log.info("Saved %s (%d chunks), %d so far", opinion.citation, len(chunks), saved)
        run.current_through = newest_opinion_label(session)
        finish_run(session, run, SUCCEEDED, saved, skipped)
    except BaseException as error:
        session.rollback()
        finish_run(session, run, FAILED, saved, skipped, error=describe_error(error))
        raise
    return run


# Embeds one opinion's chunks and upserts them, then commits.
# Chunks already in the table (same jurisdiction, opinion id, and chunk index) are overwritten.
# If the opinion used to have more chunks (say the chunker changed), the extra old ones are
# deleted so they don't hang around with outdated text.
# Input: session, opinion, chunks (all of that opinion's chunks), run_id
# Output: none
# Used in: run_ingestion
def save_opinion(session: Session, opinion: Opinion, chunks: list[CaseLawChunk], run_id: int):
    vectors = embed_passages([embedding_text(chunk) for chunk in chunks])
    rows = [chunk_row(chunk, vector, run_id) for chunk, vector in zip(chunks, vectors, strict=True)]

    statement = insert(CaseLawChunkRow).values(rows)
    updates = {
        column: statement.excluded[column] for column in rows[0] if column not in KEY_COLUMNS
    }
    statement = statement.on_conflict_do_update(
        constraint=SOURCE_CHUNK_CONSTRAINT, set_={**updates, "updated_at": func.now()}
    )
    session.execute(statement)

    session.execute(
        delete(CaseLawChunkRow).where(
            CaseLawChunkRow.jurisdiction == opinion.court.jurisdiction,
            CaseLawChunkRow.external_id == opinion.external_id,
            CaseLawChunkRow.chunk_index >= len(chunks),
        )
    )
    session.commit()


# Turns one chunk and its embedding into a row for law.case_law_chunks.
# Input: chunk, vector (its embedding), run_id
# Output: dict of column name -> value
# Used in: save_opinion
def chunk_row(chunk: CaseLawChunk, vector: list[float], run_id: int) -> dict:
    opinion = chunk.opinion
    return {
        "jurisdiction": opinion.court.jurisdiction,
        "source_type": SOURCE_TYPE,
        "external_id": opinion.external_id,
        "citation": opinion.citation,
        "title": opinion.case_name,
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
        "lead_in": None,
        "embedding": vector,
        "source_url": opinion.source_url,
        "corpus_run_id": run_id,
        "court": opinion.court.id,
        "court_name": opinion.court.name,
        "docket_number": opinion.docket_number,
        "decision_date": opinion.decision_date,
    }


# What a succeeded run's text is current through: the newest decision date stored, as in
# "October 14, 2026, the newest opinion's date" (T-131). None while no opinion is stored.
# Input: session
# Output: the label, or None
# Used in: run_ingestion
def newest_opinion_label(session: Session) -> str | None:
    newest = session.scalar(select(func.max(CaseLawChunkRow.decision_date)))
    return case_law_label(newest) if newest is not None else None


# Records how a run ended.
# Input: session, run, status (SUCCEEDED or FAILED), saved (number of opinions saved),
#        skipped (skip reasons counted so far, or None), error (why a failed run failed, from
#        app/ingestion/runs.py describe_error; None for a run that succeeded)
# Output: none
# Used in: run_ingestion
def finish_run(
    session: Session,
    run: CorpusRun,
    status: str,
    saved: int,
    skipped: Counter | None = None,
    error: str | None = None,
):
    run.status = status
    run.error = error
    run.records_added = saved
    run.records_skipped = sum(skipped.values()) if skipped else 0
    run.finished_at = datetime.now(UTC)
    session.commit()


# Prints how a run ended.
# Input: run, skipped
# Output: none
# Used in: main
def print_summary(run: CorpusRun, skipped: Counter):
    print(f"Corpus run {run.id}: {run.status}")
    print(f"Opinions saved: {run.records_added}")
    print(f"Skipped: {skipped_text(skipped)}")
    if run.finished_at:
        print(f"Took {(run.finished_at - run.started_at).total_seconds():.0f} s")


# Formats the skip counts, e.g. "malformed 2, no_text 1", or "none".
# Input: skipped
# Output: the text
# Used in: dry_run, print_summary
def skipped_text(skipped: Counter) -> str:
    return ", ".join(f"{reason} {count}" for reason, count in sorted(skipped.items())) or "none"


if __name__ == "__main__":
    main()
