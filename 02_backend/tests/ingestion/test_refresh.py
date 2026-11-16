"""Specification of the refresh command in app/ingestion/refresh.py (T-130).

Every source is a fake: no test uses the network, downloads a real file, or sleeps (the retries
get a `pause` that only records how long it was asked to wait). Embeddings are fake too, since
these tests are about which rows a refresh keeps, not about what the rows say.

Tests named test_db_* use the database. Each runs inside a transaction that is rolled back at
the end, as in test_ingest.py: the refresh's commits only release savepoints inside it. The lock
tests hold the advisory lock from a second connection and always give it back in a finally.
"""

import http.client
import io
import logging
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM
from app.core.db import engine
from app.ingestion import refresh
from app.ingestion.case_law import ingest as case_law_ingest
from app.ingestion.case_law.records import COURTS, Opinion
from app.ingestion.refresh import (
    REFRESH_LOCK_KEY,
    finish_statute_refresh,
    refresh_case_law,
    refresh_indiana,
    refresh_lock,
    refresh_statutes,
    refresh_uscode,
    titles_behind,
    with_attempts,
)
from app.ingestion.runs import MAX_ERROR_CHARS, describe_error
from app.ingestion.statutes import download
from app.ingestion.statutes import ingest as statute_ingest
from app.ingestion.statutes.indiana import MIN_ZIP_BYTES, download_code
from app.ingestion.statutes.ingest import UnknownTitleError
from app.ingestion.statutes.records import StatuteSection, Unit
from app.ingestion.statutes.uscode import (
    CurrentRelease,
    ReleasePoint,
    discover_release,
    discover_release_point,
    download_page_urls,
    find_release_point_in_page,
)
from app.models import CorpusRun
from app.models.case_law_chunk import CaseLawChunk as CaseLawChunkRow
from app.models.statute_chunk import StatuteChunk as StatuteChunkRow
from tests.ingestion.helpers import forbid_fetch, stub_fetch, zip_bytes
from tests.ingestion.test_ingest import fail_if_called

FIXTURES = Path(__file__).parent / "fixtures"
# Lines of https://uscode.house.gov/download.html as served on 2026-11-11.
DOWNLOAD_PAGE_FIXTURE = FIXTURES / "uscode_download_page_excerpt.html"
INDIANA_FIXTURE = FIXTURES / "indiana_title_sample.html"
REFRESH_LOGGER = "app.ingestion.refresh"
# .test never resolves, so even a request that got past a fake could not reach a server.
EXAMPLE_BASE_URL = "https://example.test/download/"
NEW_PAGE_URL = "https://example.test/download.html"
OLD_PAGE_URL = "https://example.test/download/download.shtml"
MAINTENANCE_PAGE = b"<html><body><h1>Under Maintenance</h1></body></html>"
RELEASE_POINT = ReleasePoint(congress="119", token="138")
# What the download page of 2026-11-11 says: the release point and the date it gives for it.
CURRENT_RELEASE = CurrentRelease(RELEASE_POINT, date(2026, 11, 3))
CURRENT_LABEL = "release point 119-138 (November 3, 2026)"  # the label of the refresh's runs
# A title no real code has, so the statute tests' scope holds only the rows they store.
TEST_TITLE = "T130"
VECTOR = [0.1] * EMBEDDING_DIM


# --- Helpers -------------------------------------------------------------------------------------


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the database is left as it was."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def use_fake_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make both ingestion commands embed with a constant vector instead of the model."""

    def embed(texts):
        return [VECTOR for _ in texts]

    monkeypatch.setattr(statute_ingest, "embed_passages", embed)
    monkeypatch.setattr(case_law_ingest, "embed_passages", embed)


@pytest.fixture
def fake_embeddings(monkeypatch):
    """Fake embeddings for one test; see use_fake_embeddings."""
    use_fake_embeddings(monkeypatch)


