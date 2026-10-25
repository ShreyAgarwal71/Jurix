import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models.research_query import ResearchQuery
from app.models.user import User


@pytest.fixture
def matter_session():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
def users(matter_session):
    owner = User(
        clerk_user_id="matter-owner",
        email="matter-owner@example.test",
    )
    other = User(
        clerk_user_id="matter-other",
        email="matter-other@example.test",
    )
    matter_session.add_all([owner, other])
    matter_session.flush()
    return owner, other


@pytest.fixture
def client(matter_session, users):
    def override_db():
        yield matter_session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: users[0]
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def create_matter(client, **changes):
    response = client.post("/matters", json={"name": "Deposit dispute", **changes})
    assert response.status_code == 201, response.text
    return response.json()


def add_query(session, user):
    query = ResearchQuery(
        user_id=user.clerk_user_id,
        jurisdiction="US-IN",
        issue_category="housing",
        description="My landlord kept my deposit after I moved out.",
    )
    session.add(query)
    session.flush()
    return query


def test_another_users_matter_is_not_found_and_cannot_be_edited(client, users):
    matter = create_matter(client)
    app.dependency_overrides[get_current_user] = lambda: users[1]

    for method, kwargs in [("get", {}), ("patch", {"json": {"name": "Changed"}})]:
        response = getattr(client, method)(f"/matters/{matter['id']}", **kwargs)
        missing = getattr(client, method)("/matters/nonexistent", **kwargs)
        assert response.status_code == missing.status_code == 404
        assert response.json()["error"] == missing.json()["error"]

    app.dependency_overrides[get_current_user] = lambda: users[0]
    response = client.get(f"/matters/{matter['id']}")
    assert response.status_code == 200
    assert response.json()["name"] == "Deposit dispute"


def test_a_matter_lists_for_its_owner_only(client, users):
    owned = create_matter(client)
    app.dependency_overrides[get_current_user] = lambda: users[1]
    other = create_matter(client, name="Other situation")

    response = client.get("/matters")
    assert response.status_code == 200
    assert [matter["id"] for matter in response.json()] == [other["id"]]

    app.dependency_overrides[get_current_user] = lambda: users[0]
    response = client.get("/matters")
    assert response.status_code == 200
    assert [matter["id"] for matter in response.json()] == [owned["id"]]


@pytest.mark.parametrize("payload", [{}, {"name": ""}, {"name": "   "}, {"name": None}])
def test_create_requires_a_nonblank_name(client, payload):
    response = client.post("/matters", json=payload)
    assert response.status_code == 422
    listed = client.get("/matters")
    assert listed.status_code == 200
    assert listed.json() == []


@pytest.mark.parametrize("status", ["closed", "", None])
def test_create_rejects_invalid_status(client, status):
    response = client.post("/matters", json={"name": "Dispute", "status": status})
    assert response.status_code == 422
    listed = client.get("/matters")
    assert listed.status_code == 200
    assert listed.json() == []


@pytest.mark.parametrize(
    "changes", [{"name": " "}, {"name": None}, {"status": "closed"}, {"status": None}]
)
def test_invalid_update_preserves_the_matter(client, changes):
    matter = create_matter(client)
    response = client.patch(f"/matters/{matter['id']}", json=changes)
    assert response.status_code == 422
    response = client.get(f"/matters/{matter['id']}")
    assert response.status_code == 200
    assert response.json()["name"] == matter["name"]
    assert response.json()["status"] == matter["status"]


def test_open_default_and_archived_status_are_supported(client):
    matter = create_matter(client)
    assert matter["status"] == "open"
    response = client.patch(f"/matters/{matter['id']}", json={"status": "archived"})
    assert response.status_code == 200
    response = client.get(f"/matters/{matter['id']}")
    assert response.status_code == 200
    assert response.json()["status"] == "archived"
    assert create_matter(client, status="archived")["status"] == "archived"


def test_saved_research_request_is_linked(client, matter_session, users):
    query = add_query(matter_session, users[0])
    matter = create_matter(client, research_query_id=query.id)
    assert matter["research_query_id"] == query.id
    response = client.get(f"/matters/{matter['id']}")
    assert response.status_code == 200
    assert response.json()["research_query_id"] == query.id
    assert matter_session.get(ResearchQuery, query.id).description == query.description


def test_cannot_link_another_users_or_missing_research_request(client, matter_session, users):
    query = add_query(matter_session, users[1])
    for query_id in [query.id, "nonexistent"]:
        response = client.post("/matters", json={"name": "Dispute", "research_query_id": query_id})
        assert response.status_code == 404
    listed = client.get("/matters")
    assert listed.status_code == 200
    assert listed.json() == []
