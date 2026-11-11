"""T-133 part 1: three of the refresh cases of user story US-03-D, run through the command.

Each test calls refresh.main, as `python -m app.ingestion.refresh` does, with every source
faked: the release point, the title downloads, CourtListener and the embedding model. The
command's session is the test's own, inside a transaction that is rolled back at the end, so
the database is left as it was. The retries are the real ones, with a pause that only records.

The U.S. Code title of these tests, 901, is a number no real title has, so a refresh here never
reads, counts or removes a real row. Stored sections hold "Old text of section N." and the
source's sections "(a) New text of section N.", so a row shows which of the two wrote it.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import engine
from app.ingestion import refresh
from app.models.statute_chunk import StatuteChunk as StatuteChunkRow
from tests.ingestion.test_refresh import (
    RELEASE_POINT,
    Pauses,
    external_id,
    highest_id,
    make_run,
    new_runs,
    opinion,
    section,
    store_sections,
    use_fake_embeddings,
)

TITLE = "901"  # the one title of these tests
SOURCE_NAME = "uscode.house.gov 119-138"  # the name of the runs the command records
TITLE_URL = "https://example.test/download/releasepoints/us/pl/119/138/xml_usc901@119-138.zip"


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the database is left as it was."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def command(session, monkeypatch) -> Pauses:
    """Point the command at the test's session, fake the embeddings and the release point.

    Returns the pauses the retries asked for. Each test fakes the title's download and its
    sections with serve_title.
    """

    @contextmanager
    def test_session() -> Iterator[Session]:
        yield session  # not closed here: the fixture rolls it back at the end

    pauses = Pauses()
    real_with_attempts = refresh.with_attempts

    def with_recorded_pauses(action, what, pause=None):
        # The command gives the steps no pause of its own, so the real retries get this one.
        return real_with_attempts(action, what, pauses)

    use_fake_embeddings(monkeypatch)
    monkeypatch.setattr(refresh, "SessionLocal", test_session)
    monkeypatch.setattr(refresh, "USCODE_TITLES", [int(TITLE)])
    monkeypatch.setattr(refresh, "with_attempts", with_recorded_pauses)
    monkeypatch.setattr(refresh, "discover_release_point", lambda base_url: RELEASE_POINT)
    return pauses


def serve_title(monkeypatch, numbers: list[int], download_error: OSError | None = None) -> None:
    """Make Title 901's source hold the test sections `numbers`, read after its download.

    With `download_error`, every download of the title raises it instead.
    """

    def download_title(title, release_point, base_url):
        if download_error is not None:
            raise download_error
        # No file is returned: the fake sections below stand in for its contents.

    def uscode_sections(titles, release_point, base_url, skipped, fetch_title):
        for title in titles:
            fetch_title(title)  # the download, through the refresh's retries
            for number in numbers:
                yield section(number, TITLE)

    monkeypatch.setattr(refresh, "download_title", download_title)
    monkeypatch.setattr(refresh, "uscode_sections", uscode_sections)


def title_rows(session: Session) -> list[tuple[str, int, str, int]]:
    """Every stored row of Title 901: (external id, chunk index, text, run id), in order."""
    query = (
        select(
            StatuteChunkRow.external_id,
            StatuteChunkRow.chunk_index,
            StatuteChunkRow.text,
            StatuteChunkRow.corpus_run_id,
        )
        .where(StatuteChunkRow.code_title == TITLE)
        .order_by(StatuteChunkRow.external_id, StatuteChunkRow.chunk_index)
    )
    return [tuple(row) for row in session.execute(query)]


# --- T-133: "a removed section's chunks deleted and counted" -------------------------------------


def test_db_a_removed_sections_chunks_are_deleted_and_counted(
    session, command, monkeypatch, capsys
):
    older = make_run(session, "uscode.house.gov 119-102not101")
    store_sections(session, older, [1], code_title=TITLE)
    store_sections(session, older, [2], code_title=TITLE, chunks=3)
    serve_title(monkeypatch, [2])  # section 1 has left; section 2 is now one chunk long
    before_id = highest_id(session)

    status = refresh.main(["--source", "uscode", "--titles", TITLE])

    [run] = new_runs(session, before_id)
    assert status == 0
    assert (run.source_name, run.status, run.error) == (SOURCE_NAME, "succeeded", None)
    assert (run.sections_added, run.sections_removed) == (0, 1)
    # Section 1's chunk and section 2's two tail chunks are gone; its first chunk is new.
    assert title_rows(session) == [
        (external_id(2, TITLE), 0, "(a) New text of section 2.", run.id),
    ]
    assert capsys.readouterr().out == (
        f"U.S. Code: run {run.id} succeeded, sections added 0, removed 1\n"
    )


# --- T-133: "an added section counted" -----------------------------------------------------------


def test_db_an_added_section_is_stored_and_counted(session, command, monkeypatch, capsys):
    older = make_run(session, "uscode.house.gov 119-102not101")
    store_sections(session, older, [1], code_title=TITLE)
    serve_title(monkeypatch, [1, 3])  # section 3 is new
    before_id = highest_id(session)

    status = refresh.main(["--source", "uscode", "--titles", TITLE])

    [run] = new_runs(session, before_id)
    assert status == 0
    assert run.status == "succeeded"
    assert (run.sections_added, run.sections_removed) == (1, 0)
    assert title_rows(session) == [
        (external_id(1, TITLE), 0, "(a) New text of section 1.", run.id),
        (external_id(3, TITLE), 0, "(a) New text of section 3.", run.id),
    ]
    assert capsys.readouterr().out == (
        f"U.S. Code: run {run.id} succeeded, sections added 1, removed 0\n"
    )


# --- T-133: "a failed step leaves the previous rows and its row reads failed" --------------------


def test_db_a_failed_step_leaves_the_previous_rows_and_its_row_reads_failed(
    session, command, monkeypatch, capsys
):
    older = make_run(session, "uscode.house.gov 119-102not101")  # so Title 901 is behind
    store_sections(session, older, [1], code_title=TITLE)
    store_sections(session, older, [2], code_title=TITLE, chunks=3)
    rows_before = title_rows(session)
    serve_title(
        monkeypatch, [1, 2], download_error=OSError(f"Could not fetch {TITLE_URL}: timed out")
    )
    new_opinion = opinion("ind", 7, date(2099, 3, 2))

    def iter_opinions(court_ids, skipped, limit, filed_after):
        # The next source: one new opinion from the Supreme Court, none from the other court.
        if court_ids == ["ind"]:
            yield new_opinion

    monkeypatch.setattr(refresh, "iter_opinions", iter_opinions)
    before_id = highest_id(session)

    status = refresh.main(["--source", "uscode", "case_law"])

    uscode_run, case_law_run = new_runs(session, before_id)
    assert status == 1
    # The U.S. Code step: one failed run, which says where and why it failed.
    assert (uscode_run.source_name, uscode_run.status) == (SOURCE_NAME, "failed")
    assert uscode_run.error == (
        f"refreshing the U.S. Code: OSError: Could not fetch {TITLE_URL}: timed out"
    )
    assert (uscode_run.records_added, uscode_run.sections_added) == (0, None)
    assert command.seconds == [refresh.RETRY_PAUSE_SECONDS] * 2  # three tries
    assert title_rows(session) == rows_before  # every old row, unchanged
    assert len(rows_before) == 4
    # The next step still ran.
    assert (case_law_run.source_name, case_law_run.status) == ("courtlistener", "succeeded")
    assert (case_law_run.sections_added, case_law_run.sections_removed) == (1, 0)
    assert capsys.readouterr().out == (
        f"U.S. Code: run {uscode_run.id} failed, sections added not counted, removed not counted"
        f" (refreshing the U.S. Code: OSError: Could not fetch {TITLE_URL}: timed out)\n"
        f"Case law: run {case_law_run.id} succeeded, sections added 1, removed 0\n"
    )