class Pauses:
    """A stand-in for time.sleep that records each pause instead of waiting."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)


def make_run(session: Session, source_name: str, status: str = "succeeded") -> CorpusRun:
    """A committed law.corpus_runs row, standing in for an earlier ingestion run."""
    run = CorpusRun(corpus_type="statute", source_name=source_name, status=status, records_added=0)
    session.add(run)
    session.commit()
    return run


def external_id(number: int, code_title: str = TEST_TITLE) -> str:
    """The external id of test section `number` of a title, e.g. "/test/tT130/s1"."""
    return f"/test/t{code_title}/s{number}"


def store_sections(
    session: Session, run: CorpusRun, numbers, code_title: str = TEST_TITLE, chunks: int = 1
) -> None:
    """Store `chunks` rows per section of `numbers` as written by `run`, with no embedding model."""
    for number in numbers:
        for chunk_index in range(chunks):
            session.add(
                StatuteChunkRow(
                    jurisdiction="US-FED",
                    external_id=external_id(number, code_title),
                    citation=f"{code_title} U.S.C. § {number}",
                    title="Stored before the refresh",
                    chunk_index=chunk_index,
                    text=f"Old text of section {number}.",
                    embedding=VECTOR,
                    source_url="https://example.test/old",
                    corpus_run_id=run.id,
                    code_title=code_title,
                    title_name="TEST TITLE",
                    section=str(number),
                )
            )
    session.commit()


def section(number: int, code_title: str = TEST_TITLE) -> StatuteSection:
    """Test section `number` of a title as a source yields it: one short unit, one chunk."""
    return StatuteSection(
        jurisdiction="US-FED",
        external_id=external_id(number, code_title),
        code_title=code_title,
        title_name="TEST TITLE",
        section=str(number),
        citation=f"{code_title} U.S.C. § {number}",
        heading="Section in the source",
        units=[Unit(label="(a)", text=f"(a) New text of section {number}.", lead_in="")],
        history="(Test.)",
        effective_date=None,
        source_url=f"https://example.test/s{number}",
    )


def stored_numbers(session: Session) -> list[int]:
    """The test sections stored in TEST_TITLE, by number."""
    ids = session.scalars(
        select(StatuteChunkRow.external_id).where(StatuteChunkRow.code_title == TEST_TITLE)
    ).all()
    return sorted(int(found.rsplit("s", 1)[1]) for found in ids)


def new_runs(session: Session, before_id: int) -> list[CorpusRun]:
    """The runs recorded after the run with id `before_id`."""
    query = select(CorpusRun).where(CorpusRun.id > before_id).order_by(CorpusRun.id)
    return list(session.scalars(query))


def highest_id(session: Session) -> int:
    return session.scalar(select(func.max(CorpusRun.id))) or 0


# --- The download page ---------------------------------------------------------------------------


def test_download_page_urls_put_the_new_address_before_the_old():
    assert download_page_urls(EXAMPLE_BASE_URL) == [NEW_PAGE_URL, OLD_PAGE_URL]
    assert download_page_urls("https://example.test/download") == [NEW_PAGE_URL, OLD_PAGE_URL]


def test_release_point_is_found_in_the_download_page_as_served_on_2026_11_11():
    page = DOWNLOAD_PAGE_FIXTURE.read_text(encoding="utf-8")

    assert find_release_point_in_page(page) == RELEASE_POINT


def test_release_point_and_its_date_come_from_one_fetch_of_the_page(monkeypatch):
    requested = stub_fetch(monkeypatch, DOWNLOAD_PAGE_FIXTURE.read_bytes())

    assert discover_release(EXAMPLE_BASE_URL) == CURRENT_RELEASE
    assert requested == [NEW_PAGE_URL]  # one request for both


def test_page_lookup_tries_the_new_address_then_the_old(monkeypatch):
    requested: list[str] = []

    def fetch(url, out):
        requested.append(url)
        if url == NEW_PAGE_URL:
            raise OSError(f"Could not fetch {url}: HTTP Error 404: Not Found")
        out.write(DOWNLOAD_PAGE_FIXTURE.read_bytes())

    monkeypatch.setattr(download, "fetch", fetch)

    assert discover_release_point(EXAMPLE_BASE_URL) == RELEASE_POINT
    assert requested == [NEW_PAGE_URL, OLD_PAGE_URL]


def test_page_lookup_names_both_addresses_and_their_reasons_when_both_fail(monkeypatch):
    def fetch(url, out):
        if url == NEW_PAGE_URL:
            raise OSError(f"Could not fetch {url}: HTTP Error 404: Not Found")
        out.write(MAINTENANCE_PAGE)

    monkeypatch.setattr(download, "fetch", fetch)

    with pytest.raises(ValueError) as error:
        discover_release_point(EXAMPLE_BASE_URL)

    message = str(error.value)
    assert f"{NEW_PAGE_URL}: Could not fetch {NEW_PAGE_URL}: HTTP Error 404" in message
    assert f"{OLD_PAGE_URL}: no xml_uscAll release point link found" in message


# --- Three attempts ------------------------------------------------------------------------------


def test_with_attempts_returns_on_the_third_try_after_two_pauses():
    outcomes = [OSError("timed out"), ValueError("not a zip"), "the zip"]
    pauses = Pauses()

    def action():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert with_attempts(action, "Downloading", pause=pauses) == "the zip"
    assert pauses.seconds == [refresh.RETRY_PAUSE_SECONDS] * 2


def test_with_attempts_raises_the_last_error_after_three_failures():
    tries: list[int] = []
    pauses = Pauses()

    def action():
        tries.append(1)
        raise OSError(f"failure {len(tries)}")

    with pytest.raises(OSError, match="failure 3"):
        with_attempts(action, "Downloading", pause=pauses)

    assert len(tries) == refresh.ATTEMPTS == 3
    assert len(pauses.seconds) == 2  # no pause after the last try


def test_with_attempts_does_not_retry_an_error_that_is_not_a_failed_download():
    pauses = Pauses()

    def action():
        raise RuntimeError("a bug, not the network")

    with pytest.raises(RuntimeError):
        with_attempts(action, "Downloading", pause=pauses)

    assert pauses.seconds == []


class CutShortResponse:
    """A response whose body breaks off, as http.client reports a connection lost mid-file."""

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self, size=-1):
        raise http.client.IncompleteRead(b"PK\x03", 1_000)


class WholeResponse:
    """A response that delivers its whole body."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self, size=-1):
        body, self.body = self.body, b""
        return body


