"""Specification of GET /admin/statute-status: its guard, its counts and its response format.

The endpoint has three modules: the response models in app/schemas/statute_status.py, the
queries and their assembly in app/services/statute_status.py, and the guarded route in
app/routers/statute_status.py.

Tests named test_db_* need the Docker database running and migrated. Each one runs inside a
transaction that is rolled back at the end, and the endpoint reads through the same session, so
it sees the test's rows and the dev database is left as it was. They compare the response before
and after a change, so they pass on an empty database and on the full corpus alike. They must
not run while an ingestion writes to the same database: its commits would change the numbers
between two requests. The other tests need no database: where the endpoint would query, they
stand in for the queries. To run only those:
    uv run pytest tests/test_statute_status.py -k "not test_db_"
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user, get_verified_identity
from app.core.db import engine, get_db
from app.main import app
from app.models import CorpusRun, StatuteChunk, User
from app.schemas.statute_status import StatuteStatusResponse, contract_timestamp
from app.services import statute_status as service
from app.services.refresh_schedule import next_scheduled_refresh
from app.services.statute_status import RECENT_RUN_COUNT, SAMPLE_COUNT, statute_status

PATH = "/admin/statute-status"
# Every route that needs an admin, Khue's /auth/admin/users included. The OpenAPI document lists
# every route by its full path, while app.routes holds the routers as included, not flattened.
ADMIN_PATHS = sorted(path for path in app.openapi()["paths"] if "/admin" in path)
# The source name of the runs these tests record.
SOURCE_NAME = "tests/test_statute_status.py"
# Later than any real run, so the runs these tests record are always the newest.
FINISHED_AT = datetime(2100, 1, 1, tzinfo=UTC)
FINISHED_AT_WRITTEN = "2100-01-01T00:00:00Z"  # FINISHED_AT in the contract's format
# These tests never search by vector, so any vector of the right length will do.
NO_EMBEDDING = [0.0] * EMBEDDING_DIM
# The name of Title 4 of the U.S. Code, where the made-up sections of these tests go.
TITLE_NAME = "FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES"
# A fixed clock for the tests that pass `now`, and the next scheduled refresh it gives.
# A month already past, so the real clock can never give the same next date.
NOW = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
NEXT_REFRESH = datetime(2026, 4, 1, 8, 0, tzinfo=UTC)
# The response when law.statute_chunks holds no rows and no refresh has succeeded. A response of
# the API is counted from the clock, so tests compare it with empty_status_now() instead.
EMPTY_STATUS = {
    "section_count": 0,
    "chunk_count": 0,
    "last_run_at": None,
    "last_succeeded_at": None,
    "next_scheduled_at": "2026-04-01T08:00:00Z",  # NEXT_REFRESH in the contract's format
    "jurisdictions": [],
    "samples": [],
    "recent_runs": [],
    "disclaimer": "Research, not legal advice.",
}


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def admin_client(session: Session) -> Iterator[TestClient]:
    """A client signed in as an admin, whose requests read through `session`."""
    with signed_in_client("admin", lambda: session) as client:
        yield client


@contextmanager
def signed_in_client(
    role: str, get_db_override: Callable[[], Session | None]
) -> Iterator[TestClient]:
    """A client whose requests come from a signed-in user with `role`.

    get_db_override replaces get_db: lambda: session to read a test's session, lambda: None
    where the queries are stood in for, or forbid_db. No token is checked and no user row is
    read, because get_current_user is replaced; require_admin itself runs as in production.
    """
    app.dependency_overrides[get_db] = get_db_override
    app.dependency_overrides[get_current_user] = lambda: user(role)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def user(role: str) -> User:
    """A user with `role` who has accepted the terms, made in memory only: it is never saved."""
    return User(clerk_user_id="test-status-user", email="status-user@example.com", role=role)


def forbid_db() -> None:
    """A stand-in for get_db that fails the test if a request asks for a database session."""
    pytest.fail("This request must not open a database session")


def add_run(
    session: Session,
    sections: int,
    chunks_each: int,
    source_name: str = SOURCE_NAME,
    finished_at: datetime = FINISHED_AT,
) -> CorpusRun:
    """Store a succeeded run that wrote `sections` new sections of `chunks_each` chunks each.

    With no sections it is a run that wrote no chunks. The rows are shaped like the ones
    chunk_row in app/ingestion/statutes/ingest.py builds; the columns left out keep their
    defaults.
    """
    run = CorpusRun(
        corpus_type="statute",
        source_name=source_name,
        status="succeeded",
        records_added=sections * chunks_each,
        finished_at=finished_at,
    )
    session.add(run)
    session.flush()  # gives the run its id
    # 9100, 9101, ...: made-up section numbers, since Title 4 has no such section.
    for number in range(9100, 9100 + sections):
        for chunk_index in range(chunks_each):
            session.add(
                StatuteChunk(
                    jurisdiction="US-FED",
                    external_id=f"/us/usc/t4/s{number}",
                    citation=f"4 U.S.C. § {number}",
                    title=f"Synthetic section {number} for the status tests",
                    chunk_index=chunk_index,
                    text=f"Chunk {chunk_index} of synthetic section {number}.",
                    embedding=NO_EMBEDDING,
                    source_url=f"https://example.test/us/usc/t4/s{number}",
                    corpus_run_id=run.id,
                    code_title="4",
                    title_name=TITLE_NAME,
                    section=str(number),
                )
            )
    session.flush()
    return run


def jurisdiction(status: dict, name: str) -> dict:
    """The entry of jurisdiction `name` in a response, or an empty one if the response has none."""
    for entry in status["jurisdictions"]:
        if entry["jurisdiction"] == name:
            return entry
    return {"jurisdiction": name, "section_count": 0, "chunk_count": 0, "sources": []}


def source_names(status: dict, name: str) -> list[str]:
    """The names of the sources of jurisdiction `name` in a response."""
    return [source["source_name"] for source in jurisdiction(status, name)["sources"]]


def empty_status_now() -> dict:
    """EMPTY_STATUS with the next scheduled refresh counted from the clock, as the API counts it."""
    next_refresh = next_scheduled_refresh(datetime.now(UTC))
    return {**EMPTY_STATUS, "next_scheduled_at": contract_timestamp(next_refresh)}


def add_refresh_run(
    session: Session, finished_at: datetime, status: str = "succeeded", counted: bool = True
) -> CorpusRun:
    """Store a statute run that wrote no chunks. `counted`: it counted its sections, as a run of
    the refresh command does; an ingestion command's run leaves the counts empty."""
    run = CorpusRun(
        corpus_type="statute",
        source_name=SOURCE_NAME,
        status=status,
        records_added=0,
        finished_at=finished_at,
        sections_added=0 if counted else None,
        sections_removed=0 if counted else None,
    )
    session.add(run)
    session.flush()
    return run


