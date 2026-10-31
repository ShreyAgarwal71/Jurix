from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause import Clause
from app.models.documents import Document
from app.schemas.documents import PasteDocumentRequest
from app.services import documents
from app.services.backfill_clauses import run_backfill
from app.services.clause_splitting import SplitClause
from app.services.document_layout import ExtractedDocument

TEXT = "Lease 🏠\n\n1. Rent\nMonthly.\n\n2. Term\nOne year.\n"


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            try:
                yield session
            finally:
                session.close()
                transaction.rollback()


def old_document(db, text=TEXT):
    doc = Document(
        user_id="clause-test-owner",
        title="Fixture",
        kind="paste",
        format="text",
        text=text,
        character_count=len(text),
    )
    db.add(doc)
    db.flush()
    return doc


@pytest.mark.parametrize("upload", [False, True])
def test_new_document_saves_exact_clause_partition(db, upload):
    if upload:
        with patch.object(
            documents, "extract_document_with_timeout", return_value=ExtractedDocument(text=TEXT)
        ):
            doc = documents.create_uploaded_document(db, "owner", TEXT.encode(), "lease.txt")
    else:
        doc = documents.create_pasted_document(db, "owner", PasteDocumentRequest(text=TEXT))
    _, clauses = documents.get_document_with_clauses(db, "owner", doc.id)
    assert len(clauses) == 2
    assert "".join(c.text for c in clauses) == TEXT
    assert all(c.text == TEXT[c.start_char : c.end_char] for c in clauses)


def test_clause_failure_rolls_back_new_document(db):
    doc = Document(
        id=str(uuid4()),
        user_id="owner",
        title="Fixture",
        kind="paste",
        format="text",
        text="abc",
        character_count=3,
    )
    with (
        patch.object(documents, "split_clauses", return_value=[SplitClause(0, None, "abc", 0, 3)]),
        pytest.raises(IntegrityError),
    ):
        documents.save_document_with_clauses(db, doc)
    assert db.scalar(select(func.count()).select_from(Document).where(Document.id == doc.id)) == 0


def test_reopening_preserves_ids_and_private_access(db):
    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: "owner"
    try:
        with TestClient(app) as client:
            created = client.post("/documents", json={"text": TEXT})
            assert created.status_code == 201
            data = created.json()
            reopened = client.get("/documents/" + data["document_id"])
            assert reopened.status_code == 200
            assert reopened.json()["clauses"] == data["clauses"]
            app.dependency_overrides[require_research_user] = lambda: "other"
            foreign = client.get("/documents/" + data["document_id"])
            missing = client.get("/documents/nonexistent")
            assert foreign.status_code == missing.status_code == 404
            assert foreign.json()["error"] == missing.json()["error"]
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_backfill_preview_apply_and_repeat_preserve_document(db):
    docs = [old_document(db) for _ in range(3)]
    ids = [d.id for d in docs]
    db.commit()
    preview = run_backfill(db, document_ids=ids)
    assert preview["candidates"] == 3
    assert preview["processed"] == 0
    assert (
        db.scalar(select(func.count()).select_from(Clause).where(Clause.document_id.in_(ids))) == 0
    )
    applied = run_backfill(db, apply=True, batch_size=1, document_ids=ids)
    assert applied["processed"] == 3 and applied["created_clauses"] == 6
    before = list(
        db.scalars(select(Clause.id).where(Clause.document_id.in_(ids)).order_by(Clause.id))
    )
    assert documents.backfill_document_clauses(db, ids[0]) == 0
    assert run_backfill(db, apply=True, document_ids=ids)["processed"] == 0
    after = list(
        db.scalars(select(Clause.id).where(Clause.document_id.in_(ids)).order_by(Clause.id))
    )
    assert before == after
    assert all(d.text == TEXT for d in docs)


def test_backfill_failure_is_counted_and_does_not_stop_other_documents(db):
    bad = old_document(db, "   ")
    good = old_document(db)
    db.commit()
    result = run_backfill(db, apply=True, batch_size=1, document_ids=[bad.id, good.id])
    assert result["failed"] == 1 and result["created_clauses"] == 2
    with pytest.raises(HTTPException) as error:
        documents.backfill_document_clauses(db, "nonexistent")
    assert error.value.status_code == 404


def test_backfill_never_replaces_even_a_partial_existing_clause_set(db):
    doc = old_document(db)
    saved = Clause(
        document_id=doc.id, position=1, heading=None, text=TEXT[:5], start_char=0, end_char=5
    )
    db.add(saved)
    db.commit()
    saved_id = saved.id
    assert run_backfill(db, apply=True, document_ids=[doc.id])["processed"] == 0
    assert documents.backfill_document_clauses(db, doc.id) == 0
    clauses = list(db.scalars(select(Clause).where(Clause.document_id == doc.id)))
    assert len(clauses) == 1 and clauses[0].id == saved_id


def test_layout_hierarchy_is_saved_and_reopening_does_not_reparse(db):
    from app.services.document_layout import DocumentLayout, LayoutLine

    text = "Accounts\n\n" + "The user provides accurate details. " * 8
    layout = DocumentLayout(
        lines=[
            LayoutLine(
                start=0,
                end=8,
                page=1,
                x0=40,
                top=40,
                x1=200,
                bottom=58,
                page_width=600,
                page_height=800,
                size=18,
                bold=True,
            ),
            LayoutLine(
                start=10,
                end=len(text),
                page=1,
                x0=40,
                top=90,
                x1=550,
                bottom=102,
                page_width=600,
                page_height=800,
                size=12,
                bold=False,
            ),
        ]
    )
    with patch.object(
        documents,
        "extract_document_with_timeout",
        return_value=ExtractedDocument(text=text, layout=layout),
    ):
        doc = documents.create_uploaded_document(db, "owner", b"%PDF-fixture", "fixture.pdf")
    db.expire_all()
    with patch.object(
        documents, "split_clauses", side_effect=AssertionError("GET must not reparse")
    ):
        stored, clauses = documents.get_document_with_clauses(db, "owner", doc.id)
        assert stored.extraction_layout["lines"][0]["size"] == 18
        assert clauses[0].structure == {
            "heading_path": ["Accounts"],
            "section_position": 1,
            "is_continuation": False,
        }
        assert clauses[0].text == text
