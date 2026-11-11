from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.ai.embeddings import EMBEDDING_DIM
from app.core.auth import get_current_user
from app.core.db import SessionLocal
from app.main import app
from app.models.corpus_run import CorpusRun
from app.models.statute_chunk import StatuteChunk
from app.models.user import User

PREFIX = "test-corpus-"
VECTOR = [0.0] * EMBEDDING_DIM


def _cleanup(db):
    db.execute(delete(StatuteChunk).where(StatuteChunk.external_id.like(PREFIX + "%")))
    db.execute(delete(CorpusRun).where(CorpusRun.source_name.like(PREFIX + "%")))
    db.commit()


def _run(db, name, status, records, finished):
    run = CorpusRun(
        corpus_type="statute",
        source_name=PREFIX + name,
        status=status,
        records_added=records,
        finished_at=finished,
    )
    db.add(run)
    db.flush()
    return run


def _chunk(run, ext):
    return StatuteChunk(
        jurisdiction="US-FED",
        external_id=PREFIX + ext,
        citation="4 U.S.C. § 113",
        title="Sales or use tax",
        chunk_index=0,
        text="Some text.",
        embedding=VECTOR,
        source_url="https://example.test/usc/4/113",
        corpus_run_id=run.id,
        code_title="4",
        title_name="FLAG AND SEAL",
        section="113",
        effective_date=date(2024, 7, 1),
    )


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1, clerk_user_id="test", email="t@example.com", role="user"
    )
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def db():
    session = SessionLocal()
    _cleanup(session)  # clears leftovers from a crashed earlier run
    yield session
    _cleanup(session)
    session.close()


def _seed_source(db, chunk):
    db.add(chunk)
    db.commit()
    return chunk.id


def test_latest_qualifying_run_date_is_returned(client, db):
    old = _run(db, "a", "succeeded", 10, datetime(2026, 9, 1, 12, tzinfo=UTC))
    _run(db, "a", "succeeded", 5, datetime(2026, 10, 2, 12, tzinfo=UTC))  # the one that counts
    _run(db, "a", "failed", 0, datetime(2026, 10, 3, 12, tzinfo=UTC))  # later, but failed
    _run(db, "a", "running", 0, None)  # not finished
    _run(db, "a", "succeeded", 0, datetime(2026, 10, 5, 12, tzinfo=UTC))  # wrote nothing
    _run(db, "b", "succeeded", 7, datetime(2026, 10, 6, 12, tzinfo=UTC))  # other source
    source_id = _seed_source(db, _chunk(old, "latest"))  # chunk still points at the older run

    body = client.get(f"/sources/{source_id}").json()

    assert body["corpus"]["source_name"] == "United States Code"  # a US-FED chunk's code
    assert datetime.fromisoformat(body["corpus"]["last_refreshed"]) == datetime(
        2026, 10, 2, 12, tzinfo=UTC
    )


def test_no_qualifying_run_gives_null_date_but_keeps_source_name(client, db):
    failed = _run(db, "c", "failed", 0, datetime(2026, 10, 3, 12, tzinfo=UTC))
    source_id = _seed_source(db, _chunk(failed, "norun"))

    res = client.get(f"/sources/{source_id}")

    assert res.status_code == 200
    assert res.json()["corpus"] == {
        "source_name": "United States Code",
        "last_refreshed": None,
        "current_through": None,
    }


def test_failed_run_that_saved_rows_shows_previous_refresh_date(client, db):
    # When a run fails, its rows show the last successful run's refresh date (Noah, 2026-10-14).
    _run(db, "d", "succeeded", 4, datetime(2026, 10, 1, 12, tzinfo=UTC))
    failed = _run(db, "d", "failed", 3, datetime(2026, 10, 4, 12, tzinfo=UTC))
    source_id = _seed_source(db, _chunk(failed, "partial"))

    body = client.get(f"/sources/{source_id}").json()

    assert body["corpus"]["source_name"] == "United States Code"
    assert datetime.fromisoformat(body["corpus"]["last_refreshed"]) == datetime(
        2026, 10, 1, 12, tzinfo=UTC
    )
