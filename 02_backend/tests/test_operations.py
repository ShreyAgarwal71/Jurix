"""Specification of model jobs (T-100): GET /operations/{job_id} (app/routers/operations.py),
the job service (app/services/jobs.py) and the startup check of app/main.py.

Tests named test_db_* need the Docker database running and migrated (app.operations). Each one
runs inside a transaction that is rolled back at the end, and the endpoint, run_job and the
startup check read and write through the same session, so they see the test's rows and the dev
database is left as it was. The other tests never touch the database. To run only those:
    uv run pytest tests/test_operations.py -k "not test_db_"
"""

from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import main
from app.ai.client import ModelRateLimitedError, ModelTimeoutError, ModelUnavailableError
from app.ai.pacing import PACER
from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.core.errors import ERROR_MESSAGES
from app.main import app
from app.models.operation import Operation
from app.services import jobs
from app.services.jobs import (
    JobFailure,
    envelope,
    fail_interrupted_jobs,
    mark_completed,
    mark_failed,
    mark_progress,
    mark_running,
    run_job,
    start_job,
)

# The research user every request comes from, unless a test says otherwise.
OWNER = "test-job-owner"
DOCUMENT_RESULT = {"kind": "document", "document_id": "doc-1"}


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """A client signed in as OWNER whose requests read and write through `session`."""

    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


@pytest.fixture
def job_session(session: Session, monkeypatch: pytest.MonkeyPatch) -> Session:
    """`session`, which run_job then uses instead of opening a session of its own."""
    monkeypatch.setattr(jobs, "SessionLocal", lambda: nullcontext(session))
    return session


def owned_jobs(session: Session) -> list[Operation]:
    """OWNER's rows of app.operations, as the test's session sees them."""
    return list(session.scalars(select(Operation).where(Operation.user_id == OWNER)))


def fail(session: Session, job: Operation) -> None:
    """Mark the job failed as a model outage would."""
    mark_failed(session, job, "model_unavailable", retryable=True)


# --- GET /operations/{job_id} --------------------------------------------------------------------


def test_db_the_owner_reads_every_field_of_a_queued_job(client, session):
    job = start_job(
        session, OWNER, "explain_document", "doc-1", total=12, unit="clauses", completed=3
    )

    response = client.get(f"/operations/{job.id}")

    assert response.status_code == 200
    body = response.json()
    # Exactly the contract's fields, in its order.
    assert list(body) == [
        "job_id",
        "operation",
        "resource_id",
        "status",
        "wait_seconds",
        "progress",
        "result",
        "error",
        "created_at",
        "updated_at",
        "disclaimer",
    ]
    assert body["job_id"] == job.id
    assert body["operation"] == "explain_document"
    assert body["resource_id"] == "doc-1"
    assert body["status"] == "queued"
    assert body["wait_seconds"] == 0  # the shared pacer is idle (tests/conftest.py)
    assert body["progress"] == {"completed": 3, "total": 12, "unit": "clauses"}
    assert body["result"] is None
    assert body["error"] is None
    assert body["disclaimer"] == "Research, not legal advice."
    for field in ("created_at", "updated_at"):
        assert body[field].endswith("Z")  # RFC 3339 in UTC
        assert datetime.fromisoformat(body[field]) == getattr(job, field)


def test_db_a_job_without_a_count_has_null_progress(client, session):
    job = start_job(session, OWNER, "generate_answer", "ret-1")

    body = client.get(f"/operations/{job.id}").json()

    assert body["operation"] == "generate_answer"
    assert body["progress"] is None


def test_db_a_completed_job_shows_its_result_and_no_wait(client, session):
    job = start_job(session, OWNER, "explain_document", "doc-1", total=2, unit="clauses")
    mark_running(session, job)
    mark_progress(session, job, 2)
    mark_completed(session, job, DOCUMENT_RESULT)
    PACER.hold(30)  # the shared pace is busy, but this job no longer waits for it

    body = client.get(f"/operations/{job.id}").json()

    assert body["status"] == "completed"
    assert body["wait_seconds"] == 0
    assert body["progress"] == {"completed": 2, "total": 2, "unit": "clauses"}
    assert body["result"] == DOCUMENT_RESULT
    assert body["error"] is None


