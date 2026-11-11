"""Embed parsed statute sections and store them in law.statute_chunks, one row per chunk.

Run from 02_backend, for example:
    uv run python -m app.ingestion.statutes.ingest --source uscode --titles 1 4 --dry-run
    uv run python -m app.ingestion.statutes.ingest --source indiana

A source (uscode.py or indiana.py) yields sections, chunker.py splits each one into chunks, and
every BATCH_SIZE chunks are embedded together, upserted in one statement, and committed. Each run
is a row of law.corpus_runs whose records_added counts the chunks written. A dry run stops after
chunking: it embeds nothing and needs no database.

What a reader must know:
- Re-running is safe. A chunk already stored under the same (jurisdiction, external_id,
  chunk_index) is updated in place and moves to the new run. Rows that a later run no longer
  writes, such as those of a repealed section, are left as they were, with the older run's id.
- run_ingestion catches BaseException rather than Exception, so that a run stopped with Ctrl-C is
  marked failed too, instead of staying "running".
"""

import argparse
import itertools
import logging
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai.embeddings import MAX_CHUNK_TOKENS, count_tokens, embed_passages
from app.core.db import SessionLocal
from app.ingestion.runs import describe_error, label_for_source
from app.ingestion.statutes.chunker import chunk_section, embedding_text
from app.ingestion.statutes.indiana import code_titles, download_code, parse_code_zip
from app.ingestion.statutes.records import DUPLICATE, MALFORMED, StatuteChunk, StatuteSection
from app.ingestion.statutes.uscode import (
    USCODE_BASE_URL,
    USCODE_MIRROR_BASE_URL,
    USCODE_TITLES,
    ReleasePoint,
    discover_release_point,
    download_title,
    parse_release_point,
    parse_title_zip,
)
from app.models import CorpusRun
from app.models.statute_chunk import SOURCE_CHUNK_CONSTRAINT, SOURCE_TYPE

# The table's model has the same name as the chunker's record, which keeps the name here.
from app.models.statute_chunk import StatuteChunk as StatuteChunkRow

log = logging.getLogger(__name__)

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
USCODE, INDIANA = "uscode", "indiana"
# The edition of the Indiana Code to download when --year is not given.
INDIANA_YEAR = 2026
# A version of an Indiana section takes effect on a calendar day in Indiana, so the default
# --as-of is today there, whatever the time zone of the machine running the ingestion.
INDIANA_TIME_ZONE = ZoneInfo("America/Indiana/Indianapolis")
# law.corpus_runs.source_name: the site the text comes from, and which release of it.
USCODE_SOURCE_NAME = "uscode.house.gov {release_point}"
INDIANA_SOURCE_NAME = "iga.in.gov {year}"
CORPUS_TYPE = "statute"
RUNNING, SUCCEEDED, FAILED = "running", "succeeded", "failed"
# Chunks embedded and written together: the model embeds a batch faster than its chunks one by
# one, and one statement per batch keeps round trips to the database few.
BATCH_SIZE = 128
# Sections between progress lines; a full U.S. Code run takes about an hour.
PROGRESS_EVERY = 500
# The columns an upsert never overwrites in a chunk that is already stored: the ones that
# identify it, and source_type, which is always SOURCE_TYPE. Every other column of the row is
# overwritten, and updated_at is set to now().
KEY_COLUMNS = frozenset({"jurisdiction", "external_id", "chunk_index", "source_type"})


@dataclass
class Stats:
    """What a dry run found: what an ingestion would store, and its largest chunk."""

    sections: int = 0
    chunks: int = 0
    chunks_with_lead_in: int = 0
    max_tokens: int = 0  # the most tokens the embedding model would see for one chunk
    elapsed_seconds: float = 0.0


# --- Command line --------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    """Parse the command line, then dry-run or ingest the chosen source and print a summary."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = build_parser()
    args = parser.parse_args(argv)
    skipped: Counter[str] = Counter()
    try:
        if args.source == USCODE:
            source_name, sections = uscode_source(args, skipped)
        else:
            source_name, sections = indiana_source(args, skipped)
    except UnknownTitleError as error:
        # Reported like any other bad argument: the usage line, the message, exit status 2.
        parser.error(str(error))
    section_chunks = chunk_sections(limited(sections, args.limit), skipped)
    if args.dry_run:
        print_dry_run_summary(dry_run(section_chunks, skipped), skipped)
        return
    with SessionLocal() as session:
        run = run_ingestion(session, source_name, section_chunks, skipped)
        print_run_summary(run, skipped)


