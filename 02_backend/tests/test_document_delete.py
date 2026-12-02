import pytest
from sqlalchemy import select

from app.core.auth import require_research_user
from app.core.db import get_db
from app.main import app
from app.models.clause import Clause
from app.models.clause_explanation import ClauseExplanation
from app.models.clause_law_lookup import ClauseLawLookup
from app.models.clause_question import ClauseQuestion
from app.models.clause_risk import ClauseClassification, ClauseRisk
from app.models.documents import Document
from app.models.feedback import Feedback
from app.models.matter import Matter
from app.models.matter_item import MatterItem
from app.models.operation import Operation
from app.models.user import User
from app.services.documents import delete_document
from tests.test_document_rename import OWNER

pytest_plugins = ["tests.test_document_rename"]


def seed_children(db, document_id):
    clause = db.scalar(select(Clause).where(Clause.document_id == document_id))
    db.add(ClauseClassification(clause_id=clause.id, classification_version="test"))
    db.flush()
    db.add(
        ClauseRisk(
            clause_id=clause.id,
            category="auto_renewal",
            reason='It says "Rent".',
            quote="Rent",
            word_count=3,
        )
    )
    explanation = ClauseExplanation(
        document_id=document_id,
        clause_id=clause.id,
        text="Rent is paid monthly.",
        word_count=4,
        advice_check="not_flagged",
    )
    question = ClauseQuestion(
        user_id=OWNER,
        document_id=document_id,
        clause_id=clause.id,
        question="When is rent due?",
        jurisdiction="US-IN",
        status="no_answer",
        word_count=0,
    )
    user = User(clerk_user_id=OWNER, email="document-delete@example.test")
    db.add_all([explanation, question, user])
    db.flush()
    lookup = ClauseLawLookup(
        clause_id=clause.id,
        jurisdiction="US-IN",
        status="no_relevant_results",
        search_text="rent",
        hits=[],
    )
    feedback = Feedback(
        user_id=OWNER, target_type="explanation", target_id=explanation.id, rating="up"
    )
    matter = Matter(user_id=user.id, name="Keep this matter")
    db.add_all([lookup, feedback, matter])
    db.flush()
    item = MatterItem(matter_id=matter.id, item_type="document", item_id=document_id)
    job = Operation(
        user_id=OWNER, resource_id=document_id, operation="classify_document", status="completed"
    )
    db.add_all([item, job])
    db.commit()
    return [
        (type(row), row.clause_id if isinstance(row, ClauseClassification) else row.id)
        for row in [clause, explanation, question, lookup, feedback, item, job]
    ], matter.id


def test_delete_cleans_children_and_matter_link_but_keeps_matter(document_client):
    client, document = document_client
    db = app.dependency_overrides[get_db]()
    document_id = document.id
    children, matter_id = seed_children(db, document_id)
    response = client.delete(f"/documents/{document_id}")
    assert response.status_code == 204
    assert response.content == b""
    db.expire_all()
    assert db.get(Document, document_id) is None
    assert db.get(ClauseClassification, children[0][1]) is None
    assert db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == children[0][1])) is None
    assert all(db.get(model, row_id) is None for model, row_id in children)
    assert db.get(Matter, matter_id) is not None
    assert client.get(f"/documents/{document_id}").status_code == 404
    assert all(
        row["document_id"] != document_id for row in client.get("/documents").json()["documents"]
    )


@pytest.mark.parametrize("operation", ["explain_document", "classify_document"])
@pytest.mark.parametrize("status", ["queued", "running"])
def test_active_job_blocks_deletion_without_removing_anything(document_client, operation, status):
    client, document = document_client
    db = app.dependency_overrides[get_db]()
    document_id = document.id
    db.add(Operation(user_id=OWNER, resource_id=document_id, operation=operation, status=status))
    db.commit()
    response = client.delete(f"/documents/{document_id}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_busy"
    assert db.get(Document, document_id) is not None
    assert db.scalar(select(Clause).where(Clause.document_id == document_id)) is not None


def test_foreign_and_missing_documents_are_identical_404s(document_client):
    client, document = document_client
    app.dependency_overrides[require_research_user] = lambda: "another-owner"
    for identifier in (document.id, "missing-document"):
        response = client.delete(f"/documents/{identifier}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"
    app.dependency_overrides[require_research_user] = lambda: OWNER
    assert client.get(f"/documents/{document.id}").status_code == 200


def test_failed_commit_rolls_back_all_cleanup(document_client, monkeypatch):
    _, document = document_client
    db = app.dependency_overrides[get_db]()
    document_id = document.id
    children, matter_id = seed_children(db, document_id)
    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", lambda: (_ for _ in ()).throw(RuntimeError("Commit failed")))
        with pytest.raises(RuntimeError, match="Commit failed"):
            delete_document(db, OWNER, document_id)
    db.expire_all()
    assert db.get(Document, document_id) is not None
    assert db.get(ClauseClassification, children[0][1]) is not None
    assert db.scalar(select(ClauseRisk).where(ClauseRisk.clause_id == children[0][1])) is not None
    assert all(db.get(model, row_id) is not None for model, row_id in children)
    assert db.get(Matter, matter_id) is not None