def test_db_polling_a_failed_job_is_200_with_its_safe_error(client, session):
    job = start_job(session, OWNER, "explain_document", "doc-1")
    fail(session, job)

    response = client.get(f"/operations/{job.id}")

    assert response.status_code == 200  # reading the job succeeded
    body = response.json()
    assert body["status"] == "failed"
    assert body["wait_seconds"] == 0
    assert body["result"] is None
    assert body["error"] == {
        "code": "model_unavailable",
        "message": "The model is temporarily unavailable. Try again later.",
        "retryable": True,
        "details": [],
    }


def test_db_another_users_job_and_an_unknown_id_are_the_same_404(client, session):
    job = start_job(session, "another-owner", "explain_document", "doc-1")

    for job_id in (job.id, "job-unknown"):
        response = client.get(f"/operations/{job_id}")
        # The same answer for both, so a 404 never tells that an id exists.
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "job_not_found"
        assert response.json()["error"]["message"] == "Job not found."


def test_unverified_request_is_denied_before_database_access():
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            response = client.get("/operations/job-any")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_the_envelope_is_the_contracts_example():
    # The example of section 17, from a row as the table would hold it.
    at = datetime(2026, 10, 24, 15, 1, tzinfo=UTC)
    job = Operation(
        id="job_demo_01",
        user_id=OWNER,
        operation="explain_document",
        resource_id="doc_demo_01",
        status="queued",
        completed=0,
        total=2,
        unit="clauses",
        created_at=at,
        updated_at=at,
    )
    PACER.hold(12)

    assert envelope(job).model_dump(mode="json") == {
        "job_id": "job_demo_01",
        "operation": "explain_document",
        "resource_id": "doc_demo_01",
        "status": "queued",
        "wait_seconds": 12,
        "progress": {"completed": 0, "total": 2, "unit": "clauses"},
        "result": None,
        "error": None,
        "created_at": "2026-10-24T15:01:00Z",
        "updated_at": "2026-10-24T15:01:00Z",
        "disclaimer": "Research, not legal advice.",
    }


@pytest.mark.parametrize(
    ("status", "wait"), [("queued", 12), ("running", 12), ("completed", 0), ("failed", 0)]
)
def test_the_envelope_shows_the_shared_wait_only_until_the_job_ends(status, wait):
    at = datetime(2026, 10, 24, 15, 1, tzinfo=UTC)
    job = Operation(
        id="job-1",
        user_id=OWNER,
        operation="generate_answer",
        resource_id="ret-1",
        status=status,
        created_at=at,
        updated_at=at,
    )
    PACER.hold(12)

    assert envelope(job).wait_seconds == wait


# --- Starting jobs ---------------------------------------------------------------------------------


def test_db_a_second_start_while_the_first_is_active_returns_the_first(session):
    first = start_job(session, OWNER, "explain_document", "doc-1", total=2, unit="clauses")

    # The unique index refuses the second row, and start_job returns the active one instead.
    again = start_job(session, OWNER, "explain_document", "doc-1", total=2, unit="clauses")
    mark_running(session, first)
    while_running = start_job(session, OWNER, "explain_document", "doc-1", total=2, unit="clauses")

    assert again.id == first.id
    assert while_running.id == first.id
    assert len(owned_jobs(session)) == 1


@pytest.mark.parametrize("ending", ["completed", "failed"])
def test_db_a_start_after_the_first_ended_makes_a_new_job(session, ending):
    first = start_job(session, OWNER, "explain_document", "doc-1")
    if ending == "completed":
        mark_completed(session, first, DOCUMENT_RESULT)
    else:
        fail(session, first)

    second = start_job(session, OWNER, "explain_document", "doc-1")

    assert second.id != first.id
    assert second.status == "queued"
    assert len(owned_jobs(session)) == 2


