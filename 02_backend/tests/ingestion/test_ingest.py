"""Specification of the statute ingestion command in app/ingestion/statutes/ingest.py.

Tests named test_db_* write to law.statute_chunks and law.corpus_runs, so they need the Docker
database running and migrated. Each one runs inside a transaction that is rolled back at the end,
so the dev database is left as it was. run_ingestion commits after every batch; the session joins
the test's transaction with join_transaction_mode="create_savepoint", so those commits only
release savepoints inside it. The other tests need no database. To run only those:
    uv run pytest tests/ingestion/test_ingest.py -k "not test_db_"

Sections come from fixtures/uslm_sample.xml, or are synthetic where a test needs a shape that the
fixture lacks. Embeddings come from the real model, except where a test makes embedding fail. The
command-line tests that need a Code zip build one from a fixture (indiana_title_sample.html or
uslm_sample.xml in fixtures/), and no test uses the network.

One of the test_db_* tests also pins the full-text index on law.statute_chunks.
"""

import logging
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM, MAX_CHUNK_TOKENS
from app.core.db import engine
from app.ingestion.statutes import ingest
from app.ingestion.statutes.chunker import chunk_section
from app.ingestion.statutes.ingest import (
    UnknownTitleError,
    build_parser,
    check_titles,
    chunk_row,
    chunk_sections,
    dry_run,
    run_ingestion,
)
from app.ingestion.statutes.records import StatuteChunk, StatuteSection, Unit
from app.ingestion.statutes.uscode import USCODE_TITLES, ReleasePoint, parse_uslm
from app.models import CorpusRun

# The table's model has the same name as the chunker's record, which keeps the name here.
from app.models import StatuteChunk as StatuteChunkRow
from tests.ingestion.helpers import forbid_fetch, zip_bytes

FIXTURE = Path(__file__).parent / "fixtures" / "uslm_sample.xml"
# A title file of the Indiana Code; it holds Titles 1, 6, 12, 15, 24, 31 and 32.
INDIANA_FIXTURE = Path(__file__).parent / "fixtures" / "indiana_title_sample.html"
INGEST_LOGGER = "app.ingestion.statutes.ingest"
# The source name of the runs these tests record.
SOURCE_NAME = "tests/ingestion/test_ingest.py"
# Synthetic, shaped like 42 U.S.C. § 410(a): a subsection whose chapeau ends in a dash, followed
# by many short paragraphs.
CHAPEAU_A = "(a) The requirements of this section shall not apply with respect to—"
# 3,000 characters and 1,200 tokens without whitespace, which the chunker cannot split.
UNBREAKABLE = "word-" * 600
# The condition a keyword search must use to hit ix_statute_chunks_text_search: the index covers
# exactly this expression. Of the fixture's four sections, only 4 U.S.C. § 116 has the word.
KEYWORD_CONDITION = (
    "to_tsvector('english', text) @@ plainto_tsquery('english', 'telecommunications')"
)


def fixture_sections() -> list[StatuteSection]:
    """The four operative sections of fixtures/uslm_sample.xml. Each fits in one chunk."""
    with FIXTURE.open("rb") as xml:
        return list(parse_uslm(xml, Counter()))


def synthetic_section(number: str, units: list[Unit]) -> StatuteSection:
    """A made-up section of Title 4 numbered `number` and holding `units`."""
    return StatuteSection(
        jurisdiction="US-FED",
        external_id=f"/us/usc/t4/s{number}",
        code_title="4",
        title_name="FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES",
        section=number,
        citation=f"4 U.S.C. § {number}",
        heading="Synthetic section for the ingestion tests",
        units=units,
        history="(Synthetic.)",
        effective_date=None,
        source_url=f"https://example.test/us/usc/t4/s{number}",
    )


def long_section() -> StatuteSection:
    """Subsection (a) and 60 paragraphs of 42 tokens whose lead-in it is: several chunks."""
    paragraphs = [
        Unit(
            label=f"(a)({n})",
            text=(
                f"({n}) any employee of a State or local agency who performs services under a "
                f"contract entered into before January 1, 1990, for the administration of a "
                f"program under part {n} of this subchapter, or"
            ),
            lead_in=CHAPEAU_A,
        )
        for n in range(1, 61)
    ]
    return synthetic_section("9001", [Unit("(a)", CHAPEAU_A, ""), *paragraphs])