def build_parser() -> argparse.ArgumentParser:
    """The command-line options; see the module docstring for examples."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.statutes.ingest",
        description="Embed statute sections and store them in law.statute_chunks.",
    )
    parser.add_argument("--source", required=True, choices=[USCODE, INDIANA])
    parser.add_argument(
        "--titles",
        nargs="+",
        metavar="T",
        help="only these titles, separated by spaces, e.g. 1 4 (uscode) or 32 7.1 (indiana); "
        "default: all",
    )
    parser.add_argument("--limit", type=positive_int, metavar="N", help="stop after N sections")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="parse and chunk only, and print statistics; no embedding, no database",
    )
    parser.add_argument(
        "--base-url",
        default=USCODE_BASE_URL,
        metavar="URL",
        help="uscode: download area (default: %(default)s); while the site is under "
        f"maintenance, use {USCODE_MIRROR_BASE_URL}",
    )
    parser.add_argument(
        "--release-point",
        type=release_point_argument,
        metavar="NAME",
        help="uscode: e.g. 119-102not101 (default: the one the download page links to)",
    )
    parser.add_argument(
        "--year", type=int, default=INDIANA_YEAR, help="indiana: edition (default: %(default)s)"
    )
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=datetime.now(INDIANA_TIME_ZONE).date(),
        metavar="YYYY-MM-DD",
        help="indiana: the day on which a version of a section must be law (default: today in "
        "Indiana)",
    )
    return parser


def positive_int(text: str) -> int:
    """A --limit value: a whole number from 1 to sys.maxsize; anything else is a usage error.

    0 is refused because it would record a succeeded run that stored nothing. sys.maxsize is
    the largest stop that itertools.islice accepts, so a larger number is refused too.
    """
    number = int(text)  # argparse turns a ValueError here into "invalid positive_int value"
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {number}")
    if number > sys.maxsize:
        raise argparse.ArgumentTypeError(f"must be at most {sys.maxsize}, not {number}")
    return number


def release_point_argument(text: str) -> ReleasePoint:
    """A --release-point value, parsed; a name of the wrong form is a usage error."""
    try:
        return parse_release_point(text)
    except ValueError as error:
        # argparse shows an ArgumentTypeError's own message, which names the expected form.
        raise argparse.ArgumentTypeError(str(error)) from error


# --- Sources -------------------------------------------------------------------------------------


class UnknownTitleError(ValueError):
    """--titles named something that is not a title of the chosen code."""


def check_titles(asked: list[str], known: list[str], code: str) -> None:
    """Raise UnknownTitleError unless every --titles value is the number of a title of `code`.

    Values are compared as text with the code's own title numbers, so titles joined by a comma
    ("36,50") are rejected along with numbers the code does not have ("99"). Call it before any
    section is read: sections are read lazily, after the run is recorded.
    """
    unknown = [title for title in asked if title not in known]
    if unknown:
        raise UnknownTitleError(
            f"argument --titles: not a title of {code}: {', '.join(map(repr, unknown))}. "
            f"Give one or more of these, separated by spaces: {' '.join(known)}"
        )


def uscode_source(
    args: argparse.Namespace, skipped: Counter[str]
) -> tuple[str, Iterator[StatuteSection]]:
    """The source name and the sections of the U.S. Code titles asked for, title by title.

    --titles is checked before the release point is looked up, which can use the network.
    """
    titles = USCODE_TITLES
    if args.titles is not None:
        check_titles(args.titles, [str(title) for title in USCODE_TITLES], "the U.S. Code")
        titles = [int(title) for title in args.titles]
    release_point = args.release_point  # a ReleasePoint from release_point_argument, or None
    if release_point is None:
        release_point = discover_release_point(args.base_url)
    source_name = USCODE_SOURCE_NAME.format(release_point=release_point.name)
    return source_name, uscode_sections(titles, release_point, args.base_url, skipped)


def uscode_sections(
    titles: list[int],
    release_point: ReleasePoint,
    base_url: str,
    skipped: Counter[str],
    fetch_title: Callable[[int], Path] | None = None,
) -> Iterator[StatuteSection]:
    """The sections of each title in turn. A title is downloaded only once the one before it has
    been read, so that a run stopped by --limit downloads no more than it reads.

    `fetch_title(title)` returns the path of one title's zip. When it is None, download_title
    is called once per title; the refresh passes a function that tries each download three times.
    """
    for title in titles:
        if fetch_title is None:
            zip_path = download_title(title, release_point, base_url)
        else:
            zip_path = fetch_title(title)
        yield from parse_title_zip(zip_path, skipped)


def indiana_source(
    args: argparse.Namespace, skipped: Counter[str]
) -> tuple[str, Iterator[StatuteSection]]:
    """The source name and the sections of the Indiana Code titles asked for, as law on as_of."""
    zip_path = download_code(args.year)
    if args.titles is not None:
        check_titles(args.titles, code_titles(zip_path), f"the {args.year} Indiana Code")
    sections = parse_code_zip(zip_path, args.year, args.as_of, skipped, args.titles)
    return INDIANA_SOURCE_NAME.format(year=args.year), sections


def limited(sections: Iterator[StatuteSection], limit: int | None) -> Iterator[StatuteSection]:
    """The first `limit` sections, or all of them if limit is None."""
    return sections if limit is None else itertools.islice(sections, limit)


# --- Chunking and dry runs -----------------------------------------------------------------------


def chunk_sections(
    sections: Iterable[StatuteSection], skipped: Counter[str]
) -> Iterator[list[StatuteChunk]]:
    """The chunks of each section, one list per section, leaving out sections that cannot be stored.

    A skipped section is logged and counted in `skipped`: as "malformed" when the chunker rejects
    it, and as "duplicate" when a section with its key came earlier in this run. Postgres rejects
    an upsert statement that would update the same row twice, and across statements the second
    copy would silently overwrite the first.
    """
    seen: set[tuple[str, str]] = set()  # (jurisdiction, external_id): a section's key in the table
    for section in sections:
        key = (section.jurisdiction, section.external_id)
        if key in seen:
            skipped[DUPLICATE] += 1
            log.warning("Skipping section %s: it came earlier in this run", section.external_id)
            continue
        seen.add(key)
        try:
            chunks = chunk_section(section)
        except ValueError as error:
            # The chunker's errors start with the section's citation.
            skipped[MALFORMED] += 1
            log.warning("Skipping section %s: %s", section.external_id, error)
            continue
        yield chunks


def dry_run(section_chunks: Iterable[list[StatuteChunk]], skipped: Counter[str]) -> Stats:
    """Count what an ingestion would store, without embedding anything or using the database."""
    stats = Stats()
    started = time.monotonic()
    for chunks in section_chunks:
        stats.sections += 1
        stats.chunks += len(chunks)
        for chunk in chunks:
            stats.max_tokens = max(stats.max_tokens, count_tokens(embedding_text(chunk)))
            if chunk.lead_in:
                stats.chunks_with_lead_in += 1
        if stats.sections % PROGRESS_EVERY == 0:
            log_progress(stats.sections, stats.chunks, started, skipped)
    stats.elapsed_seconds = time.monotonic() - started
    return stats


# --- Ingestion -----------------------------------------------------------------------------------


def run_ingestion(
    session: Session,
    source_name: str,
    section_chunks: Iterable[list[StatuteChunk]],
    skipped: Counter[str],
    current_through: str | None = None,
) -> CorpusRun:
    """Embed and store every chunk, recording the run in law.corpus_runs; return the run.

    The run row is committed before any chunk is written, and each batch as soon as it is written,
    so a run that fails keeps what it wrote. It ends "succeeded", or "failed" with the error
    recorded on the run and re-raised.

    The run's label is stored with the row, so that rows a failed run wrote still say where
    their text came from: `current_through` when given (the refresh passes a dated one), else
    the undated label of `source_name`, such as "release point 119-102not101".
    """
    run = CorpusRun(
        corpus_type=CORPUS_TYPE,
        source_name=source_name,
        status=RUNNING,
        records_added=0,
        current_through=current_through or label_for_source(source_name),
    )
    session.add(run)
    session.commit()
    log.info("Started corpus run %d: %s", run.id, source_name)
    started = time.monotonic()
    sections = written = 0
    batch: list[StatuteChunk] = []
    # BaseException, not Exception: Ctrl-C raises KeyboardInterrupt, and a run stopped that way
    # must not stay "running" forever. Nothing is swallowed; the exception is re-raised.
    try:
        for chunks in section_chunks:
            sections += 1
            batch.extend(chunks)
            while len(batch) >= BATCH_SIZE:
                written += commit_batch(session, batch[:BATCH_SIZE], run.id)
                del batch[:BATCH_SIZE]
            if sections % PROGRESS_EVERY == 0:
                log_progress(sections, written, started, skipped)
        if batch:
            written += commit_batch(session, batch, run.id)
        finish_run(session, run, SUCCEEDED, written)
    except BaseException as error:
        session.rollback()
        finish_run(session, run, FAILED, written, error=describe_error(error))
        raise
    log_progress(sections, written, started, skipped)
    return run


def commit_batch(session: Session, chunks: list[StatuteChunk], run_id: int) -> int:
    """Write one batch and commit it, so that a later failure cannot undo it; return its size."""
    write_batch(session, chunks, run_id)
    session.commit()
    return len(chunks)


def finish_run(
    session: Session, run: CorpusRun, status: str, chunks_written: int, error: str | None = None
) -> None:
    """Record how `run` ended; `error` says why a failed run failed (see describe_error)."""
    run.status = status
    run.records_added = chunks_written
    run.error = error
    run.finished_at = datetime.now(UTC)
    session.commit()


def write_batch(session: Session, chunks: list[StatuteChunk], run_id: int) -> None:
    """Embed `chunks` and upsert them into law.statute_chunks in one statement; do not commit.

    A chunk already stored under the same (jurisdiction, external_id, chunk_index) is overwritten
    and moves to run `run_id`.
    """
    vectors = embed_passages([embedding_text(chunk) for chunk in chunks])
    rows = [chunk_row(chunk, vector, run_id) for chunk, vector in zip(chunks, vectors, strict=True)]
    statement = insert(StatuteChunkRow).values(rows)
    updates = {
        column: statement.excluded[column] for column in rows[0] if column not in KEY_COLUMNS
    }
    statement = statement.on_conflict_do_update(
        constraint=SOURCE_CHUNK_CONSTRAINT, set_={**updates, "updated_at": func.now()}
    )
    session.execute(statement)


def chunk_row(chunk: StatuteChunk, vector: list[float], run_id: int) -> dict[str, object]:
    """The law.statute_chunks row of one chunk, as column name -> value."""
    section = chunk.section
    return {
        "jurisdiction": section.jurisdiction,
        "source_type": SOURCE_TYPE,
        "external_id": section.external_id,
        "citation": section.citation,
        "title": section.heading,
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
        "lead_in": chunk.lead_in or None,  # the column holds NULL, never "", for no lead-in
        "embedding": vector,
        "source_url": section.source_url,
        "corpus_run_id": run_id,
        "code_title": section.code_title,
        "title_name": section.title_name,
        "section": section.section,
        "history": section.history,
        "effective_date": section.effective_date,
    }


# --- Reporting -----------------------------------------------------------------------------------


def log_progress(sections: int, chunks: int, started: float, skipped: Counter[str]) -> None:
    """Log the totals so far, so that a long run shows that it is moving, and how fast."""
    elapsed = time.monotonic() - started
    rate = chunks / elapsed if elapsed > 0 else 0.0
    log.info(
        "%d sections, %d chunks (%.1f chunks/s); skipped: %s",
        sections,
        chunks,
        rate,
        skipped_text(skipped),
    )


def print_dry_run_summary(stats: Stats, skipped: Counter[str]) -> None:
    """Print what a dry run found."""
    print(f"Sections: {stats.sections}")
    print(f"Chunks: {stats.chunks} ({stats.chunks_with_lead_in} with a lead-in)")
    print(f"Most tokens in a chunk: {stats.max_tokens} (limit {MAX_CHUNK_TOKENS})")
    print(f"Elapsed: {stats.elapsed_seconds:.1f} s")
    print(f"Skipped sections: {skipped_text(skipped)}")


def print_run_summary(run: CorpusRun, skipped: Counter[str]) -> None:
    """Print how an ingestion run ended."""
    print(f"Corpus run {run.id} ({run.source_name}): {run.status}")
    print(f"Chunks written: {run.records_added}")
    if run.finished_at is not None:
        elapsed = run.finished_at - run.started_at
        print(f"Elapsed: {elapsed.total_seconds():.1f} s")
    print(f"Skipped sections: {skipped_text(skipped)}")


def skipped_text(skipped: Counter[str]) -> str:
    """'duplicate 1, malformed 2', reasons in alphabetical order; 'none' if nothing was skipped."""
    return ", ".join(f"{reason} {count}" for reason, count in sorted(skipped.items())) or "none"


if __name__ == "__main__":
    main()