def test_db_another_users_start_for_the_same_resource_is_a_job_of_its_own(session):
    first = start_job(session, OWNER, "explain_document", "doc-1")

    other = start_job(session, "another-owner", "explain_document", "doc-1")

    assert other.id != first.id
    assert other.user_id == "another-owner"


# --- Running jobs ----------------------------------------------------------------------------------


def test_db_run_job_completes_the_job_with_the_works_result(job_session):
    job = start_job(job_session, OWNER, "explain_document", "doc-1", total=2, unit="clauses")
    seen = []

    def work(db: Session, running_job: Operation) -> dict:
        seen.append((db, running_job.status))
        mark_progress(db, running_job, 2)
        return DOCUMENT_RESULT

    run_job(job.id, work)

    assert seen == [(job_session, "running")]  # the work ran on the job's session, once running
    assert job.status == "completed"
    assert job.result == DOCUMENT_RESULT
    assert job.error is None
    assert job.completed == 2


@pytest.mark.parametrize(
    ("operation", "error", "code", "retryable"),
    [
        (
            "generate_answer",
            JobFailure("stale_retrieval", retryable=False),
            "stale_retrieval",
            False,
        ),
        ("extract_facts", ModelTimeoutError("PROVIDER TEXT"), "extraction_timeout", True),
        ("generate_answer", ModelTimeoutError("PROVIDER TEXT"), "generation_timeout", True),
        ("explain_document", ModelTimeoutError("PROVIDER TEXT"), "explanation_timeout", True),
        ("evaluation", ModelTimeoutError("PROVIDER TEXT"), "model_unavailable", True),
        ("explain_document", ModelUnavailableError("PROVIDER TEXT"), "model_unavailable", True),
        ("explain_document", ModelRateLimitedError("PROVIDER TEXT", 60), "model_unavailable", True),
        ("explain_document", RuntimeError("PROVIDER TEXT"), "internal_error", False),
    ],
)
def test_db_run_job_fails_the_job_with_a_safe_error(job_session, operation, error, code, retryable):
    job = start_job(job_session, OWNER, operation, "resource-1")

    def work(db: Session, running_job: Operation) -> dict:
        raise error

    run_job(job.id, work)

    assert job.status == "failed"
    assert job.result is None
    assert job.error == {
        "code": code,
        "message": ERROR_MESSAGES[code],  # never the exception's own text
        "retryable": retryable,
        "details": [],
    }


def test_db_a_job_failure_keeps_its_own_message(job_session):
    job = start_job(job_session, OWNER, "explain_document", "doc-1")
    message = "The explanations could not be read. Try again."

    def work(db: Session, running_job: Operation) -> dict:
        raise JobFailure("explanation_invalid_output", message, retryable=True)

    run_job(job.id, work)

    assert job.error == {
        "code": "explanation_invalid_output",
        "message": message,
        "retryable": True,
        "details": [],
    }


def test_db_an_unexpected_error_is_logged_with_its_traceback(job_session, caplog):
    job = start_job(job_session, OWNER, "explain_document", "doc-1")

    def work(db: Session, running_job: Operation) -> dict:
        raise RuntimeError("PRIVATE TEXT")

    run_job(job.id, work)

    [record] = [record for record in caplog.records if record.name == "app.services.jobs"]
    assert record.exc_info is not None


def test_db_run_job_rolls_back_a_failed_flush_before_it_marks_the_job(job_session):
    job = start_job(job_session, OWNER, "explain_document", "doc-1")

    def work(db: Session, running_job: Operation) -> dict:
        # A row the table refuses: the flush fails, and the session refuses every statement
        # after it until it is rolled back.
        db.add(Operation(user_id=OWNER, operation="none_such", resource_id="x", status="queued"))
        db.flush()
        return DOCUMENT_RESULT

    run_job(job.id, work)

    assert job.status == "failed"
    assert job.error["code"] == "internal_error"
    assert owned_jobs(job_session) == [job]  # the refused row is gone


