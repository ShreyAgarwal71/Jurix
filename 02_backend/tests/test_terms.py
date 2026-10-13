from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity
from app.core.db import engine, get_db
from app.main import app
from app.models.terms import TermsAcceptance, TermsVersion
from app.models.user import User


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            yield db
        transaction.rollback()


@pytest.fixture
def client(session):
    def test_db():
        yield session

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_verified_identity] = lambda: {
        "sub": "test-terms-owner",
        "email": "terms-test@example.com",
    }
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_verified_identity, None)


def accept_current(client):
    version = client.get("/terms/current").json()["version"]
    return client.post("/terms/accept", json={"version": version, "accepted": True})


@pytest.mark.parametrize(
    "body",
    [
        {"version": "2026-10-04"},
        {"version": "2026-10-04", "accepted": False},
        {"version": "2026-10-04", "accepted": 1},
    ],
)
def test_account_not_created_without_explicit_acceptance(client, session, body):
    assert client.post("/terms/accept", json=body).status_code == 422
    assert session.scalar(select(User).where(User.clerk_user_id == "test-terms-owner")) is None


def test_acceptance_saves_owner_version_and_timestamp(client, session):
    response = accept_current(client)
    assert response.status_code == 200
    user = session.scalar(select(User).where(User.clerk_user_id == "test-terms-owner"))
    record = session.scalar(select(TermsAcceptance).where(TermsAcceptance.user_id == user.id))
    assert record.terms_version == response.json()["version"]
    assert record.accepted_at is not None
    assert record.accepted_at.tzinfo is not None
    assert client.get("/terms/status").json()["accepted"] is True
    assert client.get("/auth/me").status_code == 200


def test_repeated_acceptance_preserves_original_timestamp(client):
    first = accept_current(client).json()
    assert accept_current(client).json() == first


def test_stale_version_rejected_without_creating_profile(client, session):
    response = client.post("/terms/accept", json={"version": "old-version", "accepted": True})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "terms_version_changed"
    assert session.scalar(select(User).where(User.clerk_user_id == "test-terms-owner")) is None


def test_research_denied_until_terms_accepted(client):
    response = client.post(
        "/intake",
        json={
            "jurisdiction": "US-IN",
            "issue_category": "housing",
            "description": "My landlord kept my deposit after I moved out.",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "terms_acceptance_required"
    accept_current(client)
    assert (
        client.post(
            "/intake",
            json={
                "jurisdiction": "US-IN",
                "issue_category": "housing",
                "description": "My landlord kept my deposit after I moved out.",
            },
        ).status_code
        == 201
    )


def test_new_terms_version_requires_new_acceptance(client, session):
    accept_current(client)
    session.execute(update(TermsVersion).values(is_current=False))
    session.add(
        TermsVersion(
            version="test-next-version",
            content="Updated research terms.",
            is_current=True,
            published_at=datetime.now(UTC),
        )
    )
    session.flush()
    assert client.get("/terms/status").json() == {
        "version": "test-next-version",
        "accepted": False,
        "disclaimer": "Research, not legal advice.",
    }
    assert client.get("/auth/me").status_code == 403
    assert accept_current(client).status_code == 200
    assert client.get("/auth/me").status_code == 200


def test_other_user_cannot_reuse_acceptance(client):
    accept_current(client)
    app.dependency_overrides[get_verified_identity] = lambda: {"sub": "another-identity"}
    assert client.get("/terms/status").json()["accepted"] is False
    assert client.get("/auth/me").status_code == 403


def test_second_clerk_account_with_the_same_address_is_409_not_a_crash(client, session):
    accept_current(client)
    app.dependency_overrides[get_verified_identity] = lambda: {
        "sub": "test-terms-other",
        "email": "terms-test@example.com",
    }

    response = accept_current(client)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_already_registered"
    assert session.scalar(select(User).where(User.clerk_user_id == "test-terms-other")) is None
    assert session.scalar(select(User).where(User.clerk_user_id == "test-terms-owner")) is not None


def test_unauthenticated_acceptance_rejected():
    with TestClient(app) as client:
        assert (
            client.post(
                "/terms/accept", json={"version": "2026-10-04", "accepted": True}
            ).status_code
            == 401
        )