def unchunkable_section() -> StatuteSection:
    """A section that the chunker rejects: its one unit is too long and cannot be split."""
    return synthetic_section("9002", [Unit("(a)", f"(a) {UNBREAKABLE}", "")])


def ingest_sections(
    session: Session, sections: list[StatuteSection], skipped: Counter[str]
) -> CorpusRun:
    """Chunk and ingest `sections` as the command does after downloading and parsing."""
    return run_ingestion(session, SOURCE_NAME, chunk_sections(sections, skipped), skipped)


def rows_of_run(session: Session, run: CorpusRun) -> int:
    """How many rows of law.statute_chunks `run` was the last to write."""
    count = select(func.count()).select_from(StatuteChunkRow)
    return session.scalar(count.where(StatuteChunkRow.corpus_run_id == run.id))


def all_rows(session: Session) -> int:
    """How many rows law.statute_chunks holds."""
    return session.scalar(select(func.count()).select_from(StatuteChunkRow))


def ingest_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    """What the ingest module logged; parsing the fixture also logs, from the parser's logger."""
    return [record.getMessage() for record in caplog.records if record.name == INGEST_LOGGER]


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def fail_if_called(what: str) -> Callable[..., None]:
    """A stand-in for `what` that fails the test if it is called, whatever its arguments."""

    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"{what} must not be used")

    return fail


@pytest.fixture
def indiana_zip(tmp_path, monkeypatch) -> Path:
    """A Code zip holding the Indiana fixture, which the command gets in place of a download."""
    zip_path = tmp_path / "code.zip"
    zip_path.write_bytes(zip_bytes({"code/32.html": INDIANA_FIXTURE.read_bytes()}))
    monkeypatch.setattr(ingest, "download_code", lambda year: zip_path)
    return zip_path


# --- Command line --------------------------------------------------------------------------------


def test_parser_reads_the_source_the_titles_and_the_dry_run_flag():
    args = build_parser().parse_args(["--source", "uscode", "--titles", "1", "4", "--dry-run"])

    assert (args.source, args.titles, args.dry_run) == ("uscode", ["1", "4"], True)


def test_parser_reads_as_of_as_a_date():
    args = build_parser().parse_args(["--source", "indiana", "--as-of", "2026-10-02"])

    assert args.as_of == date(2026, 10, 2)


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--source", "texas"], id="unknown-source"),
        pytest.param([], id="no-arguments"),
    ],
)
def test_parser_rejects_a_missing_or_unknown_source(argv):
    with pytest.raises(SystemExit):
        build_parser().parse_args(argv)


def test_check_titles_accepts_titles_of_the_code():
    check_titles(["1", "54"], [str(title) for title in USCODE_TITLES], "the U.S. Code")


def test_check_titles_names_every_value_that_is_not_a_title():
    known = [str(title) for title in USCODE_TITLES]

    with pytest.raises(UnknownTitleError) as error:
        check_titles(["4", "36,50", "53"], known, "the U.S. Code")

    message = str(error.value)
    assert "not a title of the U.S. Code: '36,50', '53'." in message
    assert message.endswith("separated by spaces: " + " ".join(known))


def test_main_rejects_an_unknown_uscode_title_before_the_network_and_the_database(
    monkeypatch, capsys
):
    forbid_fetch(monkeypatch)
    monkeypatch.setattr(ingest, "SessionLocal", fail_if_called("SessionLocal"))

    with pytest.raises(SystemExit) as error:
        ingest.main(["--source", "uscode", "--titles", "36,50"])

    assert error.value.code == 2
    assert "argument --titles: not a title of the U.S. Code: '36,50'." in capsys.readouterr().err


def test_main_rejects_an_unknown_indiana_title_before_parsing_and_the_database(
    indiana_zip, monkeypatch, capsys
):
    monkeypatch.setattr(ingest, "parse_code_zip", fail_if_called("parse_code_zip"))
    monkeypatch.setattr(ingest, "SessionLocal", fail_if_called("SessionLocal"))

    with pytest.raises(SystemExit) as error:
        ingest.main(["--source", "indiana", "--year", "2026", "--titles", "32", "99"])

    assert error.value.code == 2
    stderr = capsys.readouterr().err
    assert "not a title of the 2026 Indiana Code: '99'." in stderr
    assert "separated by spaces: 1 6 12 15 24 31 32" in stderr


