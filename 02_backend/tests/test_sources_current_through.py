"""T-133's fourth case, "the statement derived from the latest successful run" (T-131).

GET /sources/{id} says what a source's text is current through, in corpus.current_through:
- a statute shows the label of the run that last wrote it, since a small refresh rewrites only
  some titles and the others keep their older text;
- an opinion shows the label of the newest succeeded case-law run, null included, so an opinion
  stored in October does not keep October's line.

The test needs the database. It runs inside a transaction that is rolled back at the end, and
the endpoint reads through the same session. Its runs are made last, so they are the newest
whatever else the database holds.
"""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import CaseLawChunk, CorpusRun, StatuteChunk, User

# These tests never search by vector, so any vector of the right length will do.
NO_EMBEDDING = [0.0] * EMBEDDING_DIM


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the database is left as it was."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """A signed-in client whose requests read through `session`."""
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: User(
        clerk_user_id="test-current-through", email="current-through@example.com", role="user"
    )
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def add_run(
    session: Session, corpus_type: str, label: str | None, status: str = "succeeded"
) -> CorpusRun:
    """A run of `corpus_type` with the label `label`."""
    run = CorpusRun(
        corpus_type=corpus_type,
        source_name="tests/test_sources_current_through.py",
        status=status,
        records_added=1,
        current_through=label,
    )
    session.add(run)
    session.flush()
    return run


def add_statute(session: Session, run: CorpusRun, number: int) -> int:
    """A one-chunk section written by `run`; returns its source id."""
    chunk = StatuteChunk(
        jurisdiction="US-FED",
        external_id=f"/test/current-through/s{number}",
        citation=f"4 U.S.C. § {number}",
        title="Synthetic section",
        chunk_index=0,
        text=f"Text of synthetic section {number}.",
        embedding=NO_EMBEDDING,
        source_url=f"https://example.test/s{number}",
        corpus_run_id=run.id,
        code_title="4",
        title_name="FLAG AND SEAL, SEAT OF GOVERNMENT, AND THE STATES",
        section=str(number),
    )
    session.add(chunk)
    session.flush()
    return chunk.id


def add_opinion(session: Session, run: CorpusRun) -> int:
    """A one-chunk opinion written by `run`; returns its source id."""
    chunk = CaseLawChunk(
        jurisdiction="US-IN",
        external_id="test-current-through-opinion",
        citation="Test v. Case, No. 1 (Ind. 2026)",
        title="Test v. Case",
        chunk_index=0,
        text="The judgment is affirmed.",
        embedding=NO_EMBEDDING,
        source_url="https://example.test/opinion",
        corpus_run_id=run.id,
        court="ind",
        court_name="Indiana Supreme Court",
        decision_date=date(2026, 10, 1),
    )
    session.add(chunk)
    session.flush()
    return chunk.id


def shown(client: TestClient, source_id: int) -> str | None:
    """What GET /sources/{id} says the source is current through."""
    response = client.get(f"/sources/{source_id}")
    assert response.status_code == 200
    return response.json()["corpus"]["current_through"]


def test_db_the_statement_is_derived_from_the_latest_successful_run(client, session):
    # Statutes: each section shows its own run's label, even when a newer run has another.
    older = add_run(session, "statute", "release point 119-102not101")
    unlabelled = add_run(session, "statute", None)
    newer = add_run(session, "statute", "release point 119-138 (November 3, 2026)")
    kept_section = add_statute(session, older, 9201)
    unknown_section = add_statute(session, unlabelled, 9202)
    rewritten_section = add_statute(session, newer, 9203)

    assert shown(client, kept_section) == "release point 119-102not101"
    assert shown(client, unknown_section) is None
    assert shown(client, rewritten_section) == "release point 119-138 (November 3, 2026)"

    # Case law: an opinion shows the newest succeeded case-law run's label, not its own run's.
    october = add_run(session, "case_law", "October 1, 2026, the newest opinion's date")
    opinion = add_opinion(session, october)
    assert shown(client, opinion) == "October 1, 2026, the newest opinion's date"

    add_run(session, "case_law", "November 9, 2026, the newest opinion's date")
    add_run(session, "case_law", "never shown: this run failed", status="failed")
    assert shown(client, opinion) == "November 9, 2026, the newest opinion's date"

    add_run(session, "case_law", None)  # the newest succeeded run has no label: null is shown
    assert shown(client, opinion) is None
