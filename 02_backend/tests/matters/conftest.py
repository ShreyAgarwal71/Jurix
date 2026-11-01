import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models.user import User


@pytest.fixture
def matter_session():
    # Service commits remain inside this outer transaction.
    with engine.connect() as connection:
        transaction = connection.begin()

        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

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