def test_main_dry_run_reads_the_titles_asked_for(indiana_zip, capsys):
    ingest.main(["--source", "indiana", "--titles", "32", "--as-of", "2026-10-02", "--dry-run"])

    assert "Sections: 2\n" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        pytest.param(
            ["--source", "uscode", "--titles", "1", "--release-point", "119_102"],
            "argument --release-point: Not a release point name: '119_102'",
            id="release-point-of-the-wrong-form",
        ),
        pytest.param(
            ["--source", "uscode", "--release-point", "119-102not101", "--limit", "-1"],
            "argument --limit: must be at least 1, not -1",
            id="negative-limit",
        ),
        pytest.param(
            ["--source", "indiana", "--limit", "0"],
            "argument --limit: must be at least 1, not 0",
            id="zero-limit",
        ),
        pytest.param(
            ["--source", "uscode", "--limit", "ten"],
            "argument --limit: invalid positive_int value: 'ten'",
            id="limit-that-is-not-a-number",
        ),
        pytest.param(
            ["--source", "uscode", "--limit", str(sys.maxsize + 1)],
            f"argument --limit: must be at most {sys.maxsize}",
            id="limit-beyond-what-islice-takes",
        ),
    ],
)
def test_main_rejects_a_bad_release_point_or_limit_before_reading_a_source(
    argv, message, monkeypatch, capsys
):
    # argparse checks both values while parsing, so no source is read and no run is recorded.
    monkeypatch.setattr(ingest, "uscode_source", fail_if_called("uscode_source"))
    monkeypatch.setattr(ingest, "indiana_source", fail_if_called("indiana_source"))

    with pytest.raises(SystemExit) as error:
        ingest.main(argv)

    assert error.value.code == 2
    assert message in capsys.readouterr().err


def test_main_dry_run_reads_the_release_point_asked_for_and_stops_at_the_limit(
    tmp_path, monkeypatch, capsys
):
    title_zip = tmp_path / "usc.zip"
    title_zip.write_bytes(zip_bytes({"usc.xml": FIXTURE.read_bytes()}))
    downloads: list[tuple[int, ReleasePoint]] = []

    def serve_fixture(title: int, release_point: ReleasePoint, base_url: str) -> Path:
        # Stands in for download_title: every title gets the fixture's four sections.
        downloads.append((title, release_point))
        return title_zip

    forbid_fetch(monkeypatch)
    monkeypatch.setattr(ingest, "download_title", serve_fixture)

    ingest.main(
        ["--source", "uscode", "--release-point", "119-102not101", "--limit", "1", "--dry-run"]
    )

    # One section was asked for, so only Title 1 was fetched: titles are downloaded lazily.
    assert downloads == [(1, ReleasePoint("119", "102not101"))]
    assert "Sections: 1\n" in capsys.readouterr().out


# --- Chunking, dry runs and rows: no database needed ---------------------------------------------


def test_section_the_chunker_rejects_is_logged_with_its_citation_and_counted_as_malformed(caplog):
    good, bad = fixture_sections()[0], unchunkable_section()
    skipped: Counter[str] = Counter()

    with caplog.at_level(logging.WARNING, logger=INGEST_LOGGER):
        section_chunks = list(chunk_sections([bad, good], skipped))

    assert [chunks[0].section.external_id for chunks in section_chunks] == [good.external_id]
    assert skipped == Counter({"malformed": 1})
    [message] = ingest_messages(caplog)
    assert bad.citation in message


def test_section_whose_id_came_earlier_in_the_run_is_logged_and_counted_as_duplicate(caplog):
    section = fixture_sections()[0]
    skipped: Counter[str] = Counter()

    with caplog.at_level(logging.WARNING, logger=INGEST_LOGGER):
        section_chunks = list(chunk_sections([section, section], skipped))

    assert len(section_chunks) == 1
    assert skipped == Counter({"duplicate": 1})
    [message] = ingest_messages(caplog)
    assert section.external_id in message


def test_dry_run_counts_sections_and_chunks_within_the_token_limit_without_a_database():
    # The long section is added so that chunks outnumber sections: each fixture section is one.
    sections = [*fixture_sections(), long_section()]
    long_chunks = len(chunk_section(long_section()))
    skipped: Counter[str] = Counter()

    stats = dry_run(chunk_sections(sections, skipped), skipped)

    assert stats.sections == 5
    assert stats.chunks == 4 + long_chunks
    # Every chunk of the long section but its first starts with a paragraph led in by (a).
    assert stats.chunks_with_lead_in == long_chunks - 1
    assert 0 < stats.max_tokens <= MAX_CHUNK_TOKENS


