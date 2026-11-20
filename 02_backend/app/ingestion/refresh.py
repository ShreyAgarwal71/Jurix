"""Refresh the corpus source by source: the U.S. Code, the Indiana Code, then case law.

Run from 02_backend, for example:
    python -m app.ingestion.refresh                                  every source
    python -m app.ingestion.refresh --source uscode --titles 1 4     a small run
    python -m app.ingestion.refresh --source case_law --limit 5

Each source is one step, and each step is one row of law.corpus_runs that records how many
sections it added and removed. The steps reuse the ingestion commands (statutes/ingest.py and
case_law/ingest.py) to download, parse, embed and store; this module decides what to fetch,
counts what changed and removes what left the source.

What a reader must know:
- Every network step is tried ATTEMPTS times (with_attempts). CourtListener requests keep the
  four attempts that case_law/courtlistener.py already makes.
- A step that fails leaves one failed run whose error names its stage, and the next step still
  runs. Ctrl-C stops the whole command.
- Statute sections that left the source are deleted, which is the first code that deletes law.
  It happens only after a step read its whole scope and its run succeeded, never with --limit,
  and a brake refuses a removal that is too large (finish_statute_refresh).
- One refresh runs at a time (refresh_lock): each one removes the rows it did not write, so two
  at once would delete each other's.
"""

import argparse
import itertools
import logging
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, engine
from app.ingestion.case_law import ingest as case_law_ingest
from app.ingestion.case_law.courtlistener import iter_opinions
from app.ingestion.case_law.records import COURTS, Opinion
from app.ingestion.runs import USCODE_SITE, describe_error, indiana_label, uscode_label
from app.ingestion.statutes.indiana import JURISDICTION as INDIANA_JURISDICTION
from app.ingestion.statutes.indiana import code_titles, download_code, parse_code_zip
from app.ingestion.statutes.ingest import CORPUS_TYPE as STATUTE_CORPUS_TYPE
from app.ingestion.statutes.ingest import (
    FAILED,
    INDIANA,
    INDIANA_SOURCE_NAME,
    INDIANA_TIME_ZONE,
    INDIANA_YEAR,
    LOG_FORMAT,
    SUCCEEDED,
    USCODE,
    USCODE_SOURCE_NAME,
    UnknownTitleError,
    check_titles,
    chunk_sections,
    limited,
    positive_int,
    run_ingestion,
    uscode_sections,
)
from app.ingestion.statutes.records import StatuteSection
from app.ingestion.statutes.uscode import (
    JURISDICTION,  # the U.S. Code's jurisdiction code, "US-FED"
    USCODE_BASE_URL,
    USCODE_TITLES,
    ReleasePoint,
    discover_release,
    download_title,
)
from app.models import CorpusRun
from app.models.case_law_chunk import CaseLawChunk as CaseLawChunkRow

# The table's model has the same name as the chunker's record, which keeps the name here.
from app.models.statute_chunk import StatuteChunk as StatuteChunkRow

log = logging.getLogger(__name__)

# The --source names: USCODE and INDIANA are the ingestion command's own; case law is added here.
CASE_LAW = "case_law"
SOURCES = [USCODE, INDIANA, CASE_LAW]  # also the order in which the steps run
STATUTE_SOURCES = (USCODE, INDIANA)
# How each source is named in the line printed for it.
SOURCE_LABELS = {USCODE: "U.S. Code", INDIANA: "Indiana Code", CASE_LAW: "Case law"}
# The source name of a failed U.S. Code run whose release point was never found: the site
# alone, "uscode.house.gov", which is USCODE_SOURCE_NAME without a release point.
USCODE_UNKNOWN_SOURCE_NAME = USCODE_SITE

# The stage a failed run's error starts with: what the step was doing when it failed.
STAGE_RELEASE_POINT = "finding the release point"
STAGE_INDIANA_DOWNLOAD = "downloading the Indiana Code"
STAGE_USCODE = "refreshing the U.S. Code"
STAGE_INDIANA = "refreshing the Indiana Code"
STAGE_CASE_LAW = "adding new opinions"

# Cases asked of each court per run when --limit is not given: about 44 requests for the two
# courts, inside CourtListener's 50 an hour (measured 2026-10-14).
CASE_LAW_LIMIT = 20

REFRESH_LOCK_KEY = 20261112  # any fixed number: the name of this lock in the database

ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 30  # chosen: long enough for a brief outage, short for a month's job

