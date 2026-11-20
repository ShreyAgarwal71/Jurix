"""Classification worker tests: real database transactions, fake model calls."""

import json
from contextlib import nullcontext

import pytest
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError
from app.core.db import engine
from app.services import classifications, clause_law, jobs
from tests.test_classification_storage import document

OWNER = "test-classification-storage"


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
        input_data={"jurisdiction": "US-IN"},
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


def test_failed_law_lookup_keeps_labels_and_resumes_only_missing_law(db, monkeypatch):
    from unittest.mock import Mock

    doc = document(db, count=2)
    model = FakeClient("valid")
    monkeypatch.setattr(classifications, "classification_client", lambda: model)
    search = Mock(side_effect=[[], RuntimeError("Search unavailable")])
    monkeypatch.setattr(clause_law, "find_clause_law", search)
    first = start(db, doc)
    jobs.run_job(first.id, classifications.classify_work)
    db.refresh(first)
    assert first.status == "failed"
    assert first.error["code"] == "clause_law_lookup_failed"
    assert first.error["retryable"] is True
    assert classifications.classified_count(db, doc.id) == 2
    assert len(clause_law.pending_law_clause_ids(db, doc.id, "US-IN")) == 1
    progress = classifications.classification_progress(db, OWNER, doc.id, 2, 2)
    assert progress.labelled == 2
    assert progress.law_completed == 1
    assert progress.law_total == 2

    search.reset_mock(side_effect=True)
    search.return_value = []
    client_factory = Mock(side_effect=AssertionError("Saved labels must not require a model"))
    monkeypatch.setattr(classifications, "classification_client", client_factory)
    retry, created = classifications.start_classification(db, OWNER, doc.id, "US-IN")
    assert created
    jobs.run_job(retry.id, classifications.classify_work)
    db.refresh(retry)
    assert retry.status == "completed"
    search.assert_called_once()
    assert model.positions == [["1", "2"]]
    assert clause_law.pending_law_clause_ids(db, doc.id, "US-IN") == []
    assert classifications.start_classification(db, OWNER, doc.id, "US-IN") is None

    other, created = classifications.start_classification(db, OWNER, doc.id, "US-FED")
    assert created
    progress = classifications.classification_progress(db, OWNER, doc.id, 2, 2)
    assert progress.jurisdiction == "US-FED"
    assert progress.law_completed == 0
    assert progress.law_total == 2
    jobs.run_job(other.id, classifications.classify_work)
    db.refresh(other)
    assert other.status == "completed"
    assert model.positions == [["1", "2"]]
    assert search.call_count == 3
    client_factory.assert_not_called()


def test_running_state_is_committed_before_search_and_failure_has_safe_error(db, monkeypatch):
    from sqlalchemy import select

    from app.models.clause import Clause
    from app.models.clause_law_lookup import ClauseLawLookup

    doc = document(db, count=1)
    # This document's lookups only: a database that is in use holds other documents' lookups.
    own = (
        select(ClauseLawLookup)
        .join(Clause, Clause.id == ClauseLawLookup.clause_id)
        .where(Clause.document_id == doc.id)
    )
    monkeypatch.setattr(classifications, "classification_client", lambda: FakeClient("valid"))
    committed_running = []
    commit = db.commit

    def track_commit():
        commit()
        rows = list(db.scalars(own))
        committed_running.extend(row.id for row in rows if row.status == "running")

    monkeypatch.setattr(db, "commit", track_commit)

    # What the search found, asserted after the run: classify_work catches whatever the search
    # raises, a failed assertion included.
    seen = []

    def failed_search(*args):
        state = db.scalar(own)
        seen.append((state.status, state.id in committed_running) if state else None)
        raise RuntimeError("Private provider diagnostics must not be returned")

    monkeypatch.setattr(clause_law, "find_clause_law", failed_search)
    job = start(db, doc)
    jobs.run_job(job.id, classifications.classify_work)
    assert seen == [("running", True)]
    db.expire_all()
    state = db.scalar(own)
    assert state.status == "failed"
    assert state.error["code"] == "clause_law_lookup_failed"
    assert state.error["retryable"] is True
    assert "Private provider" not in state.error["message"]
    response = clause_law.law_lookups_by_clause(db, doc.id, "US-IN")[state.clause_id]
    assert response.status == "failed"
    assert response.error.code == "clause_law_lookup_failed"


def test_interrupted_job_marks_running_lookup_failed_without_touching_other_scope(db, monkeypatch):
    from sqlalchemy import select

    from app.models.clause_law_lookup import ClauseLawLookup
    from app.services.classifications import pending_clauses, store_batch
    from tests.test_classification_storage import labels

    doc = document(db, count=1)
    batch = pending_clauses(db, doc.id)
    store_batch(db, doc.id, batch, labels(batch), None)
    job, _ = classifications.start_classification(db, OWNER, doc.id, "US-IN")
    jobs.claim_job(db, job.id)
    clause_law.set_clause_law_state(db, batch[0].id, "US-IN", "running")
    monkeypatch.setattr(clause_law, "find_clause_law", lambda *args: [])
    completed = clause_law.lookup_and_store_clause_law(db, batch[0].id, "US-FED")
    db.commit()
    jobs.fail_interrupted_jobs(db)
    db.expire_all()
    failed = db.scalar(
        select(ClauseLawLookup).where(
            ClauseLawLookup.clause_id == batch[0].id, ClauseLawLookup.jurisdiction == "US-IN"
        )
    )
    assert failed.status == "failed"
    assert failed.error["code"] == "job_interrupted"
    assert failed.error["retryable"] is True
    assert db.get(ClauseLawLookup, completed.id).status == "no_relevant_results"
    assert clause_law.pending_law_clause_ids(db, doc.id, "US-IN") == [batch[0].id]