def test_download_cut_short_is_retried(tmp_path, monkeypatch):
    responses = [CutShortResponse(), WholeResponse(b"the whole file")]
    monkeypatch.setattr(
        download.urllib.request, "urlopen", lambda request, timeout: responses.pop(0)
    )
    target = tmp_path / "title.zip"
    pauses = Pauses()

    with_attempts(
        lambda: download.download_file("https://example.test/t.zip", target), "Title", pauses
    )

    # IncompleteRead is not an OSError; fetch turns it into one so that it is retried.
    assert target.read_bytes() == b"the whole file"
    assert pauses.seconds == [refresh.RETRY_PAUSE_SECONDS]


def test_fetch_reports_a_download_cut_short_as_an_oserror_naming_the_url(monkeypatch):
    monkeypatch.setattr(
        download.urllib.request, "urlopen", lambda request, timeout: CutShortResponse()
    )

    with pytest.raises(OSError, match="Could not fetch https://example.test/t.zip"):
        download.fetch("https://example.test/t.zip", io.BytesIO())


# --- A fresh Indiana download --------------------------------------------------------------------


def code_zip(marker: bytes) -> bytes:
    """A zip as big as the Code must be, told apart from another by `marker`."""
    return zip_bytes({"code/32.html": marker, "padding.bin": bytes(MIN_ZIP_BYTES)})


def test_fresh_download_keeps_the_old_zip_when_the_new_file_is_not_the_code(tmp_path, monkeypatch):
    on_disk = tmp_path / "2026-Indiana-Code-html.zip"
    old_zip = code_zip(b"last month")
    on_disk.write_bytes(old_zip)
    stub_fetch(monkeypatch, b"<html><script>app shell</script></html>")

    with pytest.raises(ValueError, match="not the Indiana Code zip"):
        download_code(2026, data_dir=tmp_path, fresh=True)

    assert on_disk.read_bytes() == old_zip
    assert list(tmp_path.iterdir()) == [on_disk]  # no .new or .part file is left


def test_fresh_download_replaces_a_valid_zip_already_on_disk(tmp_path, monkeypatch):
    on_disk = tmp_path / "2026-Indiana-Code-html.zip"
    on_disk.write_bytes(code_zip(b"last month"))
    new_zip = code_zip(b"this month")
    requested = stub_fetch(monkeypatch, new_zip)

    assert download_code(2026, data_dir=tmp_path, fresh=True) == on_disk

    assert len(requested) == 1  # a valid copy on disk is not reused
    assert on_disk.read_bytes() == new_zip
    assert list(tmp_path.iterdir()) == [on_disk]


