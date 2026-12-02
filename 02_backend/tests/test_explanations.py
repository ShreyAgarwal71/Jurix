"""Specification of clause explanations (US-03-E, T-72): POST /documents/{document_id}/explain
(app/routers/explanations.py), the explanation job it starts (app/services/explanations.py) and
what GET /documents/{document_id} shows of it. T-74's tests of the batches and the checks are in
tests/test_explanation_batches.py, which shares this file's documents and reply builders.

Tests named test_db_* need the Docker database running and migrated (app.clause_explanations).
Each one runs inside a transaction that is rolled back at the end, and the endpoints and the job
read and write through the same session, so the dev database is left as it was. The model is
tests/test_generation.py's FakeAiClient (canned replies, every prompt kept): no test calls a
real model.

In TestClient, a background task runs before client.post returns, so the job has ended by the
test's next line; the 202's body was written before the job ran. Inside a job, a FakeAiClient
out of replies fails the job with internal_error instead of the test, so every job test checks
the prompts sent and the job's final status.
"""

import json
from collections.abc import Callable, Iterable, Iterator
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause_explanation import ClauseExplanation
from app.models.operation import Operation
from app.schemas.documents import PasteDocumentRequest
from app.services import explanations, jobs
from app.services.clause_splitting import split_clauses
from app.services.documents import create_pasted_document
from app.services.jobs import claim_job, start_job
from tests.test_generation import FakeAiClient

# The research user every request comes from, unless a test says otherwise.
OWNER = "test-explain-owner"


def lease_text(count: int) -> str:
    """A pasted lease of `count` numbered sections, each one clause for Shrey's splitter."""
    return "".join(
        f"{n}. Section {n}\nThe tenant keeps rule {n} of the lease.\n\n"
        for n in range(1, count + 1)
    )


TEXT = lease_text(12)  # 12 clauses: a batch of ten, then a batch of two
LONG_TEXT = lease_text(25)  # 25 clauses, for the order test of test_explanation_batches.py


def good(positions: Iterable[int]) -> dict[int, str]:
    """An acceptable explanation (9 words, no advice) for each clause position."""
    return {
        position: f"The tenant must keep rule {position} of the lease." for position in positions
    }


def reply(texts: dict[int, str]) -> str:
    """The model's reply to a prompt, keyed by clause position as the prompt asks."""
    return json.dumps({"explanations": {str(position): text for position, text in texts.items()}})


def paste(session: Session, text: str = TEXT) -> str:
    """The id of OWNER's new pasted document of `text`, its clauses stored by Shrey's code."""
    return create_pasted_document(session, OWNER, PasteDocumentRequest(text=text)).id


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


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Callable[[list], FakeAiClient]:
    """Makes a FakeAiClient with the given replies the model of the jobs that follow, and
    returns it. job_client itself is replaced: dataclasses.replace takes no FakeAiClient.
    """

    def use(replies: list[str | Exception]) -> FakeAiClient:
        fake = FakeAiClient(replies)
        monkeypatch.setattr(explanations, "job_client", lambda: fake)
        return fake

    return use


def test_the_test_texts_split_into_12_and_25_clauses():
    assert len(split_clauses(TEXT)) == 12
    assert len(split_clauses(LONG_TEXT)) == 25


# --- T-72: the endpoint, the job and the document's detail ----------------------------------------


def test_db_the_first_start_returns_the_queued_job_then_the_finished_one(
    client, job_session, model
):
    document_id = paste(job_session)
    fake = model([reply(good(range(1, 11))), reply(good([11, 12]))])

    response = client.post(f"/documents/{document_id}/explain")

    assert response.status_code == 202
    body = response.json()
    job_id = body["job_id"]
    assert response.headers["Location"] == f"/operations/{job_id}"
    assert response.headers["Retry-After"] == "2"
    # Exactly the contract's job envelope, in its order.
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
    assert body["operation"] == "explain_document"
    assert body["resource_id"] == document_id
    assert body["status"] == "queued"  # written before the job ran
    assert body["progress"] == {"completed": 0, "total": 12, "unit": "clauses"}
    assert body["result"] is None
    assert body["created_at"].endswith("Z")
    # The job has run by now (the module's docstring).
    polled = client.get(f"/operations/{job_id}")
    assert polled.status_code == 200
    assert polled.json()["status"] == "completed"
    assert polled.json()["progress"] == {"completed": 12, "total": 12, "unit": "clauses"}
    assert polled.json()["result"] == {"kind": "document", "document_id": document_id}
    assert len(fake.prompts) == 2