def no_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the service's five queries find no rows, as on an empty database."""
    monkeypatch.setattr(service, "jurisdiction_rows", lambda db: [])
    monkeypatch.setattr(service, "source_rows", lambda db: [])
    monkeypatch.setattr(service, "sample_rows", lambda db: [])
    monkeypatch.setattr(service, "recent_runs", lambda db: [])
    monkeypatch.setattr(service, "last_successful_refresh", lambda db, corpus_type: None)


# --- Access: no database needed ------------------------------------------------------------------


def test_the_status_route_is_guarded_under_admin():
    # So the two access tests below check it.
    assert PATH in ADMIN_PATHS


@pytest.mark.parametrize("path", ADMIN_PATHS)
def test_admin_routes_need_a_signed_in_user_before_any_database_session(path):
    app.dependency_overrides[get_db] = forbid_db
    try:
        with TestClient(app) as client:
            if path == "/admin/problem-reports/{report_id}":
                response = client.patch(
                    "/admin/problem-reports/test-report",
                    json={"status": "resolved"},
                )
            else:
                response = client.get(path)
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


@pytest.mark.parametrize("path", ADMIN_PATHS)
def test_admin_routes_refuse_a_signed_in_user_who_is_not_an_admin(path):
    # In production get_current_user reads app.users before require_admin decides, so forbid_db
    # only proves that the route itself never asks for a session.
    with signed_in_client("user", forbid_db) as client:
        if path == "/admin/problem-reports/{report_id}":
            response = client.patch(
                "/admin/problem-reports/test-report",
                json={"status": "resolved"},
            )
        else:
            response = client.get(path)

    assert response.status_code == 403
    error = response.json()["error"]
    assert error["retryable"] is False
    assert error["details"] == []


