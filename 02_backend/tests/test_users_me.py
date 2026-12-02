# Tests for GET and PATCH /users/me (app/routers/users.py, US-04-A, T-75 and T-78): settings
# are saved and read back, a PATCH changes only what it sends, bad values are refused without
# changing anything, and only a signed-in user who accepted the terms reaches their own settings.

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import get_verified_identity
from app.core.db import engine, get_db
from app.main import app

OWNER = {"sub": "test-settings-owner", "email": "settings-test@example.com"}
OTHER = {"sub": "test-settings-other", "email": "settings-other@example.com"}


# A database session inside a transaction that's rolled back after the test.
@pytest.fixture
def session() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


# A client on that session, signed in as OWNER.
@pytest.fixture
def client(session) -> Iterator[TestClient]:
    def test_db():
        yield session

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_verified_identity] = lambda: OWNER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_verified_identity, None)


# Accepts the current terms, so the signed-in identity has an account that can reach /users/me.
def signed_in(client: TestClient) -> TestClient:
    version = client.get("/terms/current").json()["version"]
    client.post("/terms/accept", json={"version": version, "accepted": True})
    return client


def test_a_new_account_starts_with_no_name_no_default_and_the_system_theme(client):
    response = signed_in(client).get("/users/me")

    assert response.status_code == 200
    assert response.json() == {
        "email": "settings-test@example.com",
        "display_name": None,
        "default_jurisdiction": None,
        "theme": "system",
        "walkthrough_seen": False,
        "history_paused": False,
        "answer_style": "detailed",
        "disclaimer": "Research, not legal advice.",
    }


def test_saved_settings_are_read_back(client):
    signed_in(client)

    response = client.patch(
        "/users/me",
        json={"display_name": "  Rachel  ", "default_jurisdiction": "US-FED", "theme": "dark"},
    )

    assert response.status_code == 200
    saved = client.get("/users/me").json()
    assert saved["display_name"] == "Rachel"
    assert saved["default_jurisdiction"] == "US-FED"
    assert saved["theme"] == "dark"
    assert response.json() == saved


def test_a_patch_changes_only_the_fields_it_sends(client):
    signed_in(client)
    client.patch(
        "/users/me",
        json={"display_name": "Rachel", "default_jurisdiction": "US-IN", "theme": "light"},
    )

    response = client.patch("/users/me", json={"walkthrough_seen": True})

    assert response.json()["walkthrough_seen"] is True
    assert response.json()["display_name"] == "Rachel"
    assert response.json()["default_jurisdiction"] == "US-IN"
    assert response.json()["theme"] == "light"


def test_a_null_default_jurisdiction_clears_it(client):
    signed_in(client)
    client.patch("/users/me", json={"default_jurisdiction": "US-IN"})

    response = client.patch("/users/me", json={"default_jurisdiction": None})

    assert response.status_code == 200
    assert client.get("/users/me").json()["default_jurisdiction"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"display_name": ""},
        {"display_name": "   "},
        {"display_name": "a" * 81},
        {"display_name": None},
        {"default_jurisdiction": "US-CA"},
        {"theme": "blue"},
        {"theme": None},
        {"email": "someone-else@example.com"},
    ],
)
def test_a_bad_value_is_refused_and_nothing_changes(client, body):
    signed_in(client)
    client.patch(
        "/users/me",
        json={"display_name": "Rachel", "default_jurisdiction": "US-IN", "theme": "dark"},
    )
    before = client.get("/users/me").json()

    response = client.patch("/users/me", json=body)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == [f"body.{next(iter(body))}"]
    assert client.get("/users/me").json() == before


def test_settings_need_the_current_terms(client):
    assert client.get("/users/me").status_code == 403
    assert client.patch("/users/me", json={"theme": "dark"}).status_code == 403


def test_settings_need_a_sign_in():
    with TestClient(app) as client:
        assert client.get("/users/me").status_code == 401
        assert client.patch("/users/me", json={"theme": "dark"}).status_code == 401


def test_a_user_only_sees_their_own_settings(client):
    signed_in(client).patch("/users/me", json={"display_name": "Rachel"})
    app.dependency_overrides[get_verified_identity] = lambda: OTHER

    response = signed_in(client).get("/users/me")

    assert response.json()["email"] == "settings-other@example.com"
    assert response.json()["display_name"] is None


def test_a_walkthrough_test_account_always_has_the_walkthrough_unseen(client, monkeypatch):
    monkeypatch.setattr(
        "app.routers.users.settings.walkthrough_test_emails",
        " someone@example.com, Settings-Test@Example.com ",
    )
    signed_in(client)

    saved = client.patch("/users/me", json={"walkthrough_seen": True})
    read_back = client.get("/users/me")

    assert saved.status_code == 200
    assert saved.json()["walkthrough_seen"] is False
    assert read_back.json()["walkthrough_seen"] is False


def test_other_accounts_keep_their_walkthrough_flag(client, monkeypatch):
    monkeypatch.setattr("app.routers.users.settings.walkthrough_test_emails", "someone@example.com")
    signed_in(client)

    client.patch("/users/me", json={"walkthrough_seen": True})

    assert client.get("/users/me").json()["walkthrough_seen"] is True
