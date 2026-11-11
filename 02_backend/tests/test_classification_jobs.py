"""Classification worker tests: real database transactions, fake model calls."""

import json
from contextlib import nullcontext

import pytest
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError
from app.core.db import engine
from app.services import classifications, jobs
from tests.test_classification_storage import document

OWNER = "test-classification-storage"


@pytest.fixture
def db(monkeypatch):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            monkeypatch.setattr(jobs, "SessionLocal", lambda: nullcontext(session))
            yield session
        transaction.rollback()


class FakeClient:
    def __init__(self, *actions):
        self.actions = iter(actions)
        self.positions = []

    def generate(self, prompt):
        positions = json.loads(prompt.split("Required position keys: ", 1)[1].split("\n", 1)[0])
        self.positions.append(positions)
        action = next(self.actions)
        if isinstance(action, Exception):
            raise action
        if action == "invalid":
            return "{}"
        return json.dumps(
            {
                position: {
                    "category": "auto_renewal",
                    "reason": 'It "renews automatically" unless cancelled.',
                    "quote": "renews automatically",
                }
                for position in positions
            }
        )


def start(db, doc):
    return jobs.start_job(
        db,
        OWNER,
        "classify_document",
        doc.id,
        total=12,
        unit="clauses",
        completed=classifications.classified_count(db, doc.id),
    )


def test_worker_completes_two_batches(db, monkeypatch):
    doc = document(db)
    client = FakeClient("valid", "valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: client)
    job = start(db, doc)
    jobs.run_job(job.id, classifications.classify_work)
    db.refresh(job)
    assert job.status == "completed"
    assert job.completed == 12
    assert job.result == {"kind": "document", "document_id": doc.id}
    assert [len(batch) for batch in client.positions] == [10, 2]
    assert classifications.pending_clauses(db, doc.id) == []
    assert jobs.envelope(job).operation == "classify_document"


def test_failed_batch_preserves_progress_and_resume_skips_saved(db, monkeypatch):
    doc = document(db)
    first_client = FakeClient("valid", "invalid", "invalid")
    monkeypatch.setattr(classifications, "classification_client", lambda: first_client)
    first = start(db, doc)
    jobs.run_job(first.id, classifications.classify_work)
    db.refresh(first)
    assert first.status == "failed"
    assert first.completed == 10
    assert first.error["code"] == "classification_invalid_output"
    assert first.error["retryable"] is True
    assert classifications.classified_count(db, doc.id) == 10

    retry_client = FakeClient("valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: retry_client)
    retry = start(db, doc)
    assert retry.completed == 10
    assert retry.id != first.id
    jobs.run_job(retry.id, classifications.classify_work)
    db.refresh(retry)
    assert retry.status == "completed"
    assert retry.completed == 12
    assert retry_client.positions == [["11", "12"]]


def test_timeout_has_classification_error_and_no_completion(db, monkeypatch):
    doc = document(db)
    client = FakeClient(ModelTimeoutError())
    monkeypatch.setattr(classifications, "classification_client", lambda: client)
    job = start(db, doc)
    jobs.run_job(job.id, classifications.classify_work)
    db.refresh(job)
    assert job.status == "failed"
    assert job.completed == 0
    assert job.error["code"] == "classification_timeout"
    assert classifications.classified_count(db, doc.id) == 0
    assert len(client.positions) == 1
