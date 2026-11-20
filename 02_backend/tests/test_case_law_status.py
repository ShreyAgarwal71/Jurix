# Tests for GET /admin/case-law-status (US-01-D, T-21): its counts, its last-run rule, its
# samples, and the response format. The 401/403 guard isn't repeated here: Noah's
# tests/test_statute_status.py already checks it for every /admin route, this one included.
#
# Tests named test_db_* need the Docker database running and migrated. Each one runs inside a
# transaction that's rolled back at the end, and the endpoint reads through the same session, so
# it sees the test's rows and the dev database is left exactly as it was. They compare the
# response before and after adding rows, so they pass on an empty database and a full one.
# They mustn't run while an ingestion is writing: its commits would change the numbers.
# To run only the tests that don't need the database:
#     uv run pytest tests/test_case_law_status.py -k "not test_db_"

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import CaseLawChunk, CorpusRun, User
from app.schemas.case_law_status import CaseLawStatusResponse
from app.schemas.statute_status import contract_timestamp
from app.services import case_law_status as service
from app.services.case_law_status import SAMPLE_COUNT
from app.services.refresh_schedule import next_scheduled_refresh

PATH = "/admin/case-law-status"
# Later than any real run or decision, so the rows these tests add are always the newest.
FUTURE = datetime(2100, 1, 1, tzinfo=UTC)
FUTURE_WRITTEN = "2100-01-01T00:00:00Z"  # FUTURE in the contract's format
FUTURE_DATE = date(2100, 1, 1)
# The source name of the runs these tests record.
SOURCE_NAME = "tests/test_case_law_status.py"
# Status never searches by vector, so any vector of the right length will do.
# Never reuse these rows for search tests: cosine distance against a zero vector is NaN.
NO_EMBEDDING = [0.0] * EMBEDDING_DIM
# A fixed clock for the tests that pass `now`, and the next scheduled refresh it gives.
# A month already past, so the real clock can never give the same next date.
NOW = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
NEXT_REFRESH = datetime(2026, 4, 1, 8, 0, tzinfo=UTC)


# ---- Fixtures ----------------------------------------------------------------------------


# A database session inside a transaction that's rolled back after the test.
@pytest.fixture
def session() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