# The removal brake: a step refuses to remove more than this share of the sections it had
# stored, or MIN_REMOVED_ALLOWED sections if that is more. Chosen, not measured: a source that
# lost this much more likely changed its format than repealed that much law.
MAX_REMOVED_SHARE = 0.05
MIN_REMOVED_ALLOWED = 20


# --- Command line --------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Run the chosen steps one after the other and return the exit status.

    0 when every step succeeded, 1 when one failed or another refresh is running; a usage error
    exits with 2 through argparse.
    """
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = build_parser()
    args = parser.parse_args(argv)
    sources = chosen_sources(args)
    check_arguments(parser, args, sources)
    with refresh_lock() as held:
        if not held:
            print("Another refresh is running; this one did nothing.", file=sys.stderr)
            return 1
        all_succeeded = True
        with SessionLocal() as session:
            for source in sources:
                try:
                    run = run_step(session, source, args)
                except UnknownTitleError as error:
                    # Indiana's titles can be checked only once the Code is downloaded.
                    parser.error(str(error))
                print(summary_line(source, run))
                all_succeeded = all_succeeded and run.status == SUCCEEDED
    return 0 if all_succeeded else 1


def build_parser() -> argparse.ArgumentParser:
    """The command-line options; see the module docstring for examples."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.refresh",
        description="Refresh the corpus and record what each source added and removed.",
    )
    parser.add_argument(
        "--source",
        nargs="+",
        choices=SOURCES,
        default=SOURCES,
        help="one or more sources, separated by spaces (default: all, in this order: %(default)s)",
    )
    parser.add_argument(
        "--titles",
        nargs="+",
        metavar="T",
        help="only these titles, e.g. 1 4 (uscode) or 32 7.1 (indiana); needs exactly one "
        "statute source",
    )
    parser.add_argument(
        "--limit",
        type=positive_int,
        metavar="N",
        help="statutes: stop after N sections, and remove nothing; case law: N cases per court "
        f"(default {CASE_LAW_LIMIT})",
    )
    parser.add_argument(
        "--base-url",
        default=USCODE_BASE_URL,
        metavar="URL",
        help="uscode: download area (default: %(default)s)",
    )
    return parser


def chosen_sources(args: argparse.Namespace) -> list[str]:
    """The sources asked for, each once, in the order of SOURCES."""
    return [source for source in SOURCES if source in args.source]


def check_arguments(
    parser: argparse.ArgumentParser, args: argparse.Namespace, sources: list[str]
) -> None:
    """Report a usage error (exit status 2) for --titles that cannot be honoured.

    --titles belongs to one statute source. The U.S. Code's titles are checked here, before the
    lock and the network, as the ingestion command checks them; Indiana's are checked by its step
    against the downloaded Code.
    """
    if args.titles is None:
        return
    if len(sources) != 1 or sources[0] not in STATUTE_SOURCES:
        parser.error("argument --titles: needs exactly one statute source, uscode or indiana")
    if sources[0] == USCODE:
        try:
            check_titles(args.titles, [str(title) for title in USCODE_TITLES], "the U.S. Code")
        except UnknownTitleError as error:
            parser.error(str(error))


def run_step(session: Session, source: str, args: argparse.Namespace) -> CorpusRun:
    """Run the step of one source with the command's arguments; return its run."""
    if source == USCODE:
        return refresh_uscode(session, args.titles, args.limit, args.base_url)
    if source == INDIANA:
        return refresh_indiana(session, args.titles, args.limit)
    return refresh_case_law(session, args.limit or CASE_LAW_LIMIT)


def summary_line(source: str, run: CorpusRun) -> str:
    """The one line printed for a step: its run, how it ended, what changed, and why it failed."""
    line = (
        f"{SOURCE_LABELS[source]}: run {run.id} {run.status}, "
        f"sections added {count_text(run.sections_added)}, "
        f"removed {count_text(run.sections_removed)}"
    )
    if run.error:
        line += f" ({run.error})"
    return line


def count_text(count: int | None) -> str:
    """A count for the printed line; None, a count that was not taken, as 'not counted'."""
    return "not counted" if count is None else str(count)


# --- One refresh at a time, three attempts -------------------------------------------------------


@contextmanager
def refresh_lock() -> Iterator[bool]:
    """Yield True when this process holds the lock, False when another refresh has it."""
    key = {"key": REFRESH_LOCK_KEY}
    with engine.connect() as connection:
        held = bool(connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), key))
        connection.commit()  # the lock belongs to the connection, not to this transaction
        try:
            yield held
        finally:
            if held:  # a pooled connection stays open, so the lock is given back by hand
                connection.scalar(text("SELECT pg_advisory_unlock(:key)"), key)
                connection.commit()


