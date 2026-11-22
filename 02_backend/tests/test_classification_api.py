"""Endpoint coverage with rolled-back database data and no live model calls."""

from contextlib import nullcontext
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause import Clause
from app.models.operation import Operation
from app.routers import classifications as route
from app.services import classifications, clause_law, jobs
from tests.test_classification_jobs import OWNER, FakeClient
from tests.test_classification_storage import document


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(clause_law, "find_clause_law", lambda *args: [])
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            monkeypatch.setattr(jobs, "SessionLocal", lambda: nullcontext(session))
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: OWNER
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


def test_start_repeat_scope_conflict_and_explanation_block(db, client, monkeypatch):
    doc = document(db)
    scheduled = []
    monkeypatch.setattr(route, "run_job", lambda job_id, work: scheduled.append(job_id))
    path = f"/documents/{doc.id}/classify"
    first = client.post(path, json={"jurisdiction": "US-IN"})
    assert first.status_code == 202
    job_id = first.json()["job_id"]
    assert first.headers["location"] == f"/operations/{job_id}"
    assert first.headers["retry-after"] == "2"
    assert db.get(Operation, job_id).input_data == {"jurisdiction": "US-IN"}
    repeat = client.post(path, json={"jurisdiction": "US-IN"})
    assert repeat.status_code == 202
    assert repeat.json()["job_id"] == job_id
    assert scheduled == [job_id]
    conflict = client.post(path, json={"jurisdiction": "US-FED"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "classification_scope_conflict"
    blocked = client.post(f"/documents/{doc.id}/explain")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "document_busy"
    assert client.get(f"/operations/{job_id}").status_code == 200


def test_classification_blocked_by_explanation(db, client):
    doc = document(db)
    jobs.start_job(db, OWNER, "explain_document", doc.id, total=12, unit="clauses")
    response = client.post(f"/documents/{doc.id}/classify", json={"jurisdiction": "US-IN"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_busy"


def test_background_processing_and_completed_repeat(db, client, monkeypatch):
    doc = document(db)
    model = FakeClient("valid", "valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: model)
    path = f"/documents/{doc.id}/classify"
    response = client.post(path, json={"jurisdiction": "US-FED"})
    assert response.status_code == 202
    job = client.get(response.headers["location"]).json()
    assert job["status"] == "completed"
    assert job["progress"]["completed"] == 12
    repeat = client.post(path, json={"jurisdiction": "US-FED"})
    assert repeat.status_code == 200
    assert repeat.json()["document_id"] == doc.id
    assert len(model.positions) == 2


def test_owner_and_missing_document_are_same_404(db, client):
    doc = document(db)
    app.dependency_overrides[require_research_user] = lambda: "another-user"
    for doc_id in [doc.id, "missing-document"]:
        response = client.post(f"/documents/{doc_id}/classify", json={"jurisdiction": "US-IN"})
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"


@pytest.mark.parametrize(
    "body", [{}, {"jurisdiction": "US-CA"}, {"jurisdiction": "US-IN", "user_id": "someone-else"}]
)
def test_request_validation(db, client, body):
    doc = document(db)
    assert client.post(f"/documents/{doc.id}/classify", json=body).status_code == 422


def test_sign_in_required(db, client):
    app.dependency_overrides.pop(require_research_user)
    response = client.post("/documents/missing/classify", json={"jurisdiction": "US-IN"})
    assert response.status_code == 401


def test_document_reads_initial_queued_and_saved_labels(db, client, monkeypatch):
    import json

    class MixedClient(FakeClient):
        def generate(self, prompt):
            reply = json.loads(super().generate(prompt))
            for position in reply:
                if position != "1":
                    reply[position] = {"category": "none", "reason": "", "quote": ""}
            return json.dumps(reply)

    doc = document(db)
    path = f"/documents/{doc.id}"
    before = client.get(path).json()
    assert before["classification_progress"] == {
        "status": "not_started",
        "job_id": None,
        "jurisdiction": None,
        "labelled": 0,
        "flagged": 0,
        "total": 12,
        "law_completed": 0,
        "law_total": 0,
    }
    assert all(c["risk"] is None for c in before["clauses"])
    scheduled = []
    monkeypatch.setattr(route, "run_job", lambda job_id, work: scheduled.append(job_id))
    started = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    queued = client.get(path).json()["classification_progress"]
    assert queued["status"] == "queued"
    assert queued["jurisdiction"] == "US-IN"
    assert queued["job_id"] == started.json()["job_id"]

    model = MixedClient("valid", "valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: model)
    jobs.run_job(scheduled[0], classifications.classify_work)
    saved = client.get(path).json()
    progress = saved["classification_progress"]
    assert progress["status"] == "completed"
    assert progress["labelled"] == 12
    assert progress["flagged"] == 1
    assert progress["law_completed"] == 1
    assert progress["law_total"] == 1
    assert saved["clauses"][0]["risk"]["category"] == "auto_renewal"
    assert saved["clauses"][0]["risk"]["created_at"]
    assert all(c["risk"] is None for c in saved["clauses"][1:])
    assert client.get(path).json() == saved
    assert len(model.positions) == 2


def test_failed_document_read_preserves_partial_labels(db, client, monkeypatch):
    doc = document(db)
    model = FakeClient("valid", "invalid", "invalid")
    monkeypatch.setattr(classifications, "classification_client", lambda: model)
    path = f"/documents/{doc.id}"
    started = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    saved = client.get(path).json()
    progress = saved["classification_progress"]
    assert progress["status"] == "failed"
    assert progress["job_id"] == started.json()["job_id"]
    assert progress["labelled"] == progress["flagged"] == 10
    assert all(c["risk"] is not None for c in saved["clauses"][:10])
    assert all(c["risk"] is None for c in saved["clauses"][10:])


def test_document_returns_saved_law_without_searching_again(db, client, monkeypatch):
    from unittest.mock import Mock

    from tests.test_clause_law_storage import source

    doc = document(db, count=2)
    monkeypatch.setattr(classifications, "classification_client", lambda: FakeClient("valid"))
    search = Mock(return_value=[source()])
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    client.post(f"/documents/{doc.id}/classify", json={"jurisdiction": "US-IN"})
    search.reset_mock()
    response = client.get(f"/documents/{doc.id}")
    assert response.status_code == 200
    data = response.json()
    for clause in data["clauses"]:
        lookup = clause["law_lookup"]
        assert lookup["jurisdiction"] == "US-IN"
        assert lookup["status"] == "results_found"
        assert lookup["retrieval_id"].startswith("ret_")
        assert lookup["sources"][0]["excerpt"] == "Exact saved passage."
    assert client.get(f"/documents/{doc.id}").json() == data
    search.assert_not_called()


def backdate(db, job_id, minutes):
    """Jobs made inside one test share their created_at (a test is one transaction), so the
    order of two jobs is set by hand: this one was made `minutes` ago."""
    db.execute(
        update(Operation)
        .where(Operation.id == job_id)
        .values(created_at=func.now() - timedelta(minutes=minutes))
    )


def classify_jobs(db, document_id):
    """The document's classify_document rows in app.operations."""
    return db.scalars(
        select(Operation).where(
            Operation.resource_id == document_id,
            Operation.operation == "classify_document",
        )
    ).all()


def test_a_finished_scope_chosen_again_shows_its_stored_sources(db, client, monkeypatch):
    """Choosing a scope whose law is all stored answers in that scope and keeps showing it,
    with no new search and no model call."""
    from unittest.mock import Mock

    from tests.test_clause_law_storage import source

    doc = document(db, count=2)
    model = FakeClient("valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: model)
    search = Mock(side_effect=lambda *args: [source()] if args[-1] == "US-IN" else [])
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    path = f"/documents/{doc.id}"

    indiana = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    assert indiana.status_code == 202
    backdate(db, indiana.json()["job_id"], 3)
    federal = client.post(path + "/classify", json={"jurisdiction": "US-FED"})
    assert federal.status_code == 202
    backdate(db, federal.json()["job_id"], 2)
    search.reset_mock()
    assert client.get(path).json()["classification_progress"]["jurisdiction"] == "US-FED"

    chosen = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    assert chosen.status_code == 200
    data = chosen.json()
    progress = data["classification_progress"]
    assert progress["jurisdiction"] == "US-IN"
    assert progress["status"] == "completed"
    assert progress["law_completed"] == progress["law_total"] == 2
    for clause in data["clauses"]:
        lookup = clause["law_lookup"]
        assert lookup["jurisdiction"] == "US-IN"
        assert lookup["status"] == "results_found"
        assert lookup["sources"][0]["excerpt"] == "Exact saved passage."
    assert client.get(path).json() == data
    search.assert_not_called()
    assert len(model.positions) == 1
    assert len(classify_jobs(db, doc.id)) == 3
    recorded = client.get(f"/operations/{progress['job_id']}").json()
    assert recorded["progress"] == {"completed": 2, "total": 2, "unit": "clauses"}
    assert recorded["result"] == {"kind": "document", "document_id": doc.id}

    repeat = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    assert repeat.status_code == 200
    assert len(classify_jobs(db, doc.id)) == 3

    # A second change, back to the other finished scope, is recorded the same way.
    backdate(db, progress["job_id"], 1)
    back = client.post(path + "/classify", json={"jurisdiction": "US-FED"})
    assert back.status_code == 200
    assert back.json()["classification_progress"]["jurisdiction"] == "US-FED"
    assert len(classify_jobs(db, doc.id)) == 4


def test_a_retry_after_a_job_stopped_with_its_work_stored_reads_completed(db, client, monkeypatch):
    """A job stopped after its last label and lookup were stored leaves nothing to do: the retry
    answers 200 and the document reads completed, not failed for ever."""
    doc = document(db, count=2)
    monkeypatch.setattr(classifications, "classification_client", lambda: FakeClient("valid"))
    path = f"/documents/{doc.id}"
    started = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    assert started.status_code == 202
    # What a restart leaves of a job that had not been marked completed yet (fail_interrupted_jobs).
    jobs.mark_failed(db, db.get(Operation, started.json()["job_id"]), "job_interrupted", True)
    backdate(db, started.json()["job_id"], 1)
    assert client.get(path).json()["classification_progress"]["status"] == "failed"

    retry = client.post(path + "/classify", json={"jurisdiction": "US-IN"})
    assert retry.status_code == 200
    progress = retry.json()["classification_progress"]
    assert progress["status"] == "completed"
    assert progress["jurisdiction"] == "US-IN"
    assert len(classify_jobs(db, doc.id)) == 2


def test_a_document_without_a_job_stores_nothing_when_nothing_is_left(db, client):
    """A start with no clause left and no earlier job stores no job row."""
    doc = document(db, count=1)
    db.execute(delete(Clause).where(Clause.document_id == doc.id))
    response = client.post(f"/documents/{doc.id}/classify", json={"jurisdiction": "US-IN"})
    assert response.status_code == 200
    assert classify_jobs(db, doc.id) == []