# A client signed in as an admin, whose requests read through `session`.
# get_current_user is replaced, so no token or user row is needed; require_admin still runs.
@pytest.fixture
def admin_client(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: User(
        clerk_user_id="test-case-law-admin", email="case-law-admin@example.com", role="admin"
    )
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


# ---- Helpers -----------------------------------------------------------------------------


# Stores a succeeded case-law run and returns it.
# Input: session, finished_at (when the run ended)
# Output: the CorpusRun row, flushed so it has an id
def add_run(session: Session, finished_at: datetime = FUTURE) -> CorpusRun:
    run = CorpusRun(
        corpus_type="case_law",
        source_name=SOURCE_NAME,
        status="succeeded",
        records_added=0,
        finished_at=finished_at,
    )
    session.add(run)
    session.flush()
    return run


# Stores one made-up opinion as `chunks` rows written by `run`, shaped like the rows
# ingest.chunk_row builds. Columns left out keep their defaults.
# Input: session, run, chunks (how many rows), court, court_name, decision_date
# Output: the opinion's external_id (unique, so tests never collide with real rows)
def add_opinion(
    session: Session,
    run: CorpusRun,
    chunks: int = 1,
    court: str = "ind",
    court_name: str = "Indiana Supreme Court",
    decision_date: date = FUTURE_DATE,
) -> str:
    external_id = f"test-{uuid.uuid4()}"
    for chunk_index in range(chunks):
        session.add(
            CaseLawChunk(
                jurisdiction="US-IN",
                external_id=external_id,
                citation=f"Test v. Case, No. {external_id} (Ind. 2100)",
                title="Test v. Case",
                chunk_index=chunk_index,
                text=f"Paragraph {chunk_index} of a made-up opinion.",
                embedding=NO_EMBEDDING,
                source_url=f"https://www.courtlistener.com/opinion/{external_id}/",
                corpus_run_id=run.id,
                court=court,
                court_name=court_name,
                decision_date=decision_date,
            )
        )
    session.flush()
    return external_id


# The response for an admin, as a dict.
def get_status(client: TestClient) -> dict:
    response = client.get(PATH)
    assert response.status_code == 200
    return response.json()


# The entry for one court in a response, or None if that court has no rows.
def court_entry(status: dict, court: str) -> dict | None:
    for jurisdiction in status["jurisdictions"]:
        for entry in jurisdiction["courts"]:
            if entry["court"] == court:
                return entry
    return None


# ---- Endpoint ----------------------------------------------------------------------------


def test_db_admin_gets_the_status_with_both_notices(admin_client):
    body = get_status(admin_client)

    assert body["disclaimer"] == "Research, not legal advice."
    assert body["case_treatment_notice"] == (
        "Jurix does not verify whether a cited case has been overruled or superseded."
    )


# ---- Counts ------------------------------------------------------------------------------


def test_db_counts_go_up_by_exactly_what_is_stored(admin_client, session):
    before = get_status(admin_client)
    court_before = court_entry(before, "ind") or {"opinion_count": 0, "chunk_count": 0}

    add_opinion(session, add_run(session), chunks=3)

    after = get_status(admin_client)
    court_after = court_entry(after, "ind")
    assert after["opinion_count"] == before["opinion_count"] + 1
    assert after["chunk_count"] == before["chunk_count"] + 3
    assert court_after["opinion_count"] == court_before["opinion_count"] + 1
    assert court_after["chunk_count"] == court_before["chunk_count"] + 3


# The service adds the courts up instead of counting the table a second time; this checks
# that the sums really are the table's totals.
def test_db_totals_match_a_direct_count_of_the_table(admin_client, session):
    add_opinion(session, add_run(session), chunks=2)

    body = get_status(admin_client)

    opinions = session.scalar(select(func.count(distinct(CaseLawChunk.external_id))))
    chunks = session.scalar(select(func.count()).select_from(CaseLawChunk))
    assert body["opinion_count"] == opinions
    assert body["chunk_count"] == chunks


# ---- Last run ----------------------------------------------------------------------------


# A run can succeed and save nothing (say --filed-after a future date). It must not show up
# as the corpus's last refresh.
def test_db_a_run_that_saved_nothing_is_never_the_last_run(admin_client, session):
    before = get_status(admin_client)["last_run_at"]

    add_run(session)  # finished in 2100, but owns no rows

    assert get_status(admin_client)["last_run_at"] == before


def test_db_last_run_is_the_latest_run_that_still_owns_rows(admin_client, session):
    add_opinion(session, add_run(session))

    body = get_status(admin_client)

    assert body["last_run_at"] == FUTURE_WRITTEN  # also checks the contract's Z format
    assert court_entry(body, "ind")["last_run_at"] == FUTURE_WRITTEN


# ---- The last successful and the next scheduled refresh (T-132) ---------------------------


# A refresh run counts its opinions (sections_added); an ingestion run leaves the count empty.
def test_db_the_status_carries_the_last_successful_and_the_next_scheduled_refresh(
    admin_client, session
):
    refresh = add_run(session)
    refresh.sections_added, refresh.sections_removed = 0, 0
    session.flush()

    body = get_status(admin_client)

    assert body["last_succeeded_at"] == FUTURE_WRITTEN
    assert body["next_scheduled_at"] == contract_timestamp(
        next_scheduled_refresh(datetime.now(UTC))
    )
    assert service.case_law_status(session, now=NOW).next_scheduled_at == NEXT_REFRESH


def test_db_an_ingestion_run_and_a_newer_failed_run_leave_the_last_success_as_it_was(
    admin_client, session
):
    refresh = add_run(session)
    refresh.sections_added, refresh.sections_removed = 0, 0
    add_run(session, finished_at=FUTURE + timedelta(days=1))  # an ingestion run: no counts
    failed = add_run(session, finished_at=FUTURE + timedelta(days=2))
    failed.status, failed.sections_added, failed.sections_removed = "failed", 0, 0
    session.flush()

    assert get_status(admin_client)["last_succeeded_at"] == FUTURE_WRITTEN


# ---- Samples -----------------------------------------------------------------------------


def test_db_samples_are_the_newest_opinions_first_and_at_most_five(admin_client, session):
    external_id = add_opinion(session, add_run(session), chunks=2)  # decided in 2100

    samples = get_status(admin_client)["samples"]

    first_chunk_id = session.scalar(
        select(CaseLawChunk.id).where(
            CaseLawChunk.external_id == external_id, CaseLawChunk.chunk_index == 0
        )
    )
    assert len(samples) <= SAMPLE_COUNT
    assert samples[0]["source_id"] == str(first_chunk_id)
    assert samples[0]["decision_date"] == "2100-01-01"
    # one entry per opinion, never one per chunk
    assert [sample["source_id"] for sample in samples].count(str(first_chunk_id)) == 1


# ---- No database -------------------------------------------------------------------------


def test_empty_corpus_gives_zeros_and_empty_lists(monkeypatch):
    monkeypatch.setattr(service, "court_rows", lambda db: [])
    monkeypatch.setattr(service, "sample_rows", lambda db: [])
    monkeypatch.setattr(service, "recent_runs", lambda db: [])
    monkeypatch.setattr(service, "last_successful_refresh", lambda db, corpus_type: None)

    status = service.case_law_status(db=None, now=NOW)

    assert status.opinion_count == 0
    assert status.chunk_count == 0
    assert status.last_run_at is None
    assert status.last_succeeded_at is None
    assert status.next_scheduled_at == NEXT_REFRESH
    assert status.jurisdictions == []
    assert status.samples == []
    assert status.recent_runs == []


@pytest.mark.parametrize(
    "change",
    [
        {"unexpected": 1},  # a field the schema doesn't have
        {"last_run_at": datetime(2026, 1, 1)},  # noqa: DTZ001 (a time with no time zone, on purpose)
        {"next_scheduled_at": None},  # the next date is always known
    ],
)
def test_schema_rejects_bad_responses(change):
    valid = {
        "opinion_count": 0,
        "chunk_count": 0,
        "last_run_at": None,
        "last_succeeded_at": None,
        "next_scheduled_at": NEXT_REFRESH,
        "jurisdictions": [],
        "samples": [],
        "recent_runs": [],
    }

    with pytest.raises(ValidationError):
        CaseLawStatusResponse(**{**valid, **change})


# ---- Run history, test query and ingestion check (acceptance criteria 1, 2, 3, 5, 6) -------


def test_db_samples_link_to_their_opinion(admin_client, session):
    external_id = add_opinion(session, add_run(session))

    sample = get_status(admin_client)["samples"][0]

    assert sample["source_url"] == f"https://www.courtlistener.com/opinion/{external_id}/"


def test_db_a_new_run_is_listed_first_with_its_saved_and_skipped_counts(admin_client, session):
    run = add_run(session)
    run.records_added, run.records_skipped = 3, 2
    session.flush()

    newest = get_status(admin_client)["recent_runs"][0]

    assert newest["run_id"] == run.id
    assert newest["corpus_type"] == "case_law"
    assert (newest["records_added"], newest["records_skipped"]) == (3, 2)
    assert newest["finished_at"] == FUTURE_WRITTEN


# The fields T-131 added to each recent run.
FOUR_FIELDS = ("sections_added", "sections_removed", "current_through", "error")


def test_db_recent_runs_carry_their_counts_label_and_error(admin_client, session):
    refresh = add_run(session)
    refresh.sections_added, refresh.sections_removed = 4, 0
    refresh.current_through = "October 14, 2026, the newest opinion's date"
    failed = add_run(session)
    failed.status, failed.error = "failed", "adding new opinions: CourtListenerError: HTTP 401"
    session.flush()

    newest, before_it = get_status(admin_client)["recent_runs"][:2]

    assert (newest["run_id"], before_it["run_id"]) == (failed.id, refresh.id)
    assert {key: newest[key] for key in FOUR_FIELDS} == {
        "sections_added": None,
        "sections_removed": None,
        "current_through": None,
        "error": "adding new opinions: CourtListenerError: HTTP 401",
    }
    assert {key: before_it[key] for key in FOUR_FIELDS} == {
        "sections_added": 4,
        "sections_removed": 0,
        "current_through": "October 14, 2026, the newest opinion's date",
        "error": None,
    }


def test_db_a_rerun_of_stored_opinions_adds_a_run_but_not_an_opinion(admin_client, session):
    external_id = add_opinion(session, add_run(session), chunks=2)
    before = get_status(admin_client)

    rerun = add_run(session)  # what save_opinion's upsert does: same rows, moved to the new run
    session.execute(
        CaseLawChunk.__table__.update()
        .where(CaseLawChunk.external_id == external_id)
        .values(corpus_run_id=rerun.id)
    )
    after = get_status(admin_client)

    assert after["opinion_count"] == before["opinion_count"]
    assert after["chunk_count"] == before["chunk_count"]
    assert after["recent_runs"][0]["run_id"] == rerun.id


def test_db_the_test_query_finds_an_opinion_by_its_words(admin_client, session):
    run = add_run(session)
    external_id = add_opinion(session, run)
    session.execute(
        CaseLawChunk.__table__.update()
        .where(CaseLawChunk.external_id == external_id)
        .values(text="The quokka trespassed into the zygomorphic orchard of the appellant.")
    )

    response = admin_client.get(f"{PATH}/search", params={"q": "quokka zygomorphic orchard"})

    assert response.status_code == 200
    hits = response.json()["hits"]
    assert hits[0]["citation"] == f"Test v. Case, No. {external_id} (Ind. 2100)"
    assert hits[0]["words_matched"] == 3


def test_db_the_test_query_lists_each_opinion_once(admin_client, session):
    external_id = add_opinion(session, add_run(session), chunks=3)
    session.execute(
        CaseLawChunk.__table__.update()
        .where(CaseLawChunk.external_id == external_id)
        .values(text="A quokka appeal about a zygomorphic orchard.")
    )

    hits = admin_client.get(f"{PATH}/search", params={"q": "quokka zygomorphic"}).json()["hits"]

    citations = [hit["citation"] for hit in hits]
    assert citations.count(f"Test v. Case, No. {external_id} (Ind. 2100)") == 1


def test_db_a_query_without_searchable_words_finds_nothing(admin_client):
    response = admin_client.get(f"{PATH}/search", params={"q": "the and of"})

    assert response.status_code == 200
    assert response.json()["hits"] == []


def test_db_the_ingestion_check_routes_answer_for_an_admin(admin_client):
    samples = admin_client.get(f"{PATH}/check-samples").json()["samples"]
    one = admin_client.get(f"{PATH}/check", params={"sample_id": "no-date"}).json()
    every = admin_client.get(f"{PATH}/check-all").json()
    unknown = admin_client.get(f"{PATH}/check", params={"sample_id": "nope"})

    assert len(samples) == 6
    assert (one["status"], one["detail"]) == ("skipped", "missing decision date")
    assert (every["checked"], every["skipped"], every["would_save"]) == (6, 4, 2)
    assert unknown.status_code == 404


# Clients handle errors by their code (API contract), so an unknown sample needs its own.
def test_db_an_unknown_sample_has_its_own_code_and_message(admin_client):
    response = admin_client.get(f"{PATH}/check", params={"sample_id": "nope"})

    assert response.status_code == 404
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (
        "sample_not_found",
        "Sample opinion not found. Return to the case-law status page.",
    )