# --- Database tests ------------------------------------------------------------------------------
# These need the Docker database running and migrated (docker compose up -d, then
# uv run alembic upgrade head). Their names start with test_db_ so that -k can leave them out.


def test_db_counts_sources_and_samples_match_the_rows_in_the_table(admin_client, session):
    before = admin_client.get(PATH).json()

    run = add_run(session, sections=3, chunks_each=2)

    after = admin_client.get(PATH).json()
    assert after.keys() == EMPTY_STATUS.keys()
    assert after["section_count"] == before["section_count"] + 3
    assert after["chunk_count"] == before["chunk_count"] + 6
    federal_before = jurisdiction(before, "US-FED")
    federal_after = jurisdiction(after, "US-FED")
    assert federal_after["section_count"] == federal_before["section_count"] + 3
    assert federal_after["chunk_count"] == federal_before["chunk_count"] + 6
    assert jurisdiction(after, "US-IN") == jurisdiction(before, "US-IN")
    # Two different queries count the chunks: per jurisdiction, and per source. They must agree.
    for entry in after["jurisdictions"]:
        assert entry["chunk_count"] == sum(source["chunk_count"] for source in entry["sources"])
    new_source = {"source_name": SOURCE_NAME, "chunk_count": 6, "last_run_at": FINISHED_AT_WRITTEN}
    assert new_source not in federal_before["sources"]
    assert new_source in federal_after["sources"]
    assert after["last_run_at"] == FINISHED_AT_WRITTEN
    # The newest samples are the first chunks of the new sections, highest id first.
    first_chunk_ids = session.scalars(
        select(StatuteChunk.id)
        .where(StatuteChunk.corpus_run_id == run.id, StatuteChunk.chunk_index == 0)
        .order_by(StatuteChunk.id.desc())
    ).all()
    for sample, chunk_id, number in zip(
        after["samples"][:3], first_chunk_ids, [9102, 9101, 9100], strict=True
    ):
        assert sample == {
            "source_id": str(chunk_id),
            "jurisdiction": "US-FED",
            "citation": f"4 U.S.C. § {number}",
            "title": f"Synthetic section {number} for the status tests",
        }
    assert len(after["samples"]) == min(SAMPLE_COUNT, len(before["samples"]) + 3)


def test_db_a_run_that_wrote_no_chunks_changes_nothing_but_the_list_of_runs(admin_client, session):
    before = admin_client.get(PATH).json()

    run = add_run(session, sections=0, chunks_each=0)

    after = admin_client.get(PATH).json()
    # The counts, sources and samples come from stored rows; the runs table lists every run.
    assert {key: value for key, value in after.items() if key != "recent_runs"} == {
        key: value for key, value in before.items() if key != "recent_runs"
    }
    assert after["recent_runs"][0]["run_id"] == run.id


def test_db_a_run_that_rewrites_sections_takes_over_their_rows_and_their_source(
    admin_client, session
):
    first = add_run(session, sections=2, chunks_each=1, source_name=f"{SOURCE_NAME} first")
    # A later run with no rows of its own yet; the update below gives it the first run's rows.
    second = add_run(
        session,
        sections=0,
        chunks_each=0,
        source_name=f"{SOURCE_NAME} second",
        finished_at=FINISHED_AT + timedelta(days=1),
    )
    before = admin_client.get(PATH).json()

    # What the upsert does when a later run rewrites the same sections.
    session.execute(
        update(StatuteChunk)
        .where(StatuteChunk.corpus_run_id == first.id)
        .values(corpus_run_id=second.id)
    )

    after = admin_client.get(PATH).json()
    assert f"{SOURCE_NAME} first" in source_names(before, "US-FED")
    assert f"{SOURCE_NAME} first" not in source_names(after, "US-FED")
    assert f"{SOURCE_NAME} second" in source_names(after, "US-FED")
    assert after["section_count"] == before["section_count"]
    assert after["chunk_count"] == before["chunk_count"]
    assert after["last_run_at"] == "2100-01-02T00:00:00Z"


