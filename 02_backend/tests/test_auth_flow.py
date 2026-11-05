import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import engine, get_db
from app.main import app
from app.models.user import User
from tests.jwt_helpers import OTHER_PRIVATE_PEM, PUBLIC_PEM, make_token


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            yield db
        transaction.rollback()


@pytest.fixture(autouse=True)
def clerk_key(monkeypatch):
    monkeypatch.setattr(settings, "clerk_jwt_key", PUBLIC_PEM)


@pytest.fixture
def client(session):
    def test_db():
        yield session

    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def auth(**claims):
    return {"Authorization": f"Bearer {make_token(**claims)}"}


def expired():
    now = int(time.time())
    return auth(iat=now - 120, nbf=now - 120, exp=now - 60)


def accept_current(client, headers):
    version = client.get("/terms/current").json()["version"]
    return client.post(
        "/terms/accept", json={"version": version, "accepted": True}, headers=headers
    )


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/auth/me"),
        ("get", "/auth/admin/users"),
        ("post", "/auth/sync"),
        ("get", "/terms/status"),
        ("post", "/terms/accept"),
        ("post", "/intake"),
    ],
)
def test_protected_routes_return_401_when_logged_out(client, method, path):
    response = client.request(method, path, json={})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_current_terms_are_public(client):
    assert client.get("/terms/current").status_code == 200


def test_garbage_token_returns_401(client):
    response = client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_expired_token_returns_401(client):
    response = client.get("/auth/me", headers=expired())
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_token_signed_by_another_instance_returns_401(client):
    response = client.get("/auth/me", headers=auth(key=OTHER_PRIVATE_PEM))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_verified_identity_without_account_gets_403_and_no_user(client, session):
    response = client.get("/auth/me", headers=auth(sub="auth-new-identity"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "terms_acceptance_required"
    assert session.scalar(select(User).where(User.clerk_user_id == "auth-new-identity")) is None


def test_acceptance_requires_email_claim(client, session):
    response = accept_current(client, auth(sub="auth-no-email", drop=("email",)))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "email_claim_required"
    assert session.scalar(select(User).where(User.clerk_user_id == "auth-no-email")) is None


def test_regular_user_denied_admin_route(client):
    headers = auth(sub="auth-regular-user")
    assert accept_current(client, headers).status_code == 200
    response = client.get("/auth/admin/users", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "admin_required"


def test_admin_can_list_users(client, session):
    headers = auth(sub="auth-admin-user")
    assert accept_current(client, headers).status_code == 200
    session.execute(
        update(User).where(User.clerk_user_id == "auth-admin-user").values(role="admin")
    )
    session.flush()
    assert client.get("/auth/admin/users", headers=headers).status_code == 200


def test_signup_verify_login_logout_flow(client):
    assert client.get("/auth/me").status_code == 401
    signup = auth(sub="auth-flow-user", email="flow@example.com")
    assert client.get("/auth/me", headers=signup).status_code == 403
    assert accept_current(client, signup).status_code == 200
    login = auth(sub="auth-flow-user", email="flow@example.com")
    me = client.get("/auth/me", headers=login)
    assert me.status_code == 200
    assert me.json()["email"] == "flow@example.com"
    assert me.json()["role"] == "user"
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=expired()).status_code == 401


def test_sync_answers_true_for_account_with_current_terms(client):
    headers = auth(sub="auth-regular-user")
    assert accept_current(client, headers).status_code == 200
    response = client.post("/auth/sync", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"terms_accepted": True}


def test_sync_answers_false_for_account_without_acceptance(client, session):
    session.add(User(clerk_user_id="auth-test-user", email="auth-test@example.com", role="user"))
    session.flush()
    response = client.post("/auth/sync", headers=auth(sub="auth-test-user"))
    assert response.status_code == 200
    assert response.json() == {"terms_accepted": False}


def test_sync_answers_false_for_new_identity_and_creates_no_user(client, session):
    users_before = session.scalar(select(func.count()).select_from(User))
    response = client.post("/auth/sync", headers=auth(sub="auth-new-identity"))
    assert response.status_code == 200
    assert response.json() == {"terms_accepted": False}
    assert session.scalar(select(func.count()).select_from(User)) == users_before