def with_attempts[T](
    action: Callable[[], T], what: str, pause: Callable[[float], None] = time.sleep
) -> T:
    """Run `action` up to ATTEMPTS times, pausing between tries; the last error is raised.
    It catches OSError (a failed request) and ValueError (a page or a file that is not what was
    asked for), the two things the download module raises."""
    for attempt in range(1, ATTEMPTS):
        try:
            return action()
        except (OSError, ValueError) as error:
            log.warning(
                "%s failed (attempt %d of %d), trying again in %d s: %s",
                what,
                attempt,
                ATTEMPTS,
                RETRY_PAUSE_SECONDS,
                error,
            )
            pause(RETRY_PAUSE_SECONDS)
    return action()  # the last attempt: its error, if any, is raised to the caller


# --- Failed steps --------------------------------------------------------------------------------


def highest_run_id(session: Session) -> int:
    """The id of the newest run, or 0; a step notes it first to find the run it makes."""
    return session.scalar(select(func.max(CorpusRun.id))) or 0


def record_failure(
    session: Session,
    corpus_type: str,
    source_name: str,
    stage: str,
    error: Exception,
    before_id: int,
) -> CorpusRun:
    """Make sure a failed step leaves one failed run whose error names `stage`; return that run.

    If ingestion had started, run_ingestion already made the run (an id above `before_id`) and
    marked it failed; otherwise the step failed before any run existed, and one is written here.
    """
    session.rollback()  # whatever the failed step left unfinished
    run = session.scalar(
        select(CorpusRun)
        .where(CorpusRun.source_name == source_name, CorpusRun.id > before_id)
        .order_by(CorpusRun.id.desc())
        .limit(1)
    )
    if run is None:
        run = CorpusRun(
            corpus_type=corpus_type,
            source_name=source_name,
            status=FAILED,
            records_added=0,
            finished_at=datetime.now(UTC),
        )
        session.add(run)
    run.status = FAILED
    run.error = f"{stage}: {describe_error(error)}"
    session.commit()
    return run


# --- The U.S. Code -------------------------------------------------------------------------------


def refresh_uscode(
    session: Session,
    titles: list[str] | None,
    limit: int | None,
    base_url: str = USCODE_BASE_URL,
    pause: Callable[[float], None] = time.sleep,
) -> CorpusRun:
    """Re-ingest the U.S. Code titles that are behind the current release point; return the run.

    `titles` (from --titles) replaces the choice of titles_behind. The run's label carries the
    date the download page gives for the release point, read from the same fetch.
    """
    before_id = highest_run_id(session)
    try:
        release = with_attempts(
            lambda: discover_release(base_url), "Finding the release point", pause
        )
    except Exception as error:  # noqa: BLE001 (recorded on a failed run; the next step runs)
        return record_failure(
            session,
            STATUTE_CORPUS_TYPE,
            USCODE_UNKNOWN_SOURCE_NAME,
            STAGE_RELEASE_POINT,
            error,
            before_id,
        )
    release_point = release.release_point
    source_name = USCODE_SOURCE_NAME.format(release_point=release_point.name)
    # A run stopped by --limit reads only part of its titles. Its own name keeps titles_behind
    # from taking those titles for current at this release point.
    run_name = source_name if limit is None else f"{source_name} (limit {limit})"
    label = uscode_label(release_point.name, release.released)
    try:
        if titles is not None:
            chosen = [int(title) for title in titles]
        else:
            chosen = titles_behind(session, source_name)
        skipped: Counter[str] = Counter()
        if not chosen:
            # Every title is current: a succeeded run that wrote nothing. Its counts are known
            # (nothing added, nothing removed), so the status page shows 0 and 0, not dashes.
            run = run_ingestion(session, run_name, iter(()), skipped, current_through=label)
            run.sections_added = run.sections_removed = 0
            session.commit()
            return run
        sections = uscode_sections(
            chosen,
            release_point,
            base_url,
            skipped,
            fetch_title=title_fetcher(release_point, base_url, pause),
        )
        scope_titles = [str(title) for title in chosen]  # code_title is text
        return refresh_statutes(
            session,
            run_name,
            JURISDICTION,
            scope_titles,
            sections,
            limit,
            skipped,
            current_through=label,
        )
    except Exception as error:  # noqa: BLE001 (recorded on a failed run; the next step runs)
        return record_failure(
            session, STATUTE_CORPUS_TYPE, run_name, STAGE_USCODE, error, before_id
        )


