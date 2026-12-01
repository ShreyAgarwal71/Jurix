import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.schemas.documents import PasteDocumentRequest
from app.services.documents import create_pasted_document

OWNER = "test-document-rename"


@pytest.fixture
def document_client():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            document = create_pasted_document(
                db,
                OWNER,
                PasteDocumentRequest(title="Original lease", text="1. Rent is due monthly."),
            )
            app.dependency_overrides[get_db] = lambda: db
            app.dependency_overrides[require_research_user] = lambda: OWNER
            try:
                with TestClient(app) as client:
                    yield client, document
            finally:
                app.dependency_overrides.pop(get_db, None)
                app.dependency_overrides.pop(require_research_user, None)
        transaction.rollback()


def test_rename_returns_detail_and_updates_the_list(document_client):
    client, document = document_client
    path = f"/documents/{document.id}"
    before = client.get(path).json()
    result = client.patch(path, json={"title": "  Updated lease  "})
    assert result.status_code == 200
    renamed = result.json()
    assert renamed["title"] == "Updated lease"
    assert renamed["text"] == before["text"]
    assert renamed["clauses"] == before["clauses"]
    assert renamed["stage"] == before["stage"]
    assert client.get(path).json()["title"] == "Updated lease"
    listed = client.get("/documents").json()["documents"]
    assert (
        next(row for row in listed if row["document_id"] == document.id)["title"] == "Updated lease"
    )


@pytest.mark.parametrize("title", ["x" * 120, "😀" * 120])
def test_title_limit_counts_unicode_characters(document_client, title):
    client, document = document_client
    response = client.patch(f"/documents/{document.id}", json={"title": title})
    assert response.status_code == 200
    assert response.json()["title"] == title


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 121},
        {"title": "😀" * 121},
        {"title": None},
        {"title": 42},
        {"title": "New title", "text": "Changed text"},
        {"title": "bad\x00title"},
    ],
)
def test_invalid_rename_is_rejected_without_changes(document_client, body):
    client, document = document_client
    response = client.patch(f"/documents/{document.id}", json=body)
    assert response.status_code == 422
    assert client.get(f"/documents/{document.id}").json()["title"] == "Original lease"


def test_unchanged_title_preserves_updated_at(document_client):
    client, document = document_client
    path = f"/documents/{document.id}"
    before = client.get(path).json()
    result = client.patch(path, json={"title": "  Original lease  "})
    assert result.status_code == 200
    assert result.json()["updated_at"] == before["updated_at"]


def test_foreign_and_missing_documents_return_the_same_error(document_client):
    client, document = document_client
    app.dependency_overrides[require_research_user] = lambda: "another-owner"
    errors = [
        client.patch(f"/documents/{identifier}", json={"title": "Changed"})
        for identifier in (document.id, "missing-document")
    ]
    assert all(response.status_code == 404 for response in errors)
    assert all(response.json()["error"]["code"] == "document_not_found" for response in errors)
    assert document.title == "Original lease"