# --- Command line --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--source", "uscode", "indiana", "--titles", "1"], id="two-sources"),
        pytest.param(["--titles", "1"], id="every-source"),
        pytest.param(["--source", "case_law", "--titles", "1"], id="case-law"),
    ],
)
def test_titles_without_exactly_one_statute_source_is_a_usage_error(argv, monkeypatch, capsys):
    monkeypatch.setattr(refresh, "refresh_lock", fail_if_called("refresh_lock"))

    with pytest.raises(SystemExit) as error:
        refresh.main(argv)

    assert error.value.code == 2
    assert "argument --titles: needs exactly one statute source" in capsys.readouterr().err


def test_unknown_uscode_title_is_a_usage_error_before_the_lock_and_the_network(monkeypatch, capsys):
    monkeypatch.setattr(refresh, "refresh_lock", fail_if_called("refresh_lock"))
    forbid_fetch(monkeypatch)

    with pytest.raises(SystemExit) as error:
        refresh.main(["--source", "uscode", "--titles", "4", "53"])

    assert error.value.code == 2
    assert "not a title of the U.S. Code: '53'" in capsys.readouterr().err


def test_unknown_indiana_title_found_by_its_step_is_a_usage_error(monkeypatch, capsys):
    @contextmanager
    def lock_is_free():
        yield True

    @contextmanager
    def no_session():
        yield None

    def unknown_title(session, source, args):
        raise UnknownTitleError("argument --titles: not a title of the 2026 Indiana Code: '99'.")

    monkeypatch.setattr(refresh, "refresh_lock", lock_is_free)
    monkeypatch.setattr(refresh, "SessionLocal", no_session)
    monkeypatch.setattr(refresh, "run_step", unknown_title)

    with pytest.raises(SystemExit) as error:
        refresh.main(["--source", "indiana", "--titles", "99"])

    assert error.value.code == 2
    assert "not a title of the 2026 Indiana Code: '99'" in capsys.readouterr().err


def test_describe_error_names_the_class_and_is_cut_to_the_column_limit():
    assert describe_error(OSError("timed out")) == "OSError: timed out"
    assert describe_error(KeyboardInterrupt()) == "KeyboardInterrupt"
    assert len(describe_error(ValueError("x" * 2_000))) == MAX_ERROR_CHARS


# --- One refresh at a time -----------------------------------------------------------------------


def test_db_second_refresh_refuses_to_start_while_the_lock_is_held(monkeypatch, capsys):
    monkeypatch.setattr(refresh, "SessionLocal", fail_if_called("SessionLocal"))
    key = {"key": REFRESH_LOCK_KEY}
    with engine.connect() as other_refresh:
        assert other_refresh.scalar(text("SELECT pg_try_advisory_lock(:key)"), key)
        other_refresh.commit()
        try:
            status = refresh.main(["--source", "case_law"])
        finally:
            other_refresh.scalar(text("SELECT pg_advisory_unlock(:key)"), key)
            other_refresh.commit()

    assert status == 1
    assert "Another refresh is running" in capsys.readouterr().err


def test_db_refresh_lock_is_given_back_when_the_refresh_ends():
    key = {"key": REFRESH_LOCK_KEY}
    with refresh_lock() as held:
        assert held

    with engine.connect() as next_refresh:
        taken = next_refresh.scalar(text("SELECT pg_try_advisory_lock(:key)"), key)
        if taken:
            next_refresh.scalar(text("SELECT pg_advisory_unlock(:key)"), key)
        next_refresh.commit()
    assert taken


# --- Titles behind -------------------------------------------------------------------------------


def test_db_titles_behind_are_those_not_all_from_a_succeeded_run_of_the_release_point(
    session, monkeypatch
):
    # The test's own titles, which no real row has, so real U.S. Code rows cannot decide them.
    monkeypatch.setattr(refresh, "USCODE_TITLES", [901, 902, 903, 904, 905, 906])
    current = make_run(session, "uscode.house.gov 119-138")
    older = make_run(session, "uscode.house.gov 119-102not101")
    failed = make_run(session, "uscode.house.gov 119-138", status="failed")
    store_sections(session, current, [1], code_title="901")  # current: not behind
    store_sections(session, older, [1], code_title="902")  # an older release point
    store_sections(session, failed, [1], code_title="903")  # written by a failed run
    store_sections(session, current, [1], code_title="904")  # partly current,
    store_sections(session, older, [2], code_title="904")  # partly older
    # Title 905 has no rows at all.
    store_sections(session, current, [1], code_title="906")  # partly from the current run,
    store_sections(session, failed, [2], code_title="906")  # partly from one that failed

    behind = titles_behind(session, "uscode.house.gov 119-138")

    assert behind == [902, 903, 904, 905, 906]


