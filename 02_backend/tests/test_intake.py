import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.research_query import ResearchQuery


@pytest.fixture
def intake_session():
    # An outer transaction contains the service's commits; tests leave no saved records.
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(intake_session):
    def override_db():
        yield intake_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_research_user] = lambda: "test-intake-owner"
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)


def payload(**changes):
    return {
        "jurisdiction": "US-IN",
        "issue_category": "housing",
        "description": "  My landlord kept my security deposit after I moved out.  ",
        **changes,
    }


def test_intake_persists_scope_and_server_owned_identity(client, intake_session):
    response = client.post("/intake", json=payload())

    assert response.status_code == 201
    body = response.json()
    stored = intake_session.get(ResearchQuery, body["query_id"])
    assert stored is not None
    assert stored.user_id == "test-intake-owner"
    assert stored.jurisdiction == body["jurisdiction"] == "US-IN"
    assert stored.issue_category == body["issue_category"] == "housing"
    assert stored.description == body["description"] == payload()["description"].strip()
    assert body["facts_status"] == "not_extracted"
    assert body["created_at"].endswith("Z")
    assert body["disclaimer"] == "Research, not legal advice."
    assert "user_id" not in body


@pytest.mark.parametrize(
    "changes",
    [
        {"jurisdiction": "US-CA"},
        {"issue_category": None},
        {"description": "short"},
        {"user_id": "another-user"},
    ],
)
def test_invalid_intake_creates_no_record(client, intake_session, changes):
    response = client.post("/intake", json=payload(**changes))
    assert response.status_code == 422
    assert response.json()["error"]["retryable"] is False
    assert all(
        set(detail) == {"field", "message"} for detail in response.json()["error"]["details"]
    )
    assert payload(**changes)["description"] not in response.text
    assert (
        intake_session.scalar(
            select(ResearchQuery.id).where(ResearchQuery.user_id == "test-intake-owner")
        )
        is None
    )


def test_unverified_request_is_denied_before_database_access():
    def forbidden_db():
        pytest.fail("Unauthenticated requests must not open a database session")

    app.dependency_overrides[get_db] = forbidden_db
    try:
        with TestClient(app) as client:
            response = client.post("/intake", json=payload())
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "authentication_required"
    finally:
        app.dependency_overrides.pop(get_db, None)