def test_db_the_documents_detail_shows_each_explanation_and_the_progress(
    client, job_session, model
):
    document_id = paste(job_session)
    model([reply(good(range(1, 11))), reply(good([11, 12]))])
    before = client.get(f"/documents/{document_id}").json()

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    # Before any start: no explanation, and no job.
    assert [clause["explanation"] for clause in before["clauses"]] == [None] * 12
    assert before["explanation_progress"] == {
        "status": "not_started",
        "explained": 0,
        "total": 12,
        "job_id": None,
    }
    body = client.get(f"/documents/{document_id}").json()
    for clause in body["clauses"]:
        explanation = clause["explanation"]
        assert list(explanation) == [
            "explanation_id",
            "my_feedback",
            "text",
            "word_count",
            "advice_check",
            "created_at",
        ]
        assert explanation["explanation_id"]
        assert explanation["my_feedback"] is None
        assert explanation["text"] == good([clause["position"]])[clause["position"]]
        assert explanation["word_count"] == 9
        assert explanation["advice_check"] == "not_flagged"
        assert explanation["created_at"].endswith("Z")  # RFC 3339 in UTC
    assert body["explanation_progress"] == {
        "status": "completed",
        "explained": 12,
        "total": 12,
        "job_id": job_id,
    }


def test_db_a_start_when_every_clause_is_explained_returns_the_document(client, job_session, model):
    document_id = paste(job_session)
    fake = model([reply(good(range(1, 11))), reply(good([11, 12]))])
    client.post(f"/documents/{document_id}/explain")

    response = client.post(f"/documents/{document_id}/explain")

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == document_id
    assert "job_id" not in body
    assert body == client.get(f"/documents/{document_id}").json()  # the document's detail
    assert len(fake.prompts) == 2  # the first job's two batches: the second start called nothing


@pytest.mark.parametrize("status", ["queued", "running"])
def test_db_a_start_while_a_job_is_active_returns_that_job(client, job_session, model, status):
    document_id = paste(job_session)
    active = start_job(
        job_session, OWNER, "explain_document", document_id, total=12, unit="clauses"
    )
    if status == "running":
        claim_job(job_session, active.id)
    fake = model([])

    response = client.post(f"/documents/{document_id}/explain")

    assert response.status_code == 202
    assert response.json()["job_id"] == active.id
    assert response.headers["Location"] == f"/operations/{active.id}"
    assert fake.prompts == []
    # Not run a second time: the job is as it was.
    assert client.get(f"/operations/{active.id}").json()["status"] == status


def test_db_another_users_document_and_an_unknown_id_are_the_same_404(client, job_session, model):
    document_id = paste(job_session)
    fake = model([])
    # The client fixture removes this override at the end.
    app.dependency_overrides[require_research_user] = lambda: "another-owner"

    for target in (document_id, "document-unknown"):
        response = client.post(f"/documents/{target}/explain")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"
    assert fake.prompts == []
    started = job_session.scalars(select(Operation).where(Operation.resource_id == document_id))
    assert started.all() == []  # refused before any job


def test_a_start_without_a_token_is_401_before_database_access():
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            response = client.post("/documents/document-any/explain")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_db_each_stored_explanation_names_the_job_that_wrote_it(client, job_session, model):
    document_id = paste(job_session)
    model([reply(good(range(1, 11))), reply(good([11, 12]))])

    job_id = client.post(f"/documents/{document_id}/explain").json()["job_id"]

    rows = job_session.scalars(
        select(ClauseExplanation).where(ClauseExplanation.document_id == document_id)
    ).all()
    assert len(rows) == 12
    assert {row.job_id for row in rows} == {job_id}
