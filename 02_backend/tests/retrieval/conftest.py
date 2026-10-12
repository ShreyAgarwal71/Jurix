# Fixtures for the retrieval tests (tests/retrieval/). Row-building helpers are in helpers.py.

from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from app.core.db import engine


# A database session inside a transaction that's rolled back after the test.
@pytest.fixture
def session() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