# --- Counting and removing -----------------------------------------------------------------------


def test_db_limit_removes_nothing(session, fake_embeddings):
    old = make_run(session, "an earlier run")
    store_sections(session, old, [1, 2, 3])

    run = refresh_statutes(
        session,
        "uscode.house.gov test",
        "US-FED",
        [TEST_TITLE],
        iter([section(1), section(2)]),  # section 3 has left the source
        limit=1,
        skipped=Counter(),
    )

    assert run.status == "succeeded"
    assert stored_numbers(session) == [1, 2, 3]  # 2 was not read, 3 is gone: both stay
    assert (run.sections_added, run.sections_removed) == (0, 0)


def test_db_brake_leaves_every_row_and_fails_the_run_with_its_reason(session, fake_embeddings):
    old = make_run(session, "an earlier run")
    store_sections(session, old, range(1, 26))

    run = refresh_statutes(
        session,
        "uscode.house.gov test",
        "US-FED",
        [TEST_TITLE],
        iter([section(1), section(2)]),  # 23 of 25 have left: more than 20 and more than 5%
        limit=None,
        skipped=Counter(),
    )

    assert run.status == "failed"
    assert run.error == "removal refused: 23 of 25 stored sections are not in the source"
    assert stored_numbers(session) == list(range(1, 26))
    assert run.sections_removed == 0


@pytest.mark.parametrize(
    ("kept", "status", "removed", "error", "stored_after"),
    [
        pytest.param(5, "succeeded", 20, None, list(range(1, 6)), id="20-gone-removed"),
        pytest.param(
            4,
            "failed",
            0,
            "removal refused: 21 of 25 stored sections are not in the source",
            list(range(1, 26)),
            id="21-gone-refused",
        ),
    ],
)
def test_db_brake_allows_20_gone_sections_of_25_and_refuses_21(
    session, fake_embeddings, kept, status, removed, error, stored_after
):
    # 5% of 25 is 1.25, so MIN_REMOVED_ALLOWED (20) is the limit: 20 may go, 21 may not.
    old = make_run(session, "an earlier run")
    store_sections(session, old, range(1, 26))

    run = refresh_statutes(
        session,
        "uscode.house.gov test",
        "US-FED",
        [TEST_TITLE],
        iter([section(number) for number in range(1, kept + 1)]),
        limit=None,
        skipped=Counter(),
    )

    assert run.status == status
    assert run.error == error
    assert run.sections_removed == removed
    assert stored_numbers(session) == stored_after


def test_db_removal_takes_older_runs_rows_and_never_a_later_runs(session):
    older = make_run(session, "an earlier run")
    store_sections(session, older, [2])  # section 2 has left the source
    this_run = make_run(session, "uscode.house.gov test")
    store_sections(session, this_run, [1])  # rewritten by this run: section 1 is still law
    later = make_run(session, "an ingestion started after this run")
    store_sections(session, later, [9])

    finish_statute_refresh(
        session,
        this_run,
        "US-FED",
        [TEST_TITLE],
        before={external_id(1), external_id(2)},
        complete=True,
    )

    assert stored_numbers(session) == [1, 9]  # 2 is gone; the later run's 9 stays
    assert (this_run.sections_added, this_run.sections_removed) == (0, 1)
    assert this_run.status == "succeeded"


# --- Failed steps --------------------------------------------------------------------------------


def test_db_failure_inside_ingestion_is_recorded_on_its_own_run_with_its_stage(
    session, monkeypatch
):
    def title_download_fails(title, release_point, base_url):
        raise OSError(f"Could not fetch Title {title}: timed out")

    monkeypatch.setattr(refresh, "discover_release", lambda base_url: CURRENT_RELEASE)
    monkeypatch.setattr(refresh, "download_title", title_download_fails)
    before_id = highest_id(session)
    pauses = Pauses()

    run = refresh_uscode(session, ["4"], None, EXAMPLE_BASE_URL, pause=pauses)

    [recorded] = new_runs(session, before_id)  # the ingestion's own run, no second one
    assert recorded.id == run.id
    assert recorded.source_name == "uscode.house.gov 119-138"
    assert recorded.status == "failed"
    # Stored when the run began, so the rows a failed run wrote still say where they came from.
    assert recorded.current_through == CURRENT_LABEL
    assert recorded.error == (
        "refreshing the U.S. Code: OSError: Could not fetch Title 4: timed out"
    )
    assert len(pauses.seconds) == 2