def test_db_recent_runs_list_the_newest_statute_runs_with_counts_label_and_error(
    admin_client, session
):
    refresh = add_run(session, sections=1, chunks_each=1, source_name="uscode.house.gov 119-138")
    refresh.sections_added, refresh.sections_removed = 1, 0
    refresh.current_through = "release point 119-138 (November 3, 2026)"
    failed = CorpusRun(
        corpus_type="statute",
        source_name="iga.in.gov 2026",
        status="failed",
        records_added=0,
        finished_at=FINISHED_AT,
        error="downloading the Indiana Code: OSError: timed out",
    )
    case_law = CorpusRun(
        corpus_type="case_law", source_name="courtlistener", status="succeeded", records_added=0
    )
    session.add_all([failed, case_law])
    session.flush()

    runs = admin_client.get(PATH).json()["recent_runs"]

    # Newest first: the failed run started last (same started_at, larger id). No case-law run.
    assert runs[:2] == [
        {
            "run_id": failed.id,
            "source_name": "iga.in.gov 2026",
            "status": "failed",
            "started_at": contract_timestamp(failed.started_at),
            "finished_at": FINISHED_AT_WRITTEN,
            "sections_added": None,
            "sections_removed": None,
            "current_through": None,
            "error": "downloading the Indiana Code: OSError: timed out",
        },
        {
            "run_id": refresh.id,
            "source_name": "uscode.house.gov 119-138",
            "status": "succeeded",
            "started_at": contract_timestamp(refresh.started_at),
            "finished_at": FINISHED_AT_WRITTEN,
            "sections_added": 1,
            "sections_removed": 0,
            "current_through": "release point 119-138 (November 3, 2026)",
            "error": None,
        },
    ]
    assert case_law.id not in [run["run_id"] for run in runs]
    assert len(runs) <= RECENT_RUN_COUNT


def test_db_the_status_carries_the_last_successful_and_the_next_scheduled_refresh(
    admin_client, session
):
    add_refresh_run(session, finished_at=FINISHED_AT)

    body = admin_client.get(PATH).json()

    assert body["last_succeeded_at"] == FINISHED_AT_WRITTEN
    assert body["next_scheduled_at"] == empty_status_now()["next_scheduled_at"]
    # With the clock fixed, the next date is the first of the next month at 08:00 UTC.
    assert statute_status(session, now=NOW).next_scheduled_at == NEXT_REFRESH


def test_db_an_ingestion_run_and_a_newer_failed_run_leave_the_last_success_as_it_was(
    admin_client, session
):
    add_refresh_run(session, finished_at=FINISHED_AT)

    # Newer than the refresh: an ingestion command's run, which counts no sections, and a
    # refresh that failed.
    add_refresh_run(session, finished_at=FINISHED_AT + timedelta(days=1), counted=False)
    add_refresh_run(session, finished_at=FINISHED_AT + timedelta(days=2), status="failed")

    assert admin_client.get(PATH).json()["last_succeeded_at"] == FINISHED_AT_WRITTEN


def test_db_a_case_law_refresh_is_not_the_statutes_last_success(admin_client, session):
    before = admin_client.get(PATH).json()["last_succeeded_at"]
    case_law = add_refresh_run(session, finished_at=FINISHED_AT)
    case_law.corpus_type = "case_law"
    session.flush()

    assert admin_client.get(PATH).json()["last_succeeded_at"] == before


def test_db_the_real_guard_chain_admits_an_admin_and_refuses_everyone_else(session, monkeypatch):
    no_rows(monkeypatch)

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_verified_identity] = lambda: {
        "sub": "test-status-chain",
        "email": "status-chain@example.com",
    }
    try:
        with TestClient(app) as client:
            no_user_row = client.get(PATH)
            assert no_user_row.status_code == 403
            assert no_user_row.json()["error"]["code"] == "terms_acceptance_required"

            # Accepting the terms creates the user's row, with the role "user".
            version = client.get("/terms/current").json()["version"]
            accepted = client.post("/terms/accept", json={"version": version, "accepted": True})
            assert accepted.status_code == 200
            assert client.get(PATH).status_code == 403

            session.execute(
                update(User).where(User.clerk_user_id == "test-status-chain").values(role="admin")
            )
            session.flush()
            admitted = client.get(PATH)
            assert admitted.status_code == 200
            assert admitted.json() == empty_status_now()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_verified_identity, None)


