"""Tests for the existing /auth/me and /terms/accept flow."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import engine, get_db
from app.main import app
from app.models.answer import Answer
from app.models.matter import Matter
from app.models.research_query import ResearchQuery
from app.models.terms import TermsAcceptance
from app.models.user import User
from tests.jwt_helpers import PUBLIC_PEM, make_token


@pytest.fixture
def db():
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
def client(db, monkeypatch):
    monkeypatch.setattr(
        settings,
        "clerk_jwt_key",
        PUBLIC_PEM,
    )

    previous = app.dependency_overrides.copy()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def auth(
    subject="t84-user",
    email="t84@example.test",
    **claims,
):
    token = make_token(
        sub=subject,
        email=email,
        **claims,
    )
    return {"Authorization": f"Bearer {token}"}


def accept_terms(client, headers):
    version = client.get("/terms/current").json()["version"]

    response = client.post(
        "/terms/accept",
        headers=headers,
        json={
            "version": version,
            "accepted": True,
        },
    )
    assert response.status_code == 200, response.text


def test_new_identity_requires_terms_before_profile_creation(
    client,
    db,
):
    headers = auth()

    response = client.get("/auth/me", headers=headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == ("terms_acceptance_required")
    assert (
        db.scalar(
            select(User).where(
                User.clerk_user_id == "t84-user",
            )
        )
        is None
    )

    accept_terms(client, headers)

    profile = client.get("/auth/me", headers=headers)

    assert profile.status_code == 200
    assert profile.json()["email"] == "t84@example.test"
    assert (
        client.get(
            "/terms/status",
            headers=headers,
        ).json()["accepted"]
        is True
    )


def test_repeated_terms_acceptance_reuses_the_profile(
    client,
    db,
):
    headers = auth()
    accept_terms(client, headers)

    first_id = client.get(
        "/auth/me",
        headers=headers,
    ).json()["id"]

    accept_terms(client, headers)

    assert (
        client.get(
            "/auth/me",
            headers=headers,
        ).json()["id"]
        == first_id
    )

    assert (
        db.scalar(select(func.count()).select_from(User).where(User.clerk_user_id == "t84-user"))
        == 1
    )

    assert (
        db.scalar(
            select(func.count())
            .select_from(TermsAcceptance)
            .where(TermsAcceptance.user_id == first_id)
        )
        == 1
    )


def test_linked_account_keeps_profile_terms_research_answers_and_matters(
    client,
    db,
):
    # After linking, Clerk must return the original user's subject.
    original = auth()
    accept_terms(client, original)

    user_id = client.get(
        "/auth/me",
        headers=original,
    ).json()["id"]

    acceptance_ids = list(
        db.scalars(
            select(TermsAcceptance.id).where(
                TermsAcceptance.user_id == user_id,
            )
        )
    )

    query = ResearchQuery(
        user_id="t84-user",
        jurisdiction="US-IN",
        issue_category="housing",
        description=("My landlord kept my security deposit after I moved out."),
    )
    db.add(query)
    db.flush()

    answer = Answer(
        user_id="t84-user",
        query_id=query.id,
        retrieval_id="t84-retrieval",
        facts_revision=0,
        status="answered",
        sentences=[],
        word_count=0,
    )
    db.add(answer)
    db.flush()

    response = client.post(
        "/matters",
        headers=original,
        json={
            "name": "Original matter",
            "research_query_id": query.id,
        },
    )
    assert response.status_code == 201, response.text
    matter_id = response.json()["id"]

    linked = auth(email_verified=True)

    profile = client.get("/auth/me", headers=linked)
    assert profile.status_code == 200
    assert profile.json()["id"] == user_id

    status = client.get("/terms/status", headers=linked)
    assert status.status_code == 200
    assert status.json()["accepted"] is True

    db.expire_all()

    assert db.get(User, user_id).clerk_user_id == "t84-user"

    assert db.get(ResearchQuery, query.id).description == (
        "My landlord kept my security deposit after I moved out."
    )
    assert (
        db.get(
            Answer,
            answer.id,
        ).retrieval_id
        == "t84-retrieval"
    )

    assert (
        db.get(
            Matter,
            matter_id,
        ).research_query_id
        == query.id
    )

    assert (
        list(
            db.scalars(
                select(TermsAcceptance.id).where(
                    TermsAcceptance.user_id == user_id,
                )
            )
        )
        == acceptance_ids
    )

    assert (
        client.get(
            f"/matters/{matter_id}",
            headers=linked,
        ).status_code
        == 200
    )

    listed = client.get("/matters", headers=linked).json()
    assert matter_id in [row["id"] for row in listed]

    assert (
        db.scalar(select(func.count()).select_from(User).where(User.email == "t84@example.test"))
        == 1
    )


def test_new_account_requires_an_email_claim(client, db):
    token = make_token(
        sub="t84-no-email",
        drop=("email",),
    )
    headers = {"Authorization": f"Bearer {token}"}
    version = client.get("/terms/current").json()["version"]

    response = client.post(
        "/terms/accept",
        headers=headers,
        json={
            "version": version,
            "accepted": True,
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == ("email_claim_required")
    assert (
        db.scalar(
            select(User).where(
                User.clerk_user_id == "t84-no-email",
            )
        )
        is None
    )


def test_new_subject_cannot_take_over_matching_email(
    client,
    db,
):
    original = auth()
    accept_terms(client, original)

    user_id = client.get(
        "/auth/me",
        headers=original,
    ).json()["id"]

    # Same email, different identity: it must not gain access.
    other = auth(subject="t84-other")

    assert (
        client.get(
            "/auth/me",
            headers=other,
        ).status_code
        == 403
    )

    version = client.get("/terms/current").json()["version"]

    response = client.post(
        "/terms/accept",
        headers=other,
        json={
            "version": version,
            "accepted": True,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == ("email_already_registered")

    assert (
        db.scalar(
            select(User).where(
                User.clerk_user_id == "t84-other",
            )
        )
        is None
    )

    assert db.get(User, user_id).clerk_user_id == "t84-user"
    assert (
        client.get(
            "/auth/me",
            headers=original,
        ).status_code
        == 200
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer invalid-token"},
    ],
)
def test_missing_or_invalid_authentication_is_rejected(
    client,
    headers,
):
    assert (
        client.get(
            "/auth/me",
            headers=headers,
        ).status_code
        == 401
    )

    assert (
        client.get(
            "/terms/status",
            headers=headers,
        ).status_code
        == 401
    )

    response = client.post(
        "/terms/accept",
        headers=headers,
        json={
            "version": "unused",
            "accepted": True,
        },
    )
    assert response.status_code == 401
