"""T-133: the refresh cases of user story US-03-D, run through the command.

Part 1 holds three of them, part 2 the fifth, "the next date" (the next scheduled refresh that
the status pages show, app/services/refresh_schedule.py). Each test of a refresh calls
refresh.main, as `python -m app.ingestion.refresh` does, with every source
faked: the release point, the title downloads, CourtListener and the embedding model. The
command's session is the test's own, inside a transaction that is rolled back at the end, so
the database is left as it was. The retries are the real ones, with a pause that only records.

The U.S. Code title of these tests, 901, is a number no real title has, so a refresh here never
reads, counts or removes a real row. Stored sections hold "Old text of section N." and the
source's sections "(a) New text of section N.", so a row shows which of the two wrote it.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.ingestion import refresh
from app.main import app
from app.models import User
from app.models.statute_chunk import StatuteChunk as StatuteChunkRow
from app.schemas.statute_status import contract_timestamp
from app.services.refresh_schedule import next_scheduled_refresh
from tests.ingestion.test_refresh import (
    CURRENT_RELEASE,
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
    monkeypatch.setattr(refresh, "discover_release", lambda base_url: CURRENT_RELEASE)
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


# --- T-133: "the next date" ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "next_refresh"),
    [
        pytest.param(
            datetime(2026, 11, 16, 12, 0, tzinfo=UTC),
            datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            id="mid-month-gives-the-1st-of-the-next-month",
        ),
        pytest.param(
            datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
            datetime(2027, 1, 1, 8, 0, tzinfo=UTC),
            id="december-gives-january-of-the-next-year",
        ),
        pytest.param(
            datetime(2026, 12, 1, 7, 59, tzinfo=UTC),
            datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            id="the-1st-before-08-utc-gives-the-same-day",
        ),
        pytest.param(
            datetime(2026, 12, 1, 8, 1, tzinfo=UTC),
            datetime(2027, 1, 1, 8, 0, tzinfo=UTC),
            id="the-1st-after-08-utc-gives-the-next-month",
        ),
        pytest.param(
            datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            datetime(2027, 1, 1, 8, 0, tzinfo=UTC),
            id="the-1st-at-08-utc-exactly-gives-the-next-month",
        ),
        pytest.param(
            # 22:00 on November 30 at UTC-5 is 03:00 UTC on December 1: the same UTC day's run.
            datetime(2026, 11, 30, 22, 0, tzinfo=timezone(timedelta(hours=-5))),
            datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            id="a-clock-in-another-zone-is-read-in-utc",
        ),
    ],
)
def test_the_next_date_is_the_first_of_a_month_at_08_utc(now, next_refresh):
    assert next_scheduled_refresh(now) == next_refresh


@pytest.fixture
def admin_client(session) -> Iterator[TestClient]:
    """A client signed in as an admin, whose requests read through the test's session."""
    app.dependency_overrides[get_db] = lambda: session
    # Made in memory only, never saved: require_admin reads its role alone.
    app.dependency_overrides[get_current_user] = lambda: User(
        clerk_user_id="test-refresh-admin", role="admin"
    )
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_db_a_failed_run_after_a_succeeded_one_leaves_the_next_date_and_the_last_success(
    session, command, admin_client, monkeypatch
):
    older = make_run(session, "uscode.house.gov 119-102not101")  # so Title 901 is behind
    store_sections(session, older, [1], code_title=TITLE)
    serve_title(monkeypatch, [1])
    before_id = highest_id(session)
    assert refresh.main(["--source", "uscode", "--titles", TITLE]) == 0
    [succeeded] = new_runs(session, before_id)
    after_success = admin_client.get("/admin/statute-status").json()

    serve_title(monkeypatch, [1], download_error=OSError(f"Could not fetch {TITLE_URL}: timed out"))
    assert refresh.main(["--source", "uscode", "--titles", TITLE]) == 1
    after_failure = admin_client.get("/admin/statute-status").json()

    # The refresh that succeeded is the last success, and the failure after it changes nothing.
    assert after_success["last_succeeded_at"] == contract_timestamp(succeeded.finished_at)
    assert after_failure["last_succeeded_at"] == after_success["last_succeeded_at"]
    # The entry runs on its day whatever a run did: the first of the next month at 08:00 UTC.
    assert after_success["next_scheduled_at"] == contract_timestamp(
        next_scheduled_refresh(datetime.now(UTC))
    )
    assert after_failure["next_scheduled_at"] == after_success["next_scheduled_at"]
    assert after_failure["recent_runs"][0]["status"] == "failed"  # the failure was recorded