def test_db_each_change_of_a_job_moves_updated_at(job_session):
    job = start_job(job_session, OWNER, "explain_document", "doc-1")
    created = job.created_at
    while_running = []

    def work(db: Session, running_job: Operation) -> dict:
        while_running.append(running_job.updated_at)
        return DOCUMENT_RESULT

    run_job(job.id, work)

    # Inside the test's one transaction too, where now() never moves.
    assert job.updated_at > while_running[0] > created


def test_db_run_job_leaves_a_job_another_worker_claimed_alone(job_session):
    job = start_job(job_session, OWNER, "explain_document", "doc-1")
    mark_running(job_session, job)  # another worker claimed it first

    def work(db: Session, running_job: Operation) -> dict:
        pytest.fail("run_job ran the work of a job that another worker runs")

    run_job(job.id, work)

    assert job.status == "running"
    assert job.result is None
    # Imported here, not at the top, so that the file's other tests still load with a jobs.py
    # that has no claim_job.
    from app.services.jobs import claim_job

    assert claim_job(job_session, job.id) is None  # only a queued job can be claimed


def test_db_fail_interrupted_jobs_fails_queued_and_running_jobs_only(session):
    queued = start_job(session, OWNER, "explain_document", "doc-1")
    running = start_job(session, OWNER, "explain_document", "doc-2")
    mark_running(session, running)
    completed = start_job(session, OWNER, "explain_document", "doc-3")
    mark_completed(session, completed, DOCUMENT_RESULT)
    failed = start_job(session, OWNER, "explain_document", "doc-4")
    fail(session, failed)
    # Active jobs the dev database already holds count too, inside this rolled-back transaction.
    active = session.scalar(select(func.count()).where(Operation.status.in_(jobs.ACTIVE_STATUSES)))

    count = fail_interrupted_jobs(session)

    assert count == active >= 2
    for job in (queued, running):
        assert job.status == "failed"
        assert job.result is None
        assert job.error == {
            "code": "job_interrupted",
            "message": "The server restarted while this job was running. Start it again.",
            "retryable": True,
            "details": [],
        }
    assert (completed.status, completed.result) == ("completed", DOCUMENT_RESULT)
    assert (failed.status, failed.error["code"]) == ("failed", "model_unavailable")


# --- The startup check (app/main.py) -----------------------------------------------------------


def test_db_the_app_fails_a_running_job_when_it_starts(session, monkeypatch):
    job = start_job(session, OWNER, "explain_document", "doc-1")
    mark_running(session, job)
    monkeypatch.setattr(main, "FAIL_INTERRUPTED_JOBS", True)  # tests/conftest.py turns it off
    monkeypatch.setattr(main, "SessionLocal", lambda: nullcontext(session))

    with TestClient(app):
        pass  # the app starts and stops

    assert job.status == "failed"
    assert job.error["code"] == "job_interrupted"


def test_with_the_flag_off_the_app_starts_without_opening_a_session(monkeypatch):
    def forbidden_session():
        pytest.fail("With FAIL_INTERRUPTED_JOBS off, the startup must not open a session")

    monkeypatch.setattr(main, "SessionLocal", forbidden_session)

    with TestClient(app) as client:
        response = client.get("/operations/job-any")

    assert response.status_code == 401  # the app is up


def test_the_app_starts_when_the_database_is_unavailable(monkeypatch, caplog):
    def unreachable_database():
        raise OperationalError("SELECT 1", {}, ConnectionRefusedError("refused"))

    monkeypatch.setattr(main, "FAIL_INTERRUPTED_JOBS", True)
    monkeypatch.setattr(main, "SessionLocal", unreachable_database)

    with TestClient(app) as client:
        response = client.get("/operations/job-any")

    assert response.status_code == 401  # the app is up
    assert "Interrupted jobs were not checked" in caplog.text