def test_db_failure_before_ingestion_writes_a_failed_run_with_its_stage(session, monkeypatch):
    def lookup_fails(base_url):
        raise ValueError("No download page holds a release point link.")

    monkeypatch.setattr(refresh, "discover_release", lookup_fails)
    before_id = highest_id(session)
    pauses = Pauses()

    run = refresh_uscode(session, None, None, EXAMPLE_BASE_URL, pause=pauses)

    [recorded] = new_runs(session, before_id)
    assert recorded.id == run.id
    assert (recorded.corpus_type, recorded.source_name) == ("statute", "uscode.house.gov")
    assert recorded.status == "failed"
    assert recorded.error == (
        "finding the release point: ValueError: No download page holds a release point link."
    )
    assert (recorded.records_added, recorded.sections_added, recorded.sections_removed) == (
        0,
        None,
        None,
    )
    assert recorded.finished_at is not None
    assert recorded.current_through is None  # no release point, so nothing to be current through
    assert len(pauses.seconds) == 2


def test_db_no_title_behind_records_a_succeeded_run_that_wrote_nothing(session, monkeypatch):
    monkeypatch.setattr(refresh, "discover_release", lambda base_url: CURRENT_RELEASE)
    monkeypatch.setattr(refresh, "titles_behind", lambda session, source_name: [])
    monkeypatch.setattr(refresh, "download_title", fail_if_called("download_title"))

    run = refresh_uscode(session, None, None, EXAMPLE_BASE_URL, pause=Pauses())

    assert (run.status, run.records_added) == ("succeeded", 0)
    # Nothing added and nothing removed is known, so the status page shows 0 and 0 (T-132).
    assert (run.sections_added, run.sections_removed) == (0, 0)
    assert run.current_through == CURRENT_LABEL
    # The test session's commit releases a savepoint, so a rollback keeps what was committed and
    # discards what was only set: the counts read back must still be 0 and 0.
    session.rollback()
    assert (run.sections_added, run.sections_removed) == (0, 0)


# --- A run stopped by --limit (T-132) ------------------------------------------------------------

LIMITED_TITLE = 901  # a title no real code has, so real rows cannot decide it