def title_fetcher(
    release_point: ReleasePoint, base_url: str, pause: Callable[[float], None]
) -> Callable[[int], Path]:
    """A function that downloads one title's zip, trying ATTEMPTS times; for uscode_sections."""

    def fetch_title(title: int) -> Path:
        return with_attempts(
            lambda: download_title(title, release_point, base_url),
            f"Downloading Title {title} of the U.S. Code",
            pause,
        )

    return fetch_title


def titles_behind(session: Session, source_name: str) -> list[int]:
    """The U.S. Code titles whose stored rows are not all from a succeeded run named
    `source_name` (the current release point), titles with no rows included. A title that a
    failed run touched is therefore tried again next time."""
    rows = session.execute(
        select(StatuteChunkRow.code_title, CorpusRun.source_name, CorpusRun.status)
        .join(CorpusRun, CorpusRun.id == StatuteChunkRow.corpus_run_id)
        .where(StatuteChunkRow.jurisdiction == JURISDICTION)
        .group_by(StatuteChunkRow.code_title, CorpusRun.source_name, CorpusRun.status)
    ).all()
    current = {t for t, name, status in rows if name == source_name and status == SUCCEEDED}
    stale = {t for t, name, status in rows if name != source_name or status != SUCCEEDED}
    return [t for t in USCODE_TITLES if str(t) in stale or str(t) not in current]


# --- The Indiana Code ----------------------------------------------------------------------------


def refresh_indiana(
    session: Session,
    titles: list[str] | None,
    limit: int | None,
    pause: Callable[[float], None] = time.sleep,
) -> CorpusRun:
    """Download the Indiana Code afresh and re-ingest it whole, or `titles`; return the run.

    Each section is the version in force today in Indiana, and the run's label names the day
    of the download there. An unknown title raises UnknownTitleError, which main reports as a
    usage error.
    """
    before_id = highest_run_id(session)
    source_name = INDIANA_SOURCE_NAME.format(year=INDIANA_YEAR)
    try:
        zip_path = with_attempts(
            lambda: download_code(INDIANA_YEAR, fresh=True), "Downloading the Indiana Code", pause
        )
    except Exception as error:  # noqa: BLE001 (recorded on a failed run; the next step runs)
        return record_failure(
            session, STATUTE_CORPUS_TYPE, source_name, STAGE_INDIANA_DOWNLOAD, error, before_id
        )
    today = datetime.now(INDIANA_TIME_ZONE).date()  # the day of the download, in Indiana
    try:
        if titles is not None:
            check_titles(titles, code_titles(zip_path), f"the {INDIANA_YEAR} Indiana Code")
        skipped: Counter[str] = Counter()
        sections = parse_code_zip(zip_path, INDIANA_YEAR, today, skipped, titles)
        return refresh_statutes(
            session,
            source_name,
            INDIANA_JURISDICTION,
            titles,
            sections,
            limit,
            skipped,
            current_through=indiana_label(INDIANA_YEAR, today),
        )
    except UnknownTitleError:
        raise  # a usage error, not a failed step
    except Exception as error:  # noqa: BLE001 (recorded on a failed run; the next step runs)
        return record_failure(
            session, STATUTE_CORPUS_TYPE, source_name, STAGE_INDIANA, error, before_id
        )


# --- Counting and removing statute sections ------------------------------------------------------


def refresh_statutes(
    session: Session,
    source_name: str,
    jurisdiction: str,
    titles: list[str] | None,
    sections: Iterator[StatuteSection],
    limit: int | None,
    skipped: Counter[str],
    current_through: str | None = None,
) -> CorpusRun:
    """Ingest `sections` as one run, then count what changed in its scope and remove what left.

    `titles` are the code_title strings of the scope (None: every title of the jurisdiction).
    A run stopped by --limit did not read its whole scope, so it removes nothing.
    `current_through` is the run's label (see run_ingestion).
    """
    before = stored_ids(session, in_scope(jurisdiction, titles))
    section_chunks = chunk_sections(limited(sections, limit), skipped)
    run = run_ingestion(session, source_name, section_chunks, skipped, current_through)
    finish_statute_refresh(session, run, jurisdiction, titles, before, complete=limit is None)
    return run


def in_scope(jurisdiction: str, titles: list[str] | None) -> list:
    """The filter for one step's rows. `titles` are code_title strings; None means every title.
    Never pass an empty list as None: that would turn "no title" into "every title"."""
    conditions = [StatuteChunkRow.jurisdiction == jurisdiction]
    if titles is not None:
        conditions.append(StatuteChunkRow.code_title.in_(titles))
    return conditions


