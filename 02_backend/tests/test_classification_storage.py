"""Database tests isolated by an outer rollback; no provider calls."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import engine
from app.models.clause_risk import ClauseClassification, ClauseRisk
from app.schemas.classification import ModelRiskLabel
from app.schemas.documents import PasteDocumentRequest
from app.services.classifications import pending_clauses, prepare_batch, store_batch
from app.services.clause_classification import InvalidClassificationReply
from app.services.documents import create_pasted_document


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def document(db, count=12):
    text = "\n\n".join(
        f"{n}. Renewal. The subscription renews automatically unless cancelled."
        for n in range(1, count + 1)
    )
    return create_pasted_document(
        db, "test-classification-storage", PasteDocumentRequest(text=text)
    )


def labels(batch):
    return {
        str(c.position): ModelRiskLabel(
            category="auto_renewal" if c.position == 1 else "none",
            reason='It "renews automatically" unless cancelled.' if c.position == 1 else "",
            quote="renews automatically" if c.position == 1 else "",
        )
        for c in batch
    }


def test_saves_flagged_and_none_then_resumes(db):
    doc = document(db)
    batch = pending_clauses(db, doc.id)
    assert [c.position for c in batch] == list(range(1, 11))
    assert store_batch(db, doc.id, batch, labels(batch), "job-test") == 10
    db.commit()
    assert [c.position for c in pending_clauses(db, doc.id)] == [11, 12]
    assert (
        len(
            list(
                db.scalars(
                    select(ClauseClassification).where(
                        ClauseClassification.clause_id.in_([c.id for c in batch])
                    )
                )
            )
        )
        == 10
    )
    risk = db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == batch[0].id))
    assert risk.category == "auto_renewal"
    assert risk.word_count == 5
    assert db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == batch[1].id)) is None


def test_repeat_save_keeps_original_results(db):
    doc = document(db, 2)
    batch = pending_clauses(db, doc.id)
    assert store_batch(db, doc.id, batch, labels(batch), "first-job") == 2
    original = db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == batch[0].id))
    assert store_batch(db, doc.id, batch, labels(batch), "second-job") == 0
    assert db.get(ClauseClassification, batch[0].id).job_id == "first-job"
    assert (
        db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == batch[0].id)).id == original.id
    )
    assert pending_clauses(db, doc.id) == []


def test_invalid_batch_writes_nothing(db):
    doc = document(db, 2)
    batch = pending_clauses(db, doc.id)
    invalid = labels(batch)
    invalid["1"] = ModelRiskLabel(
        category="auto_renewal", reason='It says "invented".', quote="invented"
    )
    with pytest.raises(InvalidClassificationReply):
        store_batch(db, doc.id, batch, invalid, None)
    assert all(db.get(ClauseClassification, c.id) is None for c in batch)
    assert len(pending_clauses(db, doc.id)) == 2


def test_rollback_removes_both_tables(db):
    doc = document(db, 2)
    batch = pending_clauses(db, doc.id)
    ids = [c.id for c in batch]
    with pytest.raises(RuntimeError), db.begin_nested():
        store_batch(db, doc.id, batch, labels(batch), None)
        raise RuntimeError("Simulated progress failure")
    assert all(db.get(ClauseClassification, clause_id) is None for clause_id in ids)
    assert list(db.scalars(select(ClauseRisk).where(ClauseRisk.clause_id.in_(ids)))) == []
    assert len(pending_clauses(db, doc.id)) == 2


def test_document_isolation_and_batch_adaptation(db):
    first = document(db, 2)
    second = document(db, 1)
    batch = pending_clauses(db, first.id)
    prompt_batch = prepare_batch(list(reversed(batch)))
    assert [c.position for c in prompt_batch] == [1, 2]
    assert prompt_batch[0].text == batch[0].text
    with pytest.raises(ValueError, match="requested document"):
        store_batch(db, second.id, batch, labels(batch), None)
    with pytest.raises(ValueError, match="same document"):
        prepare_batch([batch[0], pending_clauses(db, second.id)[0]])
    assert len(pending_clauses(db, first.id)) == 2
    assert len(pending_clauses(db, second.id)) == 1
