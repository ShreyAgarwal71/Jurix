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
def client(intake_session, monkeypatch):
    from app.services import extraction

    class FakeClient:
        def generate(self, prompt):
            return '{"facts": ["The landlord kept a deposit.", "The user moved out."]}'

    monkeypatch.setattr(extraction, "extraction_client", lambda: FakeClient())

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


def test_extraction_returns_facts_for_owned_intake(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.post(f"/intake/{query_id}/extract")
    assert response.status_code == 200
    body = response.json()
    assert body["query_id"] == query_id
    assert body["disclaimer"] == "Research, not legal advice."
    assert len(body["facts"]) == 2
    assert all(set(fact) == {"id", "text"} for fact in body["facts"])
    assert len({fact["id"] for fact in body["facts"]}) == 2


def test_mock_extraction_hides_other_users_intakes(client):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    app.dependency_overrides[require_research_user] = lambda: "different-owner"
    other = client.post(f"/intake/{query_id}/extract")
    missing = client.post("/intake/nonexistent/extract")
    assert other.status_code == missing.status_code == 404
    assert other.json()["error"] == missing.json()["error"]
    assert other.json()["error"]["code"] == "intake_not_found"


def test_mock_extraction_requires_authentication():
    with TestClient(app) as client:
        response = client.post("/intake/nonexistent/extract")
    assert response.status_code == 401


def test_confirm_facts_saves_only_reviewed_facts(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    facts = [{"id": "deposit", "text": "The landlord kept $800."}]
    response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
    assert response.status_code == 200
    assert response.json()["facts"] == facts
    stored = intake_session.get(ResearchQuery, query_id)
    assert stored.confirmed_facts == facts
    assert stored.facts_status == "confirmed"
    # Repeating confirmation does not append or duplicate facts.
    assert client.put(f"/intake/{query_id}/facts", json={"facts": facts}).status_code == 200
    assert stored.confirmed_facts == facts


def test_confirm_facts_cannot_change_another_users_intake(client, intake_session):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    app.dependency_overrides[require_research_user] = lambda: "different-owner"
    response = client.put(
        f"/intake/{query_id}/facts", json={"facts": [{"id": "a", "text": "A fact"}]}
    )
    assert response.status_code == 404
    assert intake_session.get(ResearchQuery, query_id).confirmed_facts is None


@pytest.mark.parametrize(
    "facts",
    [[], [{"id": "a", "text": " "}], [{"id": "a", "text": "One"}, {"id": "a", "text": "Two"}]],
)
def test_confirm_facts_rejects_invalid_review(client, intake_session, facts):
    query_id = client.post("/intake", json=payload()).json()["query_id"]
    response = client.put(f"/intake/{query_id}/facts", json={"facts": facts})
    assert response.status_code == 422
    assert intake_session.get(ResearchQuery, query_id).confirmed_facts is None
