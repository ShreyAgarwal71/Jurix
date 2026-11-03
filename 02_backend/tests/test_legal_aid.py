"""Directory HTTP and seed checks, isolated from local directory data by rollback."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity, require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.legal_aid import LegalAidOrganization
from app.schemas.legal_aid import LegalAidOrganizationResponse
from app.services.seed_legal_aid import ENTRIES, seed_legal_aid


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                session.execute(delete(LegalAidOrganization))
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
def client(db):
    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: "directory-test-user"
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)


def add_entry(db, entry_id, name, jurisdiction="US-IN"):
    db.add(
        LegalAidOrganization(
            id=entry_id,
            name=name,
            jurisdiction=jurisdiction,
            phone=None,
            website="https://example.com/legal-aid",
            notes=None,
        )
    )
    db.flush()


@pytest.mark.parametrize("jurisdiction", ["US-IN", "US-FED"])
def test_filters_and_orders_directory(client, db, jurisdiction):
    add_entry(db, "z", "Zeta", jurisdiction)
    add_entry(db, "b", "Alpha", jurisdiction)
    add_entry(db, "a", "Alpha", jurisdiction)
    other = "US-FED" if jurisdiction == "US-IN" else "US-IN"
    add_entry(db, "other", "Other jurisdiction", other)

    response = client.get("/legal-aid", params={"jurisdiction": jurisdiction})

    assert response.status_code == 200
    body = response.json()
    assert body["jurisdiction"] == jurisdiction
    assert body["disclaimer"] == "Research, not legal advice."
    assert [row["organization_id"] for row in body["organizations"]] == ["a", "b", "z"]
    for row in body["organizations"]:
        assert row["jurisdiction"] == jurisdiction
        assert row["phone"] is None
        assert row["notes"] is None
        assert row["website"] == "https://example.com/legal-aid"
    assert "next_cursor" not in body


def test_empty_directory(client):
    response = client.get("/legal-aid?jurisdiction=US-IN")
    assert response.status_code == 200
    assert response.json()["organizations"] == []


@pytest.mark.parametrize("query", ["", "?jurisdiction=US-CA", "?jurisdiction="])
def test_requires_supported_jurisdiction(client, query):
    assert client.get("/legal-aid" + query).status_code == 422


def test_requires_sign_in(client):
    app.dependency_overrides.pop(require_research_user)
    assert client.get("/legal-aid?jurisdiction=US-IN").status_code == 401


def test_requires_current_terms(client):
    app.dependency_overrides.pop(require_research_user)
    app.dependency_overrides[get_verified_identity] = lambda: {
        "sub": "directory-unregistered-" + uuid4().hex,
    }
    response = client.get("/legal-aid?jurisdiction=US-IN")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "terms_acceptance_required"


def test_seed_reruns_update_entries_and_preserve_other_rows(db):
    add_entry(db, "custom", "Custom resource")
    assert seed_legal_aid(db) == len(ENTRIES)
    first = db.get(LegalAidOrganization, ENTRIES[0]["organization_id"])
    first.name = "Outdated name"
    db.flush()

    seed_legal_aid(db)
    db.expire_all()

    assert db.get(LegalAidOrganization, first.id).name == ENTRIES[0]["name"]
    assert len(db.scalars(select(LegalAidOrganization)).all()) == len(ENTRIES) + 1
    assert db.get(LegalAidOrganization, "custom").name == "Custom resource"


@pytest.mark.parametrize("website", ["ftp://example.com", "javascript:alert(1)", "invalid"])
def test_rejects_non_http_websites(website):
    with pytest.raises(ValidationError):
        LegalAidOrganizationResponse.model_validate({**ENTRIES[0], "website": website})