def stored_ids(session: Session, scope: list) -> set[str]:
    """The external ids of the sections stored in `scope` (see in_scope)."""
    return set(session.scalars(select(StatuteChunkRow.external_id).distinct().where(*scope)))


def finish_statute_refresh(
    session: Session,
    run: CorpusRun,
    jurisdiction: str,
    titles: list[str] | None,
    before: set[str],
    complete: bool,
) -> None:
    """`before`: the external ids stored in scope when the step began. A section the parser
    skipped this time counts as gone; an Indiana section that changed version is one gone and
    one added, because its id carries the version."""
    scope = in_scope(jurisdiction, titles)
    written = stored_ids(session, [*scope, StatuteChunkRow.corpus_run_id == run.id])
    gone = before - written
    run.sections_added = len(written - before)
    run.sections_removed = 0
    if complete and len(gone) > max(MIN_REMOVED_ALLOWED, MAX_REMOVED_SHARE * len(before)):
        run.status = FAILED
        run.error = (
            f"removal refused: {len(gone)} of {len(before)} stored sections are not in the source"
        )
    elif complete:
        # Older runs' rows only (a smaller id), so an ingestion started later keeps its rows.
        # This also removes the tail chunks of a section that got shorter.
        session.execute(
            delete(StatuteChunkRow).where(*scope, StatuteChunkRow.corpus_run_id < run.id)
        )
        run.sections_removed = len(gone)
    session.commit()


# --- Case law ------------------------------------------------------------------------------------


def refresh_case_law(session: Session, limit: int = CASE_LAW_LIMIT) -> CorpusRun:
    """Add the opinions each court filed on or after its newest stored decision date; return
    the run.

    Both courts go into one run. Case law is never removed, so sections_removed is 0, and
    sections_added counts the opinions that were not stored before: the newest day's opinions
    are read and saved again by every run, and they are not counted twice.
    """
    before_id = highest_run_id(session)
    try:
        before = stored_opinion_ids(session)
        newest = {court_id: newest_decision_date(session, court_id) for court_id in COURTS}
        skipped: Counter[str] = Counter()
        opinions = itertools.chain.from_iterable(
            court_opinions(court_id, newest[court_id], limit, skipped) for court_id in COURTS
        )
        chunked = case_law_ingest.chunk_opinions(opinions, skipped)
        run = case_law_ingest.run_ingestion(session, chunked, skipped)
        count_new_opinions(session, run, before)
        return run
    except Exception as error:  # noqa: BLE001 (recorded on a failed run; the next step runs)
        return record_failure(
            session,
            case_law_ingest.CORPUS_TYPE,
            case_law_ingest.SOURCE_NAME,
            STAGE_CASE_LAW,
            error,
            before_id,
        )


def stored_opinion_ids(session: Session, *conditions) -> set[str]:
    """The external ids (CourtListener opinion ids) of the stored opinions that meet
    `conditions`; of every stored opinion when none is given."""
    return set(session.scalars(select(CaseLawChunkRow.external_id).distinct().where(*conditions)))


def newest_decision_date(session: Session, court_id: str) -> date | None:
    """The newest decision date stored for one court, or None when it has no opinion stored."""
    return session.scalar(
        select(func.max(CaseLawChunkRow.decision_date)).where(CaseLawChunkRow.court == court_id)
    )


def court_opinions(
    court_id: str, filed_after: date | None, limit: int, skipped: Counter[str]
) -> Iterator[Opinion]:
    """One court's opinions filed on or after `filed_after` (CourtListener's bound includes
    that day), at most `limit` cases, newest first.

    Because results come newest first, a court that returns as many cases as the limit may have
    older new opinions that were not reached, and a warning says so. Cases are counted as the
    opinions yielded plus those skipped, which is never fewer than the cases read, so the
    warning is never missed (a case with two opinions can raise it early).
    """
    court_skipped: Counter[str] = Counter()
    yielded = 0
    try:
        for opinion in iter_opinions([court_id], court_skipped, limit, filed_after):
            yielded += 1
            yield opinion
    finally:
        skipped.update(court_skipped)
    if yielded + sum(court_skipped.values()) >= limit:
        log.warning(
            "%s returned %d cases, the limit: older new opinions may be missing",
            court_id,
            limit,
        )


def count_new_opinions(session: Session, run: CorpusRun, before: set[str]) -> None:
    """Record on `run` how many opinions it stored that were not stored before; none removed."""
    written = stored_opinion_ids(session, CaseLawChunkRow.corpus_run_id == run.id)
    run.sections_added = len(written - before)
    run.sections_removed = 0
    session.commit()


if __name__ == "__main__":
    sys.exit(main())
