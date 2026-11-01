import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models.research_query import ResearchQuery
from app.models.user import User
from app.services.matters import _name_from_query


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


def confirmed_query(first_fact, jurisdiction="US-IN"):
    return ResearchQuery(
        jurisdiction=jurisdiction,
        issue_category="housing",
        confirmed_facts=[
            {"fact_id": "fact_1", "text": first_fact},
            {"fact_id": "fact_2", "text": "A later fact."},
        ],
    )


@pytest.mark.parametrize(
    ("jurisdiction", "scope"),
    [("US-IN", "Indiana + federal law"), ("US-FED", "Federal law only")],
)
def test_name_is_the_scope_category_and_first_confirmed_fact(jurisdiction, scope):
    query = confirmed_query("The landlord kept my deposit.", jurisdiction)
    assert _name_from_query(query) == f"{scope} · housing · The landlord kept my deposit."


def test_name_is_cut_to_120_characters():
    name = _name_from_query(confirmed_query("x" * 200))
    assert len(name) == 120
    assert name.startswith("Indiana + federal law · housing · xxx")


@pytest.mark.parametrize("facts", [None, []])
def test_name_needs_a_confirmed_fact(facts):
    query = ResearchQuery(jurisdiction="US-IN", issue_category="housing", confirmed_facts=facts)
    with pytest.raises(HTTPException) as refused:
        _name_from_query(query)
    assert refused.value.status_code == 409
    assert refused.value.detail == "facts_not_confirmed"


def add_confirmed_query(session, user, jurisdiction="US-FED"):
    query = confirmed_query("The landlord kept my deposit.", jurisdiction)
    query.user_id = user.clerk_user_id
    query.description = "My landlord kept my deposit after I moved out."
    session.add(query)
    session.flush()
    return query


def test_matter_from_a_request_is_named_and_scoped_from_it(client, matter_session, users):
    query = add_confirmed_query(matter_session, users[0])
    response = client.post("/matters", json={"research_query_id": query.id})
    assert response.status_code == 201, response.text
    matter = response.json()
    assert matter["name"] == "Federal law only · housing · The landlord kept my deposit."
    assert matter["jurisdiction"] == "US-FED"
    assert matter["research_query_id"] == query.id


def test_supplied_name_and_jurisdiction_override_the_request(client, matter_session, users):
    query = add_confirmed_query(matter_session, users[0])
    matter = create_matter(
        client, name="My deposit", jurisdiction="US-IN", research_query_id=query.id
    )
    assert matter["name"] == "My deposit"
    assert matter["jurisdiction"] == "US-IN"


def test_unnamed_matter_from_an_unconfirmed_request_is_refused(client, matter_session, users):
    query = add_query(matter_session, users[0])
    response = client.post("/matters", json={"research_query_id": query.id})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "facts_not_confirmed"
    assert client.get("/matters").json() == []


def test_unnamed_matter_from_another_users_request_is_not_found(client, matter_session, users):
    query = add_confirmed_query(matter_session, users[1])
    response = client.post("/matters", json={"research_query_id": query.id})
    assert response.status_code == 404
    assert client.get("/matters").json() == []


def test_matter_without_a_name_or_a_request_is_refused(client):
    response = client.post("/matters", json={"description": "No name"})
    assert response.status_code == 422
    assert client.get("/matters").json() == []