def test_chunk_row_holds_the_section_metadata_the_chunk_and_its_run():
    lead_in = "(a) The flag should be displayed—"
    units = [Unit("(a)", lead_in, ""), Unit("(a)(1)", "(1) from sunrise to sunset.", lead_in)]
    section = replace(synthetic_section("9003", units), effective_date=date(2026, 7, 1))
    chunk = StatuteChunk(
        section, chunk_index=1, text="(1) from sunrise to sunset.", lead_in=lead_in
    )
    vector = [0.5] * EMBEDDING_DIM

    row = chunk_row(chunk, vector, run_id=7)

    assert row == {
        "jurisdiction": "US-FED",
        "source_type": "statute",
        "external_id": "/us/usc/t4/s9003",
        "citation": "4 U.S.C. § 9003",
        "title": "Synthetic section for the ingestion tests",
        "chunk_index": 1,
        "text": "(1) from sunrise to sunset.",
        "lead_in": "(a) The flag should be displayed—",
        "embedding": vector,
        "source_url": "https://example.test/us/usc/t4/s9003",
        "corpus_run_id": 7,
        "code_title": "4",
        "title_name": "FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES",
        "section": "9003",
        "history": "(Synthetic.)",
        "effective_date": date(2026, 7, 1),
    }


@pytest.mark.parametrize(
    ("lead_in", "stored"),
    [
        pytest.param("", None, id="empty-becomes-null"),
        pytest.param(CHAPEAU_A, CHAPEAU_A, id="non-empty-is-kept"),
    ],
)
def test_chunk_row_stores_an_empty_lead_in_as_null_and_any_other_unchanged(lead_in, stored):
    section = synthetic_section("9003", [Unit("(a)", CHAPEAU_A, "")])
    chunk = StatuteChunk(section, chunk_index=0, text=CHAPEAU_A, lead_in=lead_in)

    assert chunk_row(chunk, [0.0] * EMBEDDING_DIM, run_id=1)["lead_in"] == stored


# --- Database tests ------------------------------------------------------------------------------
# These need the Docker database running and migrated (docker compose up -d, then
# uv run alembic upgrade head). Their names start with test_db_ so that -k can leave them out.


def test_db_each_chunk_is_stored_as_one_row_of_the_run(session):
    sections = fixture_sections()
    chunks = [chunk for section in sections for chunk in chunk_section(section)]

    run = ingest_sections(session, sections, Counter())

    rows = session.scalars(
        select(StatuteChunkRow).where(StatuteChunkRow.corpus_run_id == run.id)
    ).all()
    assert sorted((row.external_id, row.chunk_index) for row in rows) == sorted(
        (chunk.section.external_id, chunk.chunk_index) for chunk in chunks
    )
    assert all(row.jurisdiction == "US-FED" for row in rows)
    assert all(row.source_type == "statute" for row in rows)
    assert all(len(row.embedding) == EMBEDDING_DIM for row in rows)


def test_db_finished_run_is_recorded_as_succeeded_with_the_chunks_written(session):
    run = ingest_sections(session, fixture_sections(), Counter())

    assert (run.corpus_type, run.status) == ("statute", "succeeded")
    assert run.records_added == rows_of_run(session, run)
    assert run.finished_at is not None


def test_db_lead_in_is_stored_on_later_chunks_and_null_on_the_first(session):
    run = ingest_sections(session, [long_section()], Counter())

    lead_ins = session.scalars(
        select(StatuteChunkRow.lead_in)
        .where(StatuteChunkRow.corpus_run_id == run.id)
        .order_by(StatuteChunkRow.chunk_index)
    ).all()
    assert len(lead_ins) > 1
    assert lead_ins[0] is None
    assert lead_ins[1:] == [CHAPEAU_A] * (len(lead_ins) - 1)


def test_db_ingesting_the_same_sections_twice_updates_the_rows_in_place(session):
    first = ingest_sections(session, fixture_sections(), Counter())
    rows_after_first = all_rows(session)
    written_by_first = rows_of_run(session, first)

    second = ingest_sections(session, fixture_sections(), Counter())

    assert all_rows(session) == rows_after_first
    assert rows_of_run(session, second) == written_by_first
    assert rows_of_run(session, first) == 0