def serve_three_sections(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every U.S. Code title hold sections 1 to 3 of LIMITED_TITLE, read without a download."""

    def uscode_sections(titles, release_point, base_url, skipped, fetch_title):
        for number in (1, 2, 3):
            yield section(number, str(LIMITED_TITLE))

    monkeypatch.setattr(refresh, "discover_release", lambda base_url: CURRENT_RELEASE)
    monkeypatch.setattr(refresh, "USCODE_TITLES", [LIMITED_TITLE])
    monkeypatch.setattr(refresh, "uscode_sections", uscode_sections)


def test_db_a_limited_run_leaves_its_title_behind_until_a_full_run(
    session, fake_embeddings, monkeypatch
):
    serve_three_sections(monkeypatch)  # the title has no rows yet, so it is behind

    limited_run = refresh_uscode(session, None, 1, EXAMPLE_BASE_URL, pause=Pauses())

    assert limited_run.status == "succeeded"
    assert limited_run.source_name == "uscode.house.gov 119-138 (limit 1)"
    assert limited_run.current_through == CURRENT_LABEL  # the label is the release point's
    # One of three sections was read, so the title is not current at this release point.
    assert titles_behind(session, "uscode.house.gov 119-138") == [LIMITED_TITLE]

    full_run = refresh_uscode(session, None, None, EXAMPLE_BASE_URL, pause=Pauses())

    assert full_run.status == "succeeded"
    assert full_run.source_name == "uscode.house.gov 119-138"
    assert titles_behind(session, "uscode.house.gov 119-138") == []


def test_db_a_limited_run_that_fails_inside_ingestion_leaves_one_failed_run(session, monkeypatch):
    def title_download_fails(title, release_point, base_url):
        raise OSError(f"Could not fetch Title {title}: timed out")

    monkeypatch.setattr(refresh, "discover_release", lambda base_url: CURRENT_RELEASE)
    monkeypatch.setattr(refresh, "download_title", title_download_fails)
    before_id = highest_id(session)

    refresh_uscode(session, ["4"], 1, EXAMPLE_BASE_URL, pause=Pauses())

    # record_failure finds the ingestion's run by its limited name and adds no second row.
    [recorded] = new_runs(session, before_id)
    assert recorded.source_name == "uscode.house.gov 119-138 (limit 1)"
    assert recorded.status == "failed"
    assert recorded.error == (
        "refreshing the U.S. Code: OSError: Could not fetch Title 4: timed out"
    )


def test_db_unknown_indiana_title_raises_and_records_no_run(session, tmp_path, monkeypatch):
    zip_path = tmp_path / "code.zip"
    zip_path.write_bytes(zip_bytes({"code/32.html": INDIANA_FIXTURE.read_bytes()}))
    monkeypatch.setattr(refresh, "download_code", lambda year, fresh: zip_path)
    before_id = highest_id(session)

    with pytest.raises(UnknownTitleError, match="'99'"):
        refresh_indiana(session, ["32", "99"], None, pause=Pauses())

    assert new_runs(session, before_id) == []


# --- Case law ------------------------------------------------------------------------------------


def opinion(court_id: str, number: int, decided: date) -> Opinion:
    """A short made-up opinion of one court."""
    return Opinion(
        external_id=f"t130-{court_id}-{number}",
        court=COURTS[court_id],
        case_name=f"Test Party {number} v. State",
        citation=f"Test Party {number} v. State, No. 26A-CR-{number} (Ind. 2099)",
        docket_number=f"26A-CR-{number}",
        decision_date=decided,
        source_url=f"https://example.test/opinion/{court_id}/{number}",
        paragraphs=[f"The judgment in case {number} is affirmed."],
    )


def store_opinion(session: Session, stored: Opinion) -> None:
    """Store one opinion as an earlier case-law run would have."""
    run = CorpusRun(
        corpus_type="case_law", source_name="courtlistener", status="succeeded", records_added=1
    )
    session.add(run)
    session.flush()
    session.add(
        CaseLawChunkRow(
            jurisdiction="US-IN",
            external_id=stored.external_id,
            citation=stored.citation,
            title=stored.case_name,
            chunk_index=0,
            text=stored.paragraphs[0],
            embedding=VECTOR,
            source_url=stored.source_url,
            corpus_run_id=run.id,
            court=stored.court.id,
            court_name=stored.court.name,
            docket_number=stored.docket_number,
            decision_date=stored.decision_date,
        )
    )
    session.commit()


def test_db_case_law_asks_each_court_after_its_own_newest_date_counts_new_ones_and_warns(
    session, fake_embeddings, monkeypatch, caplog
):
    # Dates far ahead, so that they are each court's newest whatever else is stored.
    ind_newest, app_newest = date(2099, 3, 1), date(2098, 6, 1)
    already_stored = opinion("ind", 1, ind_newest)
    store_opinion(session, already_stored)
    store_opinion(session, opinion("indctapp", 1, app_newest))
    served = {
        "ind": [already_stored, opinion("ind", 2, date(2099, 3, 2))],  # fewer than the limit
        "indctapp": [opinion("indctapp", n, date(2098, 6, 2)) for n in (2, 3, 4)],  # the limit
    }
    asked: list[tuple[list[str], int, date]] = []

    def fake_iter_opinions(court_ids, skipped, limit, filed_after):
        asked.append((list(court_ids), limit, filed_after))
        yield from served[court_ids[0]]

    monkeypatch.setattr(refresh, "iter_opinions", fake_iter_opinions)

    with caplog.at_level(logging.WARNING, logger=REFRESH_LOGGER):
        run = refresh_case_law(session, limit=3)

    assert asked == [(["ind"], 3, ind_newest), (["indctapp"], 3, app_newest)]
    assert run.status == "succeeded"
    assert run.records_added == 5  # every opinion served was saved, the stored one again
    assert (run.sections_added, run.sections_removed) == (4, 0)  # only the new ones count
    warnings = [record.getMessage() for record in caplog.records if record.name == REFRESH_LOGGER]
    assert len(warnings) == 1
    assert warnings[0].startswith("indctapp returned 3 cases, the limit")