# --- The response, with the queries stood in for: no database needed -----------------------------


def test_empty_corpus_gives_zero_counts_no_run_and_no_samples(monkeypatch):
    no_rows(monkeypatch)

    with signed_in_client("admin", lambda: None) as client:
        response = client.get(PATH)

    assert response.status_code == 200
    assert response.json() == empty_status_now()


def test_sources_are_grouped_by_jurisdiction_and_the_last_run_is_the_latest_finish(monkeypatch):
    # A query's rows read like objects with the columns as attributes.
    jurisdictions = [
        SimpleNamespace(jurisdiction="US-FED", section_count=2, chunk_count=3),
        SimpleNamespace(jurisdiction="US-IN", section_count=1, chunk_count=4),
    ]
    sources = [
        SimpleNamespace(
            jurisdiction="US-FED",
            source_name="a",
            chunk_count=3,
            last_run_at=datetime(2026, 10, 1, tzinfo=UTC),
        ),
        SimpleNamespace(jurisdiction="US-IN", source_name="b", chunk_count=1, last_run_at=None),
        SimpleNamespace(
            jurisdiction="US-IN",
            source_name="c",
            chunk_count=3,
            last_run_at=datetime(2026, 10, 2, tzinfo=UTC),
        ),
    ]
    monkeypatch.setattr(service, "jurisdiction_rows", lambda db: jurisdictions)
    monkeypatch.setattr(service, "source_rows", lambda db: sources)
    monkeypatch.setattr(service, "sample_rows", lambda db: [])
    monkeypatch.setattr(service, "recent_runs", lambda db: [])
    monkeypatch.setattr(service, "last_successful_refresh", lambda db, corpus_type: None)

    status = statute_status(db=None).model_dump(mode="json")

    assert (status["section_count"], status["chunk_count"]) == (3, 7)
    assert status["last_run_at"] == "2026-10-02T00:00:00Z"
    assert [
        (entry["jurisdiction"], [source["source_name"] for source in entry["sources"]])
        for entry in status["jurisdictions"]
    ] == [("US-FED", ["a"]), ("US-IN", ["b", "c"])]
    assert jurisdiction(status, "US-IN")["sources"][0]["last_run_at"] is None


def test_a_clock_without_a_time_zone_is_refused(monkeypatch):
    no_rows(monkeypatch)

    with pytest.raises(ValueError, match="now must carry a time zone"):
        statute_status(db=None, now=datetime(2026, 11, 16, 12, 0))  # noqa: DTZ001 (on purpose)


def test_the_next_scheduled_refresh_is_counted_from_the_given_clock(monkeypatch):
    no_rows(monkeypatch)

    status = statute_status(db=None, now=NOW).model_dump(mode="json")

    assert status == EMPTY_STATUS


# --- Timestamps ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "written"),
    [
        pytest.param(
            datetime(2026, 10, 3, 3, 25, 1, 654321, tzinfo=UTC), "2026-10-03T03:25:01Z", id="utc"
        ),
        pytest.param(
            datetime(2026, 10, 2, 23, 25, 1, tzinfo=timezone(timedelta(hours=-4))),
            "2026-10-03T03:25:01Z",
            id="another-zone",
        ),
        pytest.param(None, None, id="unknown"),
    ],
)
def test_last_run_at_is_written_in_the_contracts_format(value, written):
    status = StatuteStatusResponse(**{**EMPTY_STATUS, "last_run_at": value})

    assert status.model_dump(mode="json")["last_run_at"] == written


def test_a_time_without_a_zone_is_refused():
    with pytest.raises(ValidationError):
        StatuteStatusResponse(**{**EMPTY_STATUS, "last_run_at": "2026-10-03T03:25:01"})