def test_db_run_with_a_section_the_chunker_rejects_succeeds_and_stores_the_others(session):
    good = fixture_sections()

    run = ingest_sections(session, [good[0], unchunkable_section(), *good[1:]], Counter())

    stored_ids = session.scalars(
        select(StatuteChunkRow.external_id).where(StatuteChunkRow.corpus_run_id == run.id)
    ).all()
    assert run.status == "succeeded"
    assert set(stored_ids) == {section.external_id for section in good}


def test_db_section_repeated_in_a_run_is_stored_once(session):
    # Both copies fall in one batch, and Postgres rejects an upsert that updates a row twice.
    section = long_section()

    run = ingest_sections(session, [section, section], Counter())

    assert run.status == "succeeded"
    assert rows_of_run(session, run) == len(chunk_section(section))


@pytest.mark.parametrize(
    ("source_name", "given", "stored"),
    [
        pytest.param(
            "uscode.house.gov 119-102not101",
            None,
            "release point 119-102not101",
            id="from-the-source-name",
        ),
        pytest.param("iga.in.gov 2026", None, "the 2026 edition", id="indiana"),
        pytest.param(
            "iga.in.gov 2026",
            "the 2026 edition, downloaded November 12, 2026",
            "the 2026 edition, downloaded November 12, 2026",
            id="given-by-the-refresh",
        ),
        pytest.param(SOURCE_NAME, None, None, id="unknown-source"),
    ],
)
def test_db_a_run_stores_its_label_when_it_starts_and_keeps_it_when_it_fails(
    session, source_name, given, stored
):
    seen_at_start: list[str | None] = []

    def sections_then_failure() -> Iterator[list[StatuteChunk]]:
        # Read before the first section: the run row exists and must already carry its label.
        seen_at_start.append(
            session.scalar(
                select(CorpusRun.current_through)
                .where(CorpusRun.source_name == source_name)
                .order_by(CorpusRun.id.desc())
                .limit(1)
            )
        )
        raise RuntimeError("the download broke off")
        yield  # makes this function a generator, read lazily as the real sections are

    with pytest.raises(RuntimeError):
        run_ingestion(session, source_name, sections_then_failure(), Counter(), given)

    run = session.scalars(
        select(CorpusRun).where(CorpusRun.source_name == source_name).order_by(CorpusRun.id.desc())
    ).first()
    assert run.status == "failed"
    assert seen_at_start == [stored]
    assert run.current_through == stored


def test_db_failed_embedding_marks_the_run_failed_and_propagates_the_error(session, monkeypatch):
    def embedding_fails(texts: Sequence[str]) -> list[list[float]]:
        raise RuntimeError("embedding model unavailable")

    monkeypatch.setattr(ingest, "embed_passages", embedding_fails)

    with pytest.raises(RuntimeError, match="embedding model unavailable"):
        ingest_sections(session, fixture_sections(), Counter())

    status, finished_at, error = session.execute(
        select(CorpusRun.status, CorpusRun.finished_at, CorpusRun.error).where(
            CorpusRun.source_name == SOURCE_NAME
        )
    ).one()
    assert status == "failed"
    assert finished_at is not None
    assert error == "RuntimeError: embedding model unavailable"


def test_db_keyword_search_on_the_indexed_expression_uses_the_text_search_index(session):
    run = ingest_sections(session, fixture_sections(), Counter())
    # With sequential scans off the planner must answer from an index, and KEYWORD_CONDITION is
    # the query's only condition, so only an index on that exact expression can answer it.
    session.execute(text("SET LOCAL enable_seqscan = off"))
    plan = session.scalars(
        text(f"EXPLAIN SELECT id FROM law.statute_chunks WHERE {KEYWORD_CONDITION}")
    ).all()
    # Limited to this run's rows: on a loaded dev database thousands of real chunks match too.
    found = session.scalars(
        text(
            "SELECT external_id FROM law.statute_chunks "
            f"WHERE {KEYWORD_CONDITION} AND corpus_run_id = :run_id"
        ),
        {"run_id": run.id},
    ).all()

    assert any("ix_statute_chunks_text_search" in line for line in plan)
    assert found == ["/us/usc/t4/s116"]
